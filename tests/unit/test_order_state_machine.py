"""订单状态机单元测试

覆盖：有效转换、无效转换、事件处理器注册与执行、get_allowed_transitions、
_invalid_status_handling
"""

import pytest
import pytest_asyncio

from src.services.order_state_machine import (
    OrderStatus,
    OrderStateMachine,
    InvalidTransitionError,
    VALID_TRANSITIONS,
)


# ============================================================
# VALID_TRANSITIONS 映射完整性
# ============================================================
class TestValidTransitionsMapping:
    """验证状态转换表覆盖所有 OrderStatus 枚举值"""

    def test_all_statuses_have_entry(self):
        """每个 OrderStatus 枚举值都在 VALID_TRANSITIONS 中有键"""
        for status in OrderStatus:
            assert status in VALID_TRANSITIONS, f"缺少状态: {status}"

    def test_terminal_states_have_empty_transitions(self):
        """终态（REFUNDED, CANCELLED）不允许转换"""
        assert VALID_TRANSITIONS[OrderStatus.REFUNDED] == set()
        assert VALID_TRANSITIONS[OrderStatus.CANCELLED] == set()


# ============================================================
# 有效状态转换
# ============================================================
class TestValidTransitions:
    """测试合法的状态转换路径"""

    @pytest.mark.parametrize("from_st,to_st", [
        (OrderStatus.PENDING, OrderStatus.PAID),
        (OrderStatus.PENDING, OrderStatus.CANCELLED),
        (OrderStatus.PAID, OrderStatus.PURCHASED),
        (OrderStatus.PAID, OrderStatus.REFUNDED),
        (OrderStatus.PAID, OrderStatus.DISPUTED),
        (OrderStatus.PURCHASED, OrderStatus.SHIPPING),
        (OrderStatus.PURCHASED, OrderStatus.REFUNDED),
        (OrderStatus.SHIPPING, OrderStatus.DELIVERED),
        (OrderStatus.DELIVERED, OrderStatus.COMPLETED),
        (OrderStatus.COMPLETED, OrderStatus.REFUNDED),
        (OrderStatus.DISPUTED, OrderStatus.REFUNDED),
        (OrderStatus.DISPUTED, OrderStatus.COMPLETED),
    ])
    def test_validate_transition_allowed(self, from_st, to_st):
        """合法转换返回 True"""
        sm = OrderStateMachine()
        assert sm.validate_transition(from_st, to_st) is True


# ============================================================
# 无效状态转换
# ============================================================
class TestInvalidTransitions:
    """测试非法状态转换被正确拒绝"""

    @pytest.mark.parametrize("from_st,to_st", [
        (OrderStatus.PENDING, OrderStatus.SHIPPING),      # 跳步
        (OrderStatus.PENDING, OrderStatus.COMPLETED),     # 跳多步
        (OrderStatus.PAID, OrderStatus.PENDING),          # 逆向
        (OrderStatus.COMPLETED, OrderStatus.PENDING),     # 终态回退
        (OrderStatus.REFUNDED, OrderStatus.PAID),         # 终态转换
        (OrderStatus.CANCELLED, OrderStatus.PENDING),     # 终态转换
        (OrderStatus.SHIPPING, OrderStatus.PAID),         # 逆向
    ])
    def test_validate_transition_rejected(self, from_st, to_st):
        """非法转换返回 False"""
        sm = OrderStateMachine()
        assert sm.validate_transition(from_st, to_st) is False

    @pytest.mark.asyncio
    async def test_transition_raises_on_invalid(self):
        """执行非法转换抛出 InvalidTransitionError"""
        sm = OrderStateMachine()
        with pytest.raises(InvalidTransitionError) as exc_info:
            await sm.transition("order-1", "pending", "shipping")
        assert exc_info.value.from_status == OrderStatus.PENDING
        assert exc_info.value.to_status == OrderStatus.SHIPPING


