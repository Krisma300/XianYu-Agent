"""记忆服务 - mem0 封装

提供 Agent 长期记忆能力：买家偏好、历史交互、知识积累
"""

from typing import Optional
from loguru import logger
from config.settings import get_settings

settings = get_settings()


class MemoryService:
    """Agent 记忆服务

    封装 mem0 API，提供 add/search/get/delete 操作
    支持本地模式（不依赖 mem0 API）
    """

    def __init__(self):
        self._client = None
        self._local_mode = settings.mem0_local_mode
        self._local_store: dict[str, list[dict]] = {}  # namespace -> memories

    async def _ensure_client(self):
        """确保 mem0 客户端已初始化"""
        if self._local_mode:
            return

        if self._client is None:
            try:
                from mem0 import MemoryClient
                self._client = MemoryClient(api_key=settings.mem0_api_key)
                logger.info("mem0 客户端已初始化")
            except ImportError:
                logger.warning("mem0 未安装，回退到本地模式")
                self._local_mode = True
            except Exception as e:
                logger.warning(f"mem0 连接失败，回退到本地模式: {e}")
                self._local_mode = True

    async def add(self, namespace: str, content: str, metadata: dict = None) -> str:
        """添加记忆

        Args:
            namespace: 命名空间 (如 "buyer:123" 或 "global")
            content: 记忆内容
            metadata: 元数据

        Returns:
            记忆ID
        """
        await self._ensure_client()

        memory = {
            "content": content,
            "metadata": metadata or {},
            "namespace": namespace,
            "importance": metadata.get("importance", 5) if metadata else 5,
        }

        if self._local_mode:
            if namespace not in self._local_store:
                self._local_store[namespace] = []
            memory_id = __import__("uuid").uuid4().hex[:16]
            memory["id"] = memory_id
            self._local_store[namespace].append(memory)
            return memory_id

        try:
            result = self._client.add(
                messages=content,
                user_id=namespace,
                metadata=metadata,
            )
            return result[0].get("id", "") if result else ""
        except Exception as e:
            logger.error(f"mem0 add 失败: {e}")
            return ""

    async def search(self, namespace: str, query: str, limit: int = 5) -> list[dict]:
        """搜索记忆

        Args:
            namespace: 命名空间
            query: 搜索查询
            limit: 返回数量上限
        """
        await self._ensure_client()

        if self._local_mode:
            memories = self._local_store.get(namespace, [])
            # 简单关键词匹配
            results = [
                m for m in memories
                if query.lower() in m.get("content", "").lower()
            ]
            return results[:limit]

        try:
            results = self._client.search(query, user_id=namespace, limit=limit)
            return results
        except Exception as e:
            logger.error(f"mem0 search 失败: {e}")
            return []

    async def get_all(self, namespace: str) -> list[dict]:
        """获取命名空间下所有记忆"""
        await self._ensure_client()

        if self._local_mode:
            return self._local_store.get(namespace, [])

        try:
            return self._client.get_all(user_id=namespace)
        except Exception as e:
            logger.error(f"mem0 get_all 失败: {e}")
            return []

    async def delete(self, namespace: str, memory_id: str):
        """删除记忆"""
        await self._ensure_client()

        if self._local_mode:
            if namespace in self._local_store:
                self._local_store[namespace] = [
                    m for m in self._local_store[namespace]
                    if m.get("id") != memory_id
                ]
            return

        try:
            self._client.delete(memory_id)
        except Exception as e:
            logger.error(f"mem0 delete 失败: {e}")


# 全局单例
_memory_service: Optional[MemoryService] = None


def get_memory_service() -> MemoryService:
    global _memory_service
    if _memory_service is None:
        _memory_service = MemoryService()
    return _memory_service
