"""浏览器管理服务

核心职责：
- Playwright Browser 实例生命周期管理
- 按店铺/账号隔离 BrowserContext
- Context 池化 + 自动恢复
- 参考 browser-use 的 Browser/BrowserContext 模式，但自研简化
"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from loguru import logger
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page

from src.browser.stealth import get_stealth_js, get_browser_context_options
from src.browser.fingerprint import generate_fingerprint, BrowserFingerprint
from config.settings import get_settings

settings = get_settings()


class BrowserService:
    """浏览器管理服务（单例模式）"""

    def __init__(self):
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._contexts: dict[str, BrowserContext] = {}  # account_id -> context
        self._fingerprints: dict[str, BrowserFingerprint] = {}
        self._lock = asyncio.Lock()
        self._initialized = False

    async def start(self, headless: bool = True):
        """启动 Playwright 和浏览器"""
        if self._initialized:
            return

        logger.info(f"启动 Playwright 浏览器 (headless={headless})...")
        self._playwright = await async_playwright().start()

        self._browser = await self._playwright.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
                "--disable-infobars",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-accelerated-2d-canvas",
                "--disable-gpu",
                "--window-size=1920,1080",
                "--start-maximized",
            ],
        )

        self._initialized = True
        logger.info("浏览器已启动")

    async def stop(self):
        """关闭所有资源"""
        logger.info("正在关闭浏览器资源...")

        # 关闭所有 context
        for account_id, ctx in self._contexts.items():
            try:
                await ctx.close()
                logger.info(f"Context 已关闭: {account_id}")
            except Exception as e:
                logger.warning(f"关闭 Context 异常 {account_id}: {e}")
        self._contexts.clear()

        # 关闭浏览器
        if self._browser:
            await self._browser.close()
            self._browser = None

        # 关闭 Playwright
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

        self._initialized = False
        logger.info("浏览器资源已全部关闭")

    @asynccontextmanager
    async def get_context(
        self,
        account_id: str,
        storage_state_path: str = "",
        proxy: str = "",
    ):
        """获取指定账号的 BrowserContext（上下文管理器）

        用法：
            async with browser_svc.get_context("account_001") as context:
                page = await context.new_page()
                await page.goto("https://www.goofish.com")
        """
        if not self._initialized:
            await self.start()

        async with self._lock:
            if account_id not in self._contexts:
                await self._create_context(account_id, storage_state_path, proxy)

        context = self._contexts[account_id]
        try:
            yield context
        except Exception as e:
            logger.error(f"Context 使用异常 {account_id}: {e}")
            # 异常时重建 context
            await self._recreate_context(account_id, storage_state_path, proxy)
            raise

    async def _create_context(
        self,
        account_id: str,
        storage_state_path: str = "",
        proxy: str = "",
    ):
        """创建新的 BrowserContext"""
        # 生成/获取指纹
        if account_id not in self._fingerprints:
            self._fingerprints[account_id] = generate_fingerprint(seed=account_id)

        fingerprint = self._fingerprints[account_id]
        context_options = get_browser_context_options(proxy=proxy or None)

        # 如果有 storageState，加载它
        if storage_state_path and Path(storage_state_path).exists():
            context_options["storage_state"] = storage_state_path

        context = await self._browser.new_context(**context_options)

        # 注入反检测脚本
        await context.add_init_script(get_stealth_js())
        await context.add_init_script(fingerprint.get_injection_script())

        self._contexts[account_id] = context
        logger.info(f"BrowserContext 已创建: {account_id} | 指纹: {fingerprint.fingerprint_id}")

    async def _recreate_context(
        self,
        account_id: str,
        storage_state_path: str = "",
        proxy: str = "",
    ):
        """重建崩溃的 Context"""
        if account_id in self._contexts:
            try:
                await self._contexts[account_id].close()
            except Exception:
                pass
            del self._contexts[account_id]

        await self._create_context(account_id, storage_state_path, proxy)
        logger.info(f"BrowserContext 已重建: {account_id}")

    async def new_page(self, account_id: str) -> Page:
        """为指定账号创建新标签页"""
        if account_id not in self._contexts:
            raise ValueError(f"账号 {account_id} 的 Context 未创建，请先调用 get_context")

        context = self._contexts[account_id]
        page = await context.new_page()

        # 设置额外的反检测
        await page.set_extra_http_headers({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        })

        return page

    async def save_storage_state(self, account_id: str, path: str):
        """保存指定账号的 storageState（Cookie/LocalStorage）"""
        if account_id in self._contexts:
            await self._contexts[account_id].storage_state(path=path)
            logger.info(f"StorageState 已保存: {account_id} -> {path}")

    async def close_context(self, account_id: str):
        """关闭指定账号的 Context"""
        if account_id in self._contexts:
            await self._contexts[account_id].close()
            del self._contexts[account_id]
            logger.info(f"Context 已关闭: {account_id}")

    @property
    def active_accounts(self) -> list[str]:
        """获取当前活跃的账号列表"""
        return list(self._contexts.keys())

    @property
    def is_running(self) -> bool:
        return self._initialized


# 全局单例
_browser_service: Optional[BrowserService] = None


async def get_browser_service() -> BrowserService:
    """获取浏览器服务单例"""
    global _browser_service
    if _browser_service is None:
        _browser_service = BrowserService()
    return _browser_service


async def shutdown_browser_service():
    """关闭浏览器服务"""
    global _browser_service
    if _browser_service:
        await _browser_service.stop()
        _browser_service = None
