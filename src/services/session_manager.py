"""多账号会话管理器（增强版）

参考 xianyu-auto-reply-fix 的优化：
1. Cookie 字段级保护（刷新时保护关键字段不被覆盖）
2. 登录失败断路器（连续失败 3 次后冷却 60s）
3. Token 预热（扫码成功后先缓存 token）
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from loguru import logger

from src.services.browser_svc import get_browser_service
from src.browser.actions.auth import (
    auth_controller, check_login_status, wait_for_qr_login, restore_session,
)
from src.database.engine import async_session_factory
from src.database.models import Account
from sqlalchemy import select
from config.settings import get_settings

settings = get_settings()

# ============================================================
# Cookie 字段级保护
# 参考 xianyu-auto-reply-fix 的 PROTECTED_SESSION_COOKIE_FIELDS
# 刷新 Cookie 时这些字段不会被覆盖
# ============================================================
PROTECTED_COOKIE_FIELDS = {
    "_m_h5_tk",        # 签名 token
    "_m_h5_tk_enc",    # token 加密值
    "cna",             # 设备 ID
    "lid",             # 登录 ID
    "sgcookie",        # 安全 cookie
    "uc1",             # 用户信息
    "cookie2",         # 通用 cookie
}


@dataclass
class CircuitBreakerState:
    """断路器状态（参考 xianyu-auto-reply-fix 的 _init_auth_failure_state）"""
    failure_count: int = 0
    max_failures: int = 3
    cooldown_seconds: int = 60
    last_failure_time: float = 0
    is_open: bool = False  # True = 断路器打开，拒绝请求

    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.max_failures:
            self.is_open = True
            logger.warning(f"断路器已打开：连续失败 {self.failure_count} 次，冷却 {self.cooldown_seconds}s")

    def record_success(self):
        self.failure_count = 0
        self.is_open = False

    def can_try(self) -> bool:
        if not self.is_open:
            return True
        elapsed = time.time() - self.last_failure_time
        if elapsed >= self.cooldown_seconds:
            self.is_open = False
            self.failure_count = 0
            logger.info("断路器冷却到期，恢复尝试")
            return True
        return False


class SessionManager:
    """多账号会话管理（增强版）"""

    def __init__(self):
        self._account_status: dict[str, dict] = {}
        self._check_lock = asyncio.Lock()
        self._circuit_breakers: dict[str, CircuitBreakerState] = {}
        self._cached_tokens: dict[str, dict] = {}  # Token 预热缓存

    def _get_breaker(self, account_id: str) -> CircuitBreakerState:
        """获取账号的断路器状态"""
        if account_id not in self._circuit_breakers:
            self._circuit_breakers[account_id] = CircuitBreakerState()
        return self._circuit_breakers[account_id]

    def _get_cookies_path(self, account_id: str) -> str:
        """获取账号的 storageState 存储路径"""
        cookies_dir = settings.cookies_dir
        cookies_dir.mkdir(parents=True, exist_ok=True)
        return str(cookies_dir / f"state_{account_id}.json")

    async def ensure_login(self, account_id: str, force_interactive: bool = False) -> bool:
        """确保账号已登录（带断路器保护）"""
        breaker = self._get_breaker(account_id)

        # 断路器检查
        if not breaker.can_try():
            logger.warning(f"[{account_id}] 断路器打开，拒绝登录尝试")
            return False

        async with self._check_lock:
            storage_path = self._get_cookies_path(account_id)

            # 尝试恢复已保存的会话
            if Path(storage_path).exists() and not force_interactive:
                logger.info(f"[{account_id}] 尝试恢复已保存的会话...")
                browser_svc = await get_browser_service()

                try:
                    async with browser_svc.get_context(account_id, storage_path) as context:
                        page = await context.new_page()
                        result = await restore_session(page, storage_path)
                        await page.close()

                        if result.success:
                            breaker.record_success()
                            self._update_status(account_id, "active")
                            logger.info(f"[{account_id}] 会话恢复成功")
                            return True
                except Exception as e:
                    logger.warning(f"[{account_id}] 会话恢复异常: {e}")

            # 扫码登录
            if force_interactive or not Path(storage_path).exists():
                logger.info(f"[{account_id}] 需要扫码登录...")
                browser_svc = await get_browser_service()

                try:
                    async with browser_svc.get_context(account_id) as context:
                        page = await context.new_page()
                        result = await wait_for_qr_login(page, storage_path)
                        await page.close()

                        if result.success:
                            breaker.record_success()
                            # Token 预热
                            await self._prewarm_token(account_id, storage_path)
                            await self._update_account_db(account_id, storage_path)
                            self._update_status(account_id, "active")
                            logger.info(f"[{account_id}] 扫码登录成功")
                            return True
                except Exception as e:
                    logger.error(f"[{account_id}] 扫码登录异常: {e}")

            # 登录失败
            breaker.record_failure()
            self._update_status(account_id, "expired")
            logger.warning(f"[{account_id}] 登录失败（累计 {breaker.failure_count} 次）")
            return False

    async def refresh_cookies(self, account_id: str, new_cookies: dict) -> dict:
        """刷新 Cookie（字段级保护）

        参考 xianyu-auto-reply-fix：刷新时保护关键字段不被覆盖

        Args:
            account_id: 账号ID
            new_cookies: 新的 Cookie 字典

        Returns:
            合并后的完整 Cookie
        """
        storage_path = self._get_cookies_path(account_id)
        existing = {}

        # 读取已有的 Cookie
        if Path(storage_path).exists():
            try:
                with open(storage_path, "r") as f:
                    state = json.load(f)
                    cookies_list = state.get("cookies", [])
                    existing = {c["name"]: c["value"] for c in cookies_list}
            except Exception as e:
                logger.warning(f"读取已有 Cookie 失败: {e}")

        # 合并：保护字段使用旧值
        merged = {}
        for key, value in new_cookies.items():
            if key in PROTECTED_COOKIE_FIELDS and key in existing:
                merged[key] = existing[key]  # 保留旧值
                logger.debug(f"Cookie 字段保护: {key}")
            else:
                merged[key] = value

        # 保留旧的保护字段（如果新 Cookie 中没有）
        for key in PROTECTED_COOKIE_FIELDS:
            if key in existing and key not in merged:
                merged[key] = existing[key]

        logger.info(f"[{account_id}] Cookie 已刷新（保护了 {len(PROTECTED_COOKIE_FIELDS)} 个字段）")
        return merged

    async def _prewarm_token(self, account_id: str, storage_path: str):
        """Token 预热

        参考 xianyu-auto-reply-fix 的 cache_auth_prewarmed_token：
        扫码成功后立即缓存 token，正式连接时直接使用
        """
        try:
            if Path(storage_path).exists():
                with open(storage_path, "r") as f:
                    state = json.load(f)
                    cookies_list = state.get("cookies", [])
                    cookie_dict = {c["name"]: c["value"] for c in cookies_list}

                    # 提取关键 token 字段
                    self._cached_tokens[account_id] = {
                        "_m_h5_tk": cookie_dict.get("_m_h5_tk", ""),
                        "_m_h5_tk_enc": cookie_dict.get("_m_h5_tk_enc", ""),
                        "cookie2": cookie_dict.get("cookie2", ""),
                        "cached_at": time.time(),
                    }
                    logger.info(f"[{account_id}] Token 已预热缓存")
        except Exception as e:
            logger.warning(f"[{account_id}] Token 预热失败: {e}")

    def get_cached_token(self, account_id: str) -> Optional[dict]:
        """获取预热缓存的 Token"""
        cached = self._cached_tokens.get(account_id)
        if cached and (time.time() - cached.get("cached_at", 0)) < 7200:  # 2 小时有效
            return cached
        return None

    async def check_all_sessions(self) -> dict[str, bool]:
        """检查所有账号的登录状态"""
        results = {}

        async with async_session_factory() as session:
            result = await session.execute(
                select(Account).where(
                    Account.status == "active",
                    Account.is_deleted == False,  # noqa: E712
                )
            )
            accounts = result.scalars().all()

        for account in accounts:
            # 跳过断路器打开的账号
            breaker = self._get_breaker(account.id)
            if not breaker.can_try():
                results[account.id] = False
                continue

            storage_path = self._get_cookies_path(account.id)
            if not Path(storage_path).exists():
                results[account.id] = False
                continue

            browser_svc = await get_browser_service()
            try:
                async with browser_svc.get_context(account.id, storage_path) as context:
                    page = await context.new_page()
                    check_result = await check_login_status(page)
                    await page.close()

                    is_logged_in = (
                        check_result.success
                        and check_result.data
                        and check_result.data.get("logged_in", False)
                    )
                    results[account.id] = is_logged_in

                    if is_logged_in:
                        breaker.record_success()
                    else:
                        breaker.record_failure()
                        self._update_status(account.id, "expired")
                        logger.warning(f"[{account.id}] 登录已过期")
            except Exception as e:
                results[account.id] = False
                breaker.record_failure()
                logger.error(f"[{account.id}] 检查登录异常: {e}")

        return results

    async def _update_account_db(self, account_id: str, storage_path: str):
        """更新数据库中的账号信息"""
        from datetime import datetime
        from sqlalchemy import update
        async with async_session_factory() as session:
            await session.execute(
                update(Account)
                .where(Account.id == account_id)
                .values(
                    storage_state_path=storage_path,
                    status="active",
                    last_login_at=datetime.utcnow(),
                    last_active_at=datetime.utcnow(),
                )
            )
            await session.commit()

    def _update_status(self, account_id: str, status: str):
        """更新内存中的账号状态"""
        if account_id not in self._account_status:
            self._account_status[account_id] = {}
        self._account_status[account_id]["status"] = status

    def get_status(self, account_id: str) -> dict:
        """获取账号状态（含断路器信息）"""
        base = self._account_status.get(account_id, {"status": "unknown"})
        breaker = self._get_breaker(account_id)
        return {
            **base,
            "circuit_breaker_open": breaker.is_open,
            "failure_count": breaker.failure_count,
        }


# 全局单例
_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager
