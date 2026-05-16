"""人工介入暂停机制

参考 xianyu-auto-reply-fix 的 AutoReplyPauseManager：
- 检测到卖家手动发消息时，自动暂停 AI 回复
- 暂停期间的消息只记录不回复
- 暂停时间到期后自动恢复

解决痛点：卖家想亲自和买家聊时，AI 不会抢话
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

from loguru import logger


@dataclass
class PauseState:
    """暂停状态"""
    paused: bool = False
    paused_at: float = 0
    pause_duration: int = 600  # 默认暂停 10 分钟
    pause_reason: str = ""  # manual=人工触发 / timeout=超时自动
    resume_at: float = 0
    message_count_during_pause: int = 0  # 暂停期间收到的消息数


class AutoReplyPauseManager:
    """自动回复暂停管理器

    每个会话独立管理暂停状态，参考 xianyu-auto-reply-fix 的设计。
    """

    def __init__(self, default_pause_seconds: int = 600):
        self._sessions: dict[str, PauseState] = {}  # session_id -> PauseState
        self._default_pause = default_pause_seconds
        self._lock = asyncio.Lock()

    async def pause(self, session_id: str, duration: int = 0, reason: str = "manual"):
        """暂停指定会话的 AI 回复

        Args:
            session_id: 会话ID
            duration: 暂停时长（秒），0 则使用默认值
            reason: 暂停原因
        """
        async with self._lock:
            duration = duration or self._default_pause
            now = time.time()

            self._sessions[session_id] = PauseState(
                paused=True,
                paused_at=now,
                pause_duration=duration,
                pause_reason=reason,
                resume_at=now + duration,
            )

        logger.info(f"会话 {session_id} 已暂停 {duration}s (原因: {reason})")

    async def resume(self, session_id: str):
        """手动恢复指定会话"""
        async with self._lock:
            state = self._sessions.get(session_id)
            if state:
                msg_count = state.message_count_during_pause
                state.paused = False
                logger.info(f"会话 {session_id} 已手动恢复（暂停期间收到 {msg_count} 条消息）")

    async def is_paused(self, session_id: str) -> bool:
        """检查会话是否处于暂停状态"""
        state = self._sessions.get(session_id)
        if not state or not state.paused:
            return False

        # 检查是否到期自动恢复
        if time.time() >= state.resume_at:
            async with self._lock:
                state.paused = False
                logger.info(
                    f"会话 {session_id} 暂停到期自动恢复 "
                    f"（暂停期间收到 {state.message_count_during_pause} 条消息）"
                )
            return False

        return True

    async def record_message_during_pause(self, session_id: str):
        """记录暂停期间收到的消息数"""
        state = self._sessions.get(session_id)
        if state and state.paused:
            state.message_count_during_pause += 1

    async def auto_pause_on_human_reply(self, session_id: str):
        """当检测到卖家手动回复时自动暂停

        关键逻辑：如果系统发出了一条消息但不是 AI 发的（即人工发的），
        则自动暂停该会话的 AI 回复
        """
        await self.pause(session_id, reason="human_detected")
        logger.info(f"检测到人工回复，会话 {session_id} 自动暂停")

    def get_pause_info(self, session_id: str) -> Optional[dict]:
        """获取暂停信息（供 API 查询）"""
        state = self._sessions.get(session_id)
        if not state:
            return None

        remaining = max(0, state.resume_at - time.time()) if state.paused else 0
        return {
            "paused": state.paused,
            "reason": state.pause_reason,
            "paused_at": state.paused_at,
            "remaining_seconds": int(remaining),
            "messages_during_pause": state.message_count_during_pause,
        }

    def get_all_paused(self) -> list[str]:
        """获取所有当前暂停的会话ID"""
        now = time.time()
        return [
            sid for sid, state in self._sessions.items()
            if state.paused and now < state.resume_at
        ]


# 全局单例
_pause_manager: Optional[AutoReplyPauseManager] = None


def get_pause_manager() -> AutoReplyPauseManager:
    global _pause_manager
    if _pause_manager is None:
        _pause_manager = AutoReplyPauseManager()
    return _pause_manager
