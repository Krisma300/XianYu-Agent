"""运行时配置服务

从数据库 config 表读取配置项，支持热更新和内存缓存
"""

import asyncio
import json
import time
from typing import Any, Optional

from loguru import logger
from sqlalchemy import select

from config.settings import get_settings
from src.database.engine import async_session_factory
from src.database.models import Config


class ConfigService:
    """数据库配置服务：缓存 + 热更新"""

    # 缓存 TTL（秒）
    DEFAULT_TTL = 60

    def __init__(self, ttl: int = DEFAULT_TTL):
        self._cache: dict[str, Any] = {}
        self._cache_ts: dict[str, float] = {}
        self._ttl = ttl

    def _cache_key(self, key: str, scope: str = "global", scope_id: str = "") -> str:
        """生成缓存键"""
        return f"{scope}:{scope_id or '*'}:{key}"

    def _is_expired(self, cache_key: str) -> bool:
        """检查缓存是否过期"""
        ts = self._cache_ts.get(cache_key, 0)
        return (time.time() - ts) > self._ttl

    def _parse_value(self, raw: Optional[str], value_type: str) -> Any:
        """根据类型解析配置值"""
        if raw is None:
            return None

        parsers = {
            "string": str,
            "int": int,
            "float": float,
            "bool": lambda v: v.lower() in ("true", "1", "yes"),
            "json": json.loads,
        }
        parser = parsers.get(value_type, str)
        try:
            return parser(raw)
        except (ValueError, json.JSONDecodeError):
            logger.warning(f"配置值解析失败 type={value_type} raw={raw}")
            return raw

    async def get(
        self,
        key: str,
        scope: str = "global",
        scope_id: str = "",
        default: Any = None,
    ) -> Any:
        """获取配置项（优先读缓存，缓存过期则查库）"""
        cache_key = self._cache_key(key, scope, scope_id)

        if cache_key in self._cache and not self._is_expired(cache_key):
            return self._cache[cache_key]

        # 查库
        value = await self._fetch_from_db(key, scope, scope_id)
        if value is None:
            return default

        # 写入缓存
        self._cache[cache_key] = value
        self._cache_ts[cache_key] = time.time()
        return value

    async def _fetch_from_db(
        self, key: str, scope: str, scope_id: str
    ) -> Any:
        """从数据库查询配置"""
        async with async_session_factory() as session:
            stmt = select(Config).where(
                Config.key == key,
                Config.scope == scope,
                Config.scope_id == scope_id,
                Config.is_deleted == False,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()

            if row is None:
                return None

            return self._parse_value(row.value, row.value_type)

    async def set(
        self,
        key: str,
        value: Any,
        scope: str = "global",
        scope_id: str = "",
        value_type: str = "string",
        description: str = "",
    ) -> None:
        """写入或更新配置项"""
        # 序列化值
        if value_type == "json":
            raw = json.dumps(value, ensure_ascii=False)
        else:
            raw = str(value)

        async with async_session_factory() as session:
            stmt = select(Config).where(
                Config.key == key,
                Config.scope == scope,
                Config.scope_id == scope_id,
                Config.is_deleted == False,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()

            if row:
                row.value = raw
                row.value_type = value_type
                row.description = description or row.description
            else:
                import uuid
                row = Config(
                    id=uuid.uuid4().hex,
                    scope=scope,
                    scope_id=scope_id,
                    key=key,
                    value=raw,
                    value_type=value_type,
                    description=description,
                )
                session.add(row)

            await session.commit()

        # 刷新缓存
        cache_key = self._cache_key(key, scope, scope_id)
        self._cache[cache_key] = self._parse_value(raw, value_type)
        self._cache_ts[cache_key] = time.time()

        logger.info(f"配置已更新 key={key} scope={scope}")

    async def delete(
        self,
        key: str,
        scope: str = "global",
        scope_id: str = "",
    ) -> None:
        """软删除配置项"""
        async with async_session_factory() as session:
            stmt = select(Config).where(
                Config.key == key,
                Config.scope == scope,
                Config.scope_id == scope_id,
                Config.is_deleted == False,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()

            if row:
                row.is_deleted = True
                await session.commit()

                # 清除缓存
                cache_key = self._cache_key(key, scope, scope_id)
                self._cache.pop(cache_key, None)
                self._cache_ts.pop(cache_key, None)

                logger.info(f"配置已删除 key={key} scope={scope}")

    async def list_all(
        self,
        scope: str = "global",
        scope_id: str = "",
    ) -> dict[str, Any]:
        """列出指定 scope 下所有配置"""
        async with async_session_factory() as session:
            stmt = select(Config).where(
                Config.scope == scope,
                Config.scope_id == scope_id,
                Config.is_deleted == False,
            )
            result = await session.execute(stmt)
            rows = result.scalars().all()

            return {
                row.key: self._parse_value(row.value, row.value_type)
                for row in rows
            }

    def invalidate(self, key: str = "", scope: str = "global", scope_id: str = "") -> None:
        """手动失效缓存（全部或指定 key）"""
        if key:
            cache_key = self._cache_key(key, scope, scope_id)
            self._cache.pop(cache_key, None)
            self._cache_ts.pop(cache_key, None)
        else:
            prefix = f"{scope}:{scope_id or '*'}:"
            keys_to_remove = [k for k in self._cache if k.startswith(prefix)]
            for k in keys_to_remove:
                self._cache.pop(k, None)
                self._cache_ts.pop(k, None)

        logger.info(f"缓存已失效 key={key or '*'} scope={scope}")

    async def refresh(self, key: str = "", scope: str = "global", scope_id: str = "") -> None:
        """强制刷新缓存（失效后重新加载）"""
        self.invalidate(key, scope, scope_id)
        if key:
            await self.get(key, scope, scope_id)


# 全局单例
_config_svc: Optional[ConfigService] = None


def get_config_service() -> ConfigService:
    """获取配置服务单例"""
    global _config_svc
    if _config_svc is None:
        _config_svc = ConfigService()
    return _config_svc
