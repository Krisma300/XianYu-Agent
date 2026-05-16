"""财务Agent

利润计算、报表生成、成本分析
"""

from src.agents.base import BaseAgent
from src.utils.helpers import calculate_profit
from loguru import logger


class FinanceAgent(BaseAgent):
    """财务Agent

    职责：计算利润、生成财务报表
    """

    def __init__(self, **kwargs):
        super().__init__(name="FinanceAgent", model_provider="openai", model_name="gpt-4o-mini", **kwargs)

    def calculate_order_profit(self, order: dict) -> dict:
        """计算单笔订单利润"""
        return calculate_profit(
            sell_price=order.get("selling_price", 0),
            cost=order.get("product_cost", 0),
            shipping_fee=order.get("shipping_cost", 0),
            platform_fee=order.get("platform_fee", 0),
            packaging_cost=order.get("packaging_cost", 0),
        )

    async def run(self, state: dict) -> dict:
        """工作流节点入口"""
        orders = state.get("orders", [])
        profit_records = [self.calculate_order_profit(o) for o in orders]

        total_revenue = sum(p["sell_price"] for p in profit_records)
        total_profit = sum(p["net_profit"] for p in profit_records)

        summary = {
            "total_orders": len(orders),
            "total_revenue": total_revenue,
            "total_profit": total_profit,
            "avg_margin": (total_profit / total_revenue * 100) if total_revenue > 0 else 0,
        }

        logger.info(f"利润统计: {summary}")
        return {"profit_records": profit_records, "summary": summary}
