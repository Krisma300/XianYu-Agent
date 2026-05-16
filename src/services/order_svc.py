"""订单服务

订单创建、状态流转、代拍管理
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from loguru import logger

from src.database.engine import async_session_factory
from src.database.models import Order, ProxyOrder, Profit, XianyuProduct
from src.utils.helpers import generate_id, calculate_profit


class OrderService:
    """订单服务"""

    async def create_order(self, data: dict) -> str:
        """创建闲鱼订单"""
        order_id = generate_id()

        async with async_session_factory() as session:
            order = Order(
                id=order_id,
                account_id=data["account_id"],
                xianyu_product_id=data["xianyu_product_id"],
                buyer_id=data.get("buyer_id", ""),
                buyer_name=data.get("buyer_name", ""),
                buyer_phone=data.get("buyer_phone", ""),
                buyer_address=data.get("buyer_address", ""),
                selling_price=data["selling_price"],
                shipping_fee=data.get("shipping_fee", 0),
                status="pending",
            )
            session.add(order)
            await session.commit()

        logger.info(f"订单已创建: {order_id}")
        return order_id

    async def update_order_status(self, order_id: str, status: str, **kwargs):
        """更新订单状态"""
        async with async_session_factory() as session:
            values = {"status": status, "updated_at": datetime.utcnow()}

            if status == "paid":
                values["paid_at"] = datetime.utcnow()
            elif status == "shipped":
                values["shipped_at"] = datetime.utcnow()
                values.update(kwargs)  # logistics_company, logistics_no
            elif status == "delivered":
                values["delivered_at"] = datetime.utcnow()
            elif status == "completed":
                values["completed_at"] = datetime.utcnow()

            await session.execute(
                update(Order).where(Order.id == order_id).values(**values)
            )
            await session.commit()

        logger.info(f"订单状态更新: {order_id} -> {status}")

    async def create_proxy_order(self, order_id: str, data: dict) -> str:
        """创建代拍订单"""
        proxy_id = generate_id()

        async with async_session_factory() as session:
            proxy = ProxyOrder(
                id=proxy_id,
                order_id=order_id,
                source_platform=data["source_platform"],
                source_product_id=data.get("source_product_id", ""),
                source_url=data.get("source_url", ""),
                quantity=data.get("quantity", 1),
                unit_cost=data["unit_cost"],
                total_cost=data["total_cost"],
                shipping_cost=data.get("shipping_cost", 0),
                receiver_name=data.get("receiver_name", ""),
                receiver_phone=data.get("receiver_phone", ""),
                receiver_address=data.get("receiver_address", ""),
                status="pending",
            )
            session.add(proxy)
            await session.commit()

        logger.info(f"代拍订单已创建: {proxy_id}")
        return proxy_id

    async def create_profit_record(self, order_id: str, account_id: str, order_data: dict):
        """创建利润记录"""
        profit_info = calculate_profit(
            sell_price=order_data["selling_price"],
            cost=order_data.get("product_cost", 0),
            shipping_fee=order_data.get("shipping_cost", 0),
            platform_fee=order_data.get("platform_fee", 0),
        )

        async with async_session_factory() as session:
            profit = Profit(
                id=generate_id(),
                order_id=order_id,
                account_id=account_id,
                revenue=order_data["selling_price"],
                shipping_income=order_data.get("shipping_fee", 0),
                product_cost=order_data.get("product_cost", 0),
                shipping_cost=order_data.get("shipping_cost", 0),
                platform_fee=order_data.get("platform_fee", 0),
                gross_profit=profit_info["net_profit"],
                net_profit=profit_info["net_profit"],
                margin_pct=profit_info["margin_pct"],
                profit_date=datetime.utcnow(),
            )
            session.add(profit)
            await session.commit()

        logger.info(f"利润记录已创建: order={order_id} | 利润=¥{profit_info['net_profit']}")


# 全局单例
_order_svc: Optional[OrderService] = None


def get_order_service() -> OrderService:
    global _order_svc
    if _order_svc is None:
        _order_svc = OrderService()
    return _order_svc
