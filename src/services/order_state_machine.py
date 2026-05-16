"""订单状态机

参考 xianyu-auto-reply-fix 的 OrderStatusHandler：
- 严格的状态转换校验（防止非法跳转）
- 状态变更事件通知
- 每个状态转换执行对应的业务逻辑
"""

from enum import Enum
from typing import Optional, Callable, Awaitable
from datetime import datetime

from loguru import logger


class OrderStatus(Enum):
    """订单状态枚举"""
    PENDING = "pending"           # 待付款
    PAID = "paid"                 # 已付款
    PURCHASED = "purchased"       # 已代拍
    SHIPPING = "shipping"         # 运输中
    DELIVERED = "delivered"       # 已签收
    COMPLETED = "completed"       # 已完成
    REFUNDED = "refunded"         # 已退款
    DISPUTED = "disputed"         # 争议中
    CANCELLED = "cancelled"       # 已取消


# 合法的状态转换表
# 格式: 当前状态 -> 允许转换到的状态集合
VALID_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {
        OrderStatus.PAID,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PAID: {
        OrderStatus.PURCHASED,
        OrderStatus.REFUNDED,
        OrderStatus.DISPUTED,
    },
    OrderStatus.PURCHASED: {
        OrderStatus.SHIPPING,
        OrderStatus.REFUNDED,
        OrderStatus.DISPUTED,
    },
    OrderStatus.SHIPPING: {
        OrderStatus.DELIVERED,
        OrderStatus.REFUNDED,
        OrderStatus.DISPUTED,
    },
    OrderStatus.DELIVERED: {
        OrderStatus.COMPLETED,
        OrderStatus.REFUNDED,
        OrderStatus.DISPUTED,
    },
    OrderStatus.COMPLETED: {
        OrderStatus.REFUNDED,  # 售后期内可退款
        OrderStatus.DISPUTED,
    },
    OrderStatus.REFUNDED: set(),    # 终态
    OrderStatus.DISPUTED: {
        OrderStatus.REFUNDED,
        OrderStatus.COMPLETED,
    },
    OrderStatus.CANCELLED: set(),   # 终态
}


class InvalidTransitionError(Exception):
    """非法状态转换异常"""
    def __init__(self, from_status: OrderStatus, to_status: OrderStatus):
        self.from_status = from_status
        self.to_status = to_status
        super().__init__(
            f"非法状态转换: {from_status.value} -> {to_status.value}"
        )


class OrderStateMachine:
    """订单状态机

    职责：
    1. 校验状态转换合法性
    2. 执行状态转换前后的业务逻辑
    3. 触发状态变更事件
    """

    def __init__(self):
        self._transition_handlers: dict[
            tuple[OrderStatus, OrderStatus],
            list[Callable[[str, dict], Awaitable[None]]]
        ] = {}

    def on_transition(
        self,
        from_status: OrderStatus,
        to_status: OrderStatus,
        handler: Callable[[str, dict], Awaitable[None]],
    ):
        """注册状态转换处理器

        Args:
            from_status: 源状态
            to_status: 目标状态
            handler: 处理函数 (order_id, extra_data) -> None
        """
        key = (from_status, to_status)
        if key not in self._transition_handlers:
            self._transition_handlers[key] = []
        self._transition_handlers[key].append(handler)

    def validate_transition(self, from_status: OrderStatus, to_status: OrderStatus) -> bool:
        """校验状态转换是否合法"""
        allowed = VALID_TRANSITIONS.get(from_status, set())
        return to_status in allowed

    async def transition(
        self,
        order_id: str,
        current_status: str,
        target_status: str,
        extra_data: dict = None,
    ) -> dict:
        """执行状态转换

        Args:
            order_id: 订单ID
            current_status: 当前状态（字符串）
            target_status: 目标状态（字符串）
            extra_data: 额外数据（如物流单号等）

        Returns:
            转换结果

        Raises:
            InvalidTransitionError: 非法状态转换
        """
        from_st = OrderStatus(current_status)
        to_st = OrderStatus(target_status)

        # 校验
        if not self.validate_transition(from_st, to_st):
            raise InvalidTransitionError(from_st, to_st)

        # 执行转换前处理器
        extra_data = extra_data or {}
        handlers = self._transition_handlers.get((from_st, to_st), [])
        for handler in handlers:
            try:
                await handler(order_id, extra_data)
            except Exception as e:
                logger.error(f"状态转换处理器异常: {from_st.value}->{to_st.value} | {e}")

        logger.info(f"订单 {order_id} 状态转换: {from_st.value} -> {to_st.value}")

        # 更新数据库
        await self._update_order_status(order_id, to_st, extra_data)

        return {
            "order_id": order_id,
            "from_status": from_st.value,
            "to_status": to_st.value,
            "timestamp": datetime.utcnow().isoformat(),
        }

    async def _update_order_status(
        self, order_id: str, target_status: OrderStatus, extra_data: dict
    ):
        """更新数据库中的订单状态"""
        try:
            from sqlalchemy import update
            from datetime import datetime
            from src.database.engine import async_session_factory
            from src.database.models import Order

            values = {
                "status": target_status.value,
                "updated_at": datetime.utcnow(),
            }

            # 按状态填充时间戳和额外字段
            if target_status == OrderStatus.PAID:
                values["paid_at"] = datetime.utcnow()
            elif target_status == OrderStatus.SHIPPING:
                values["shipped_at"] = datetime.utcnow()
                values["logistics_company"] = extra_data.get("logistics_company", "")
                values["logistics_no"] = extra_data.get("logistics_no", "")
            elif target_status == OrderStatus.DELIVERED:
                values["delivered_at"] = datetime.utcnow()
            elif target_status == OrderStatus.COMPLETED:
                values["completed_at"] = datetime.utcnow()
            elif target_status == OrderStatus.REFUNDED:
                values["refunded_at"] = datetime.utcnow()

            async with async_session_factory() as session:
                await session.execute(
                    update(Order).where(Order.id == order_id).values(**values)
                )
                await session.commit()

        except Exception as e:
            logger.error(f"更新订单状态失败: {order_id} -> {target_status.value} | {e}")

    def get_allowed_transitions(self, current_status: str) -> list[str]:
        """获取当前状态允许转换到的状态列表"""
        try:
            from_st = OrderStatus(current_status)
            allowed = VALID_TRANSITIONS.get(from_st, set())
            return [s.value for s in allowed]
        except ValueError:
            return []


# 全局单例
_state_machine: Optional[OrderStateMachine] = None


def get_order_state_machine() -> OrderStateMachine:
    global _state_machine
    if _state_machine is None:
        _state_machine = OrderStateMachine()
    return _state_machine