# ============================================================
# transition 执行（Mock 数据库更新）
# ============================================================
class TestTransitionExecution:
    """测试 transition 正常执行流程"""

    @pytest_asyncio.fixture(autouse=True)
    def mock_db_update(self):
        """mock _update_order_status 避免真实数据库操作"""
        import unittest.mock as mock
        with mock.patch.object(
            OrderStateMachine, "_update_order_status", return_value=None
        ):
            yield

    @pytest.mark.asyncio
    async def test_transition_returns_result_dict(self):
        """transition 返回包含 order_id / from / to / timestamp 的字典"""
        sm = OrderStateMachine()
        result = await sm.transition("o1", "pending", "paid")
        assert result["order_id"] == "o1"
        assert result["from_status"] == "pending"
        assert result["to_status"] == "paid"
        assert "timestamp" in result

    @pytest.mark.asyncio
    async def test_transition_with_extra_data(self):
        """transition 接受并传递 extra_data"""
        sm = OrderStateMachine()
        result = await sm.transition(
            "o1", "purchased", "shipping",
            extra_data={"logistics_company": "顺丰", "logistics_no": "SF123"},
        )
        assert result["to_status"] == "shipping"


# ============================================================
# 事件处理器
# ============================================================
class TestTransitionHandlers:
    """测试 on_transition 注册与触发"""

    @pytest_asyncio.fixture(autouse=True)
    def mock_db_update(self):
        import unittest.mock as mock
        with mock.patch.object(
            OrderStateMachine, "_update_order_status", return_value=None
        ):
            yield

    @pytest.mark.asyncio
    async def test_handler_called_on_transition(self):
        """注册的 handler 在对应转换时被调用"""
        sm = OrderStateMachine()
        called = []

        async def handler(order_id, data):
            called.append((order_id, data))

        sm.on_transition(OrderStatus.PENDING, OrderStatus.PAID, handler)
        await sm.transition("o1", "pending", "paid")
        assert len(called) == 1
        assert called[0][0] == "o1"

    @pytest.mark.asyncio
    async def test_handler_not_called_on_other_transition(self):
        """handler 不应在非注册转换时被调用"""
        sm = OrderStateMachine()
        called = []

        async def handler(order_id, data):
            called.append(order_id)

        sm.on_transition(OrderStatus.PENDING, OrderStatus.PAID, handler)
        await sm.transition("o1", "pending", "cancelled")
        assert len(called) == 0

    @pytest.mark.asyncio
    async def test_multiple_handlers_all_called(self):
        """同一转换注册多个 handler 均被调用"""
        sm = OrderStateMachine()
        count = [0]

        async def h1(oid, d): count[0] += 1
        async def h2(oid, d): count[0] += 1

        sm.on_transition(OrderStatus.PENDING, OrderStatus.PAID, h1)
        sm.on_transition(OrderStatus.PENDING, OrderStatus.PAID, h2)
        await sm.transition("o1", "pending", "paid")
        assert count[0] == 2

    @pytest.mark.asyncio
    async def test_handler_exception_does_not_block_transition(self):
        """handler 抛异常不影响转换继续执行"""
        sm = OrderStateMachine()

        async def bad_handler(oid, d):
            raise ValueError("boom")

        sm.on_transition(OrderStatus.PENDING, OrderStatus.PAID, bad_handler)
        result = await sm.transition("o1", "pending", "paid")
        assert result["to_status"] == "paid"


# ============================================================
# get_allowed_transitions
# ============================================================
class TestGetAllowedTransitions:
    """get_allowed_transitions 返回值测试"""

    def test_pending_allowed(self):
        sm = OrderStateMachine()
        allowed = sm.get_allowed_transitions("pending")
        assert set(allowed) == {"paid", "cancelled"}

    def test_completed_allowed(self):
        sm = OrderStateMachine()
        allowed = sm.get_allowed_transitions("completed")
        assert set(allowed) == {"refunded", "disputed"}

    def test_refunded_is_terminal(self):
        sm = OrderStateMachine()
        assert sm.get_allowed_transitions("refunded") == []

    def test_invalid_status_returns_empty(self):
        """无效状态字符串返回空列表"""
        sm = OrderStateMachine()
        assert sm.get_allowed_transitions("nonexistent") == []
