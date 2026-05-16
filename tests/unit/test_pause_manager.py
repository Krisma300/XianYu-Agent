"""暂停管理器单元测试

覆盖：pause/resume/is_paused 超时自动恢复/record_message/auto_pause/get_pause_info/get_all_paused
"""

import time

import pytest
import pytest_asyncio

from src.services.pause_manager import AutoReplyPauseManager, PauseState


class TestPauseState:
    """PauseState 数据类默认值测试"""

    def test_default_values(self):
        s = PauseState()
        assert s.paused is False
        assert s.paused_at == 0
        assert s.pause_duration == 600
        assert s.pause_reason == ""
        assert s.resume_at == 0
        assert s.message_count_during_pause == 0


class TestPauseAndResume:
    """暂停与恢复基础流程"""

    @pytest.mark.asyncio
    async def test_pause_sets_state(self):
        """pause 后会话应处于暂停状态"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=30)
        assert await mgr.is_paused("s1") is True

    @pytest.mark.asyncio
    async def test_resume_clears_pause(self):
        """resume 后会话不再暂停"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=300)
        await mgr.resume("s1")
        assert await mgr.is_paused("s1") is False

    @pytest.mark.asyncio
    async def test_default_duration_used_when_zero(self):
        """duration=0 时使用默认值"""
        mgr = AutoReplyPauseManager(default_pause_seconds=120)
        await mgr.pause("s1", duration=0)
        info = mgr.get_pause_info("s1")
        assert info["remaining_seconds"] > 0
        # 剩余时间应在 120 附近（有微小时间差）
        assert info["remaining_seconds"] <= 120

    @pytest.mark.asyncio
    async def test_custom_reason_recorded(self):
        """pause 记录自定义原因"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=60, reason="manual")
        info = mgr.get_pause_info("s1")
        assert info["reason"] == "manual"

    @pytest.mark.asyncio
    async def test_resume_on_unpaused_session_is_noop(self):
        """对未暂停会话调用 resume 不抛异常"""
        mgr = AutoReplyPauseManager()
        await mgr.resume("nonexistent")


class TestIsPausedTimeout:
    """暂停超时自动恢复"""

    @pytest.mark.asyncio
    async def test_auto_resume_after_timeout(self, frozen_time):
        """暂停到期后 is_paused 自动返回 False"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=10)
        assert await mgr.is_paused("s1") is True
        frozen_time.advance(11)
        assert await mgr.is_paused("s1") is False

    @pytest.mark.asyncio
    async def test_not_expired_still_paused(self, frozen_time):
        """未到期仍然暂停"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=100)
        frozen_time.advance(50)
        assert await mgr.is_paused("s1") is True

    @pytest.mark.asyncio
    async def test_is_paused_on_unknown_session(self):
        """未记录的会话返回 False"""
        mgr = AutoReplyPauseManager()
        assert await mgr.is_paused("ghost") is False


class TestRecordMessage:
    """暂停期间消息记录"""

    @pytest.mark.asyncio
    async def test_message_count_increments(self):
        """record_message_during_pause 递增计数"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=300)
        await mgr.record_message_during_pause("s1")
        await mgr.record_message_during_pause("s1")
        info = mgr.get_pause_info("s1")
        assert info["messages_during_pause"] == 2

    @pytest.mark.asyncio
    async def test_message_not_counted_when_not_paused(self):
        """未暂停时不记录消息"""
        mgr = AutoReplyPauseManager()
        await mgr.record_message_during_pause("s1")
        info = mgr.get_pause_info("s1")
        assert info is None  # 无状态

    @pytest.mark.asyncio
    async def test_message_count_preserved_after_resume(self):
        """resume 后仍可通过 get_pause_info 查看期间消息数"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=300)
        await mgr.record_message_during_pause("s1")
        await mgr.record_message_during_pause("s1")
        await mgr.resume("s1")
        info = mgr.get_pause_info("s1")
        assert info["paused"] is False
        assert info["messages_during_pause"] == 2


class TestAutoPauseOnHumanReply:
    """检测到人工回复时自动暂停"""

    @pytest.mark.asyncio
    async def test_auto_pause_sets_reason(self):
        """auto_pause_on_human_reply 设置 reason=human_detected"""
        mgr = AutoReplyPauseManager()
        await mgr.auto_pause_on_human_reply("s1")
        info = mgr.get_pause_info("s1")
        assert info["paused"] is True
        assert info["reason"] == "human_detected"


class TestGetPauseInfo:
    """get_pause_info 返回值测试"""

    @pytest.mark.asyncio
    async def test_info_for_paused_session(self, frozen_time):
        """暂停会话返回完整信息"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=60, reason="manual")
        info = mgr.get_pause_info("s1")
        assert info["paused"] is True
        assert info["reason"] == "manual"
        assert info["remaining_seconds"] > 0
        assert info["messages_during_pause"] == 0

    @pytest.mark.asyncio
    async def test_info_for_unknown_session(self):
        """不存在的会话返回 None"""
        mgr = AutoReplyPauseManager()
        assert mgr.get_pause_info("nope") is None

    @pytest.mark.asyncio
    async def test_info_for_resumed_session(self):
        """已恢复的会话 paused=False"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=300)
        await mgr.resume("s1")
        info = mgr.get_pause_info("s1")
        assert info["paused"] is False
        assert info["remaining_seconds"] == 0


class TestGetAllPaused:
    """get_all_paused 测试"""

    @pytest.mark.asyncio
    async def test_returns_paused_sessions(self):
        """返回当前暂停的会话 ID 列表"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("a", duration=300)
        await mgr.pause("b", duration=300)
        await mgr.pause("c", duration=300)
        await mgr.resume("b")
        paused = mgr.get_all_paused()
        assert "a" in paused
        assert "b" not in paused
        assert "c" in paused

    @pytest.mark.asyncio
    async def test_expired_not_included(self, frozen_time):
        """超时的会话不包含在结果中"""
        mgr = AutoReplyPauseManager()
        await mgr.pause("s1", duration=10)
        frozen_time.advance(11)
        assert "s1" not in mgr.get_all_paused()

    @pytest.mark.asyncio
    async def test_empty_when_none_paused(self):
        """无暂停会话时返回空列表"""
        mgr = AutoReplyPauseManager()
        assert mgr.get_all_paused() == []


class TestConcurrency:
    """并发操作测试"""

    @pytest.mark.asyncio
    async def test_concurrent_pause_same_session(self):
        """对同一会话并发 pause 最终状态一致"""
        import asyncio
        mgr = AutoReplyPauseManager()
        await asyncio.gather(
            mgr.pause("s1", duration=100, reason="r1"),
            mgr.pause("s1", duration=200, reason="r2"),
            mgr.pause("s1", duration=300, reason="r3"),
        )
        assert await mgr.is_paused("s1") is True
        info = mgr.get_pause_info("s1")
        assert info["paused"] is True
