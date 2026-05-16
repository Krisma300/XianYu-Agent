"""采集Agent

从拼多多/1688采集商品，AI评分筛选适合闲鱼销售的商品
"""

from src.agents.base import BaseAgent
from loguru import logger


# AI适销评分 Prompt
SCORE_PROMPT = """你是闲鱼选品专家。评估以下商品在闲鱼的适销性。

评分维度（各20分，总分100）：
1. 价格优势：闲鱼买家追求性价比，差价越大越好
2. 需求热度：在闲鱼的搜索热度和需求量
3. 复购可能：是否容易产生复购
4. 物流便利：体积重量是否方便快递
5. 售后风险：退换货概率

商品信息：
- 名称：{title}
- 来源平台：{platform}
- 来源价格：{price}元
- 类目：{category}
- 月销：{sales}件
- 描述：{description}

建议闲鱼售价：原价的 1.1-1.5 倍
最低利润率要求：15%

输出JSON：{{"score": 75, "analysis": "分析摘要", "suggested_price": 99.0, "verdict": "select|reject"}}"""


class SourcingAgent(BaseAgent):
    """采集Agent

    职责：从拼多多/1688采集商品，AI评分筛选
    """

    def __init__(self, **kwargs):
        super().__init__(name="SourcingAgent", model_provider="openai", model_name="gpt-4o-mini", **kwargs)

    async def score_product(self, product: dict) -> dict:
        """AI评分单个商品"""
        from langchain_core.output_parsers import JsonOutputParser

        try:
            mini_llm = self.get_mini_llm()
            chain = mini_llm | JsonOutputParser()

            result = await chain.ainvoke(
                SCORE_PROMPT.format(
                    title=product.get("title", ""),
                    platform=product.get("source_type", "pdd"),
                    price=product.get("source_price", 0),
                    category=product.get("category", "未知"),
                    sales=product.get("sales_volume", 0),
                    description=product.get("description", "")[:200],
                )
            )
            return result
        except Exception as e:
            logger.error(f"商品评分失败: {e}")
            return {"score": 0, "analysis": str(e), "verdict": "reject"}

    async def run(self, state: dict) -> dict:
        """工作流节点入口"""
        raw_products = state.get("raw_products", [])
        scored = []

        for product in raw_products:
            score_result = await self.score_product(product)
            product["ai_score"] = score_result.get("score", 0)
            product["ai_analysis"] = score_result.get("analysis", "")
            product["verdict"] = score_result.get("verdict", "reject")
            product["suggested_price"] = score_result.get("suggested_price", 0)

            if product["verdict"] == "select" and product["ai_score"] >= 60:
                scored.append(product)
                logger.info(f"商品入选: {product['title']} | 评分: {product['ai_score']}")

        logger.info(f"采集完成：{len(raw_products)}个商品，{len(scored)}个入选")
        return {"scored_products": scored}
