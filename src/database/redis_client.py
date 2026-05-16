"""Redis 客户端封装"""

import json
from typing import Any, Optional
from redis.asyncio import Redis

from config.settings import get_settings

settings = get_settings()

# 全局 Redis 实例
_redis: Optional[Redis] = None


async def get_redis() -> Redis:
    """获取 Redis 连接"""
    global _redis
    if _redis is None:
        _redis = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis


async def close_redis():
    """关闭 Redis 连接"""
    global _redis
    if _redis:
        await _redis.close()
        _redis = None


class RedisQueue:
    """基于 Redis List 的简单任务队列"""

    def __init__(self, queue_name: str):
        self.queue_name = f"queue:{queue_name}"

    async def push(self, data: dict):
        """入队"""
        redis = await get_redis()
        await redis.lpush(self.queue_name, json.dumps(data, ensure_ascii=False))

    async def pop(self, timeout: int = 0) -> Optional[dict]:
        """出队（阻塞）"""
        redis = await get_redis()
        result = await redis.brpop(self.queue_name, timeout=timeout)
        if result:
            _, data = result
            return json.loads(data)
        return None

    async def length(self) -> int:
        """队列长度"""
        redis = await get_redis()
        return await redis.llen(self.queue_name)


class RedisCache:
    """Redis 缓存封装"""

    @staticmethod
    async def get(key: str) -> Optional[Any]:
        redis = await get_redis()
        data = await redis.get(f"cache:{key}")
        if data:
            return json.loads(data)
        return None

    @staticmethod
    async def set(key: str, value: Any, ttl: int = 3600):
        redis = await get_redis()
        await redis.setex(f"cache:{key}", ttl, json.dumps(value, ensure_ascii=False))

    @staticmethod
    async def delete(key: str):
        redis = await get_redis()
        await redis.delete(f"cache:{key}")


class RedisStream:
    """Redis Stream 消息队列"""

    def __init__(self, stream_name: str):
        self.stream_name = f"stream:{stream_name}"

    async def add(self, data: dict) -> str:
        """添加消息"""
        redis = await get_redis()
        return await redis.xadd(self.stream_name, data)

    async def read(self, last_id: str = "0", count: int = 10) -> list:
        """读取消息"""
        redis = await get_redis()
        results = await redis.xread({self.stream_name: last_id}, count=count, block=5000)
        messages = []
        for stream, entries in results:
            for msg_id, data in entries:
                messages.append({"id": msg_id, **data})
        return messages

    async def trim(self, max_len: int = 10000):
        """裁剪Stream"""
        redis = await get_redis()
        await redis.xtrim(self.stream_name, maxlen=max_len, approximate=True)
