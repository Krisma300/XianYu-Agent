"""代理IP池管理

支持从代理服务商API获取IP，或使用静态代理列表
"""

import asyncio
import random
from typing import Optional

import httpx
from loguru import logger

from config.settings import get_settings

settings = get_settings()


class ProxyPool:
    """代理IP池"""

    def __init__(self):
        self._proxies: list[str] = []
        self._blocked: set[str] = set()
        self._index = 0
        self._lock = asyncio.Lock()

    async def fetch_proxies(self):
        """从API获取代理IP列表"""
        if not settings.proxy_api_url:
            logger.warning("代理API未配置，使用空代理池")
            return

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    settings.proxy_api_url,
                    params={"key": settings.proxy_api_key, "count": 20},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if isinstance(data, list):
                        self._proxies = [
                            f"http://{p}" if not p.startswith("http") else p
                            for p in data
                        ]
                    elif "data" in data:
                        self._proxies = [
                            f"http://{p}" if not p.startswith("http") else p
                            for p in data["data"]
                        ]
                    logger.info(f"获取到 {len(self._proxies)} 个代理IP")
        except Exception as e:
            logger.error(f"获取代理IP失败: {e}")

    def add_static_proxy(self, proxy: str):
        """添加静态代理"""
        self._proxies.append(proxy)

    async def get_proxy(self) -> Optional[str]:
        """获取一个可用代理"""
        async with self._lock:
            available = [p for p in self._proxies if p not in self._blocked]
            if not available:
                await self.fetch_proxies()
                available = [p for p in self._proxies if p not in self._blocked]

            if not available:
                return None

            proxy = random.choice(available)
            return proxy

    async def block_proxy(self, proxy: str):
        """标记代理为不可用"""
        self._blocked.add(proxy)
        logger.warning(f"代理已标记为不可用: {proxy}")

    async def release_proxy(self, proxy: str):
        """释放代理回池"""
        self._blocked.discard(proxy)

    @property
    def total(self) -> int:
        return len(self._proxies)

    @property
    def available(self) -> int:
        return len([p for p in self._proxies if p not in self._blocked])


# 全局单例
_proxy_pool: Optional[ProxyPool] = None


async def get_proxy_pool() -> ProxyPool:
    global _proxy_pool
    if _proxy_pool is None:
        _proxy_pool = ProxyPool()
    return _proxy_pool
