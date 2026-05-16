"""商品详情缓存服务

参考 xianyu-auto-reply-fix 的 _item_detail_cache：
- 24小时 TTL
- 最大 1000 条
- 减少重复 API 调用
"""

import time
from typing import Optional, Any
from dataclasses import dataclass, field

from loguru import logger


@dataclass
class CacheEntry:
    """缓存条目"""
    value: Any
    created_at: float
    ttl: float  # 秒
    hit_count: int = 0

    @property
    def expired(self) -> bool:
        return time.time() - self.created_at > self.ttl


class LRUCache:
    """简易 LRU 缓存（带 TTL）"""

    def __init__(self, max_size: int = 1000, default_ttl: float = 86400):
        self._store: dict[str, CacheEntry] = {}
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        entry = self._store.get(key)
        if entry is None:
            self._misses += 1
            return None

        if entry.expired:
            del self._store[key]
            self._misses += 1
            return None

        entry.hit_count += 1
        self._hits += 1
        return entry.value

    def set(self, key: str, value: Any, ttl: float = 0):
        """设置缓存值"""
        # 超出容量时淘汰最久未命中的
        if len(self._store) >= self._max_size:
            self._evict()

        self._store[key] = CacheEntry(
            value=value,
            created_at=time.time(),
            ttl=ttl or self._default_ttl,
        )

    def _evict(self):
        """淘汰最少使用的条目"""
        if not self._store:
            return
        # 淘汰 hit_count 最低且最旧的
        oldest_key = min(
            self._store.keys(),
            key=lambda k: (self._store[k].hit_count, self._store[k].created_at),
        )
        del self._store[oldest_key]

    def delete(self, key: str):
        self._store.pop(key, None)

    def clear_expired(self):
        """清理过期条目"""
        expired = [k for k, v in self._store.items() if v.expired]
        for k in expired:
            del self._store[k]
        if expired:
            logger.debug(f"缓存清理: 删除 {len(expired)} 个过期条目")

    @property
    def stats(self) -> dict:
        total = self._hits + self._misses
        return {
            "size": len(self._store),
            "max_size": self._max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{self._hits / total * 100:.1f}%" if total > 0 else "N/A",
        }


# 全局缓存实例
_product_detail_cache = LRUCache(max_size=1000, default_ttl=86400)  # 24h
_api_response_cache = LRUCache(max_size=500, default_ttl=3600)      # 1h


def get_product_detail_cache() -> LRUCache:
    return _product_detail_cache


def get_api_response_cache() -> LRUCache:
    return _api_response_cache
