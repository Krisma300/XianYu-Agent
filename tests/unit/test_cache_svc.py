"""LRUCache 单元测试

覆盖：get/set/evict/TTL 过期/clear_expired/stats 容量边界
"""

import time
from unittest.mock import patch

import pytest

from src.services.cache_svc import LRUCache, CacheEntry


class TestCacheEntry:
    """CacheEntry 数据类测试"""

    def test_expired_false_when_within_ttl(self):
        """条目在 TTL 内不应过期"""
        entry = CacheEntry(value="v", created_at=time.time(), ttl=100)
        assert entry.expired is False

    def test_expired_true_when_past_ttl(self):
        """条目超过 TTL 应标记为过期"""
        entry = CacheEntry(value="v", created_at=time.time() - 200, ttl=100)
        assert entry.expired is True


class TestLRUCacheBasic:
    """LRUCache 基础 get/set 测试"""

    def test_set_and_get(self):
        """设置后能正确取回"""
        cache = LRUCache(max_size=10)
        cache.set("k1", "v1")
        assert cache.get("k1") == "v1"

    def test_get_missing_key_returns_none(self):
        """不存在的 key 返回 None"""
        cache = LRUCache()
        assert cache.get("nonexistent") is None

    def test_set_overwrite(self):
        """同 key 重复 set 覆盖旧值"""
        cache = LRUCache()
        cache.set("k", "old")
        cache.set("k", "new")
        assert cache.get("k") == "new"

    def test_delete_existing_key(self):
        """delete 移除已存在的 key"""
        cache = LRUCache()
        cache.set("k", "v")
        cache.delete("k")
        assert cache.get("k") is None

    def test_delete_nonexistent_key_no_error(self):
        """delete 不存在的 key 不抛异常"""
        cache = LRUCache()
        cache.delete("ghost")  # 不应抛出


class TestLRUCacheTTL:
    """TTL 过期逻辑测试"""

    def test_get_expired_entry_returns_none(self, frozen_time):
        """过期条目 get 返回 None"""
        cache = LRUCache(default_ttl=10)
        cache.set("k", "v", ttl=10)
        frozen_time.advance(11)
        assert cache.get("k") is None

    def test_expired_entry_removed_from_store(self, frozen_time):
        """过期条目被自动从 store 中删除"""
        cache = LRUCache(default_ttl=5)
        cache.set("k", "v", ttl=5)
        frozen_time.advance(6)
        cache.get("k")  # 触发清理
        assert cache.stats["size"] == 0

    def test_custom_ttl_overrides_default(self, frozen_time):
        """set 中的 ttl 参数覆盖 default_ttl"""
        cache = LRUCache(default_ttl=100)
        cache.set("k", "v", ttl=2)
        frozen_time.advance(3)
        assert cache.get("k") is None

    def test_clear_expired_removes_only_expired(self, frozen_time):
        """clear_expired 仅删除过期条目"""
        cache = LRUCache(default_ttl=10)
        cache.set("fresh", "v1", ttl=10)
        frozen_time.advance(5)
        cache.set("old", "v2", ttl=1)  # 这条将在 +1s 过期
        frozen_time.advance(2)
        cache.clear_expired()
        assert cache.get("fresh") == "v1"
        assert cache.get("old") is None


class TestLRUCacheEviction:
    """容量淘汰逻辑测试"""

    def test_evict_on_overflow(self):
        """超出 max_size 时自动淘汰"""
        cache = LRUCache(max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)  # 触发淘汰
        assert cache.stats["size"] == 3

    def test_evict_removes_least_hit_entry(self):
        """淘汰 hit_count 最低的条目"""
        cache = LRUCache(max_size=3)
        cache.set("hot", "v1")
        cache.get("hot")  # hit_count = 1
        cache.get("hot")  # hit_count = 2
        cache.set("warm", "v2")
        cache.get("warm")  # hit_count = 1
        cache.set("cold", "v3")  # hit_count = 0
        cache.set("new", "v4")  # 淘汰 cold (hit_count=0)
        assert cache.get("cold") is None
        assert cache.get("hot") == "v1"

    def test_evict_among_same_hitcount_picks_oldest(self):
        """hit_count 相同时淘汰最旧的"""
        cache = LRUCache(max_size=2)
        cache.set("first", "v1")
        cache.set("second", "v2")
        cache.set("third", "v3")  # first 最旧且 hit_count=0
        assert cache.get("first") is None
        assert cache.get("second") == "v2"

    def test_evict_on_empty_store_is_noop(self):
        """空 store 上调用 _evict 不抛异常"""
        cache = LRUCache(max_size=0)
        cache._evict()  # 不应抛出


class TestLRUCacheHitTracking:
    """命中计数与统计测试"""

    def test_hit_count_increments(self):
        """每次 get 命中递增 entry.hit_count"""
        cache = LRUCache()
        cache.set("k", "v")
        cache.get("k")
        cache.get("k")
        cache.get("k")
        # 通过 stats 间接验证 hits
        assert cache.stats["hits"] == 3

    def test_miss_count_on_missing_key(self):
        """miss 计数在 key 不存在时递增"""
        cache = LRUCache()
        cache.get("no1")
        cache.get("no2")
        assert cache.stats["misses"] == 2

    def test_miss_count_on_expired_key(self, frozen_time):
        """miss 计数在 key 过期时递增"""
        cache = LRUCache(default_ttl=5)
        cache.set("k", "v", ttl=5)
        frozen_time.advance(6)
        cache.get("k")
        assert cache.stats["misses"] == 1


class TestLRUCacheStats:
    """stats 属性测试"""

    def test_stats_initial_state(self):
        """初始状态统计"""
        cache = LRUCache(max_size=100)
        s = cache.stats
        assert s["size"] == 0
        assert s["max_size"] == 100
        assert s["hits"] == 0
        assert s["misses"] == 0
        assert s["hit_rate"] == "N/A"

    def test_stats_hit_rate_calculation(self):
        """hit_rate 正确计算"""
        cache = LRUCache()
        cache.set("k", "v")
        cache.get("k")   # hit
        cache.get("k")   # hit
        cache.get("x")   # miss
        s = cache.stats
        assert s["hits"] == 2
        assert s["misses"] == 1
        assert s["hit_rate"] == "66.7%"

    def test_stats_size_reflects_entries(self):
        """size 反映当前条目数"""
        cache = LRUCache()
        cache.set("a", 1)
        cache.set("b", 2)
        assert cache.stats["size"] == 2
        cache.delete("a")
        assert cache.stats["size"] == 1
