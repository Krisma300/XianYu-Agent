"""内容生成服务

封装 LLM 调用逻辑，供 Agent 和 API 层共用
"""

from src.agents.content_agent import ContentAgent
from loguru import logger

# 全局 Agent 实例
_content_agent: ContentAgent = None


def get_content_agent() -> ContentAgent:
    global _content_agent
    if _content_agent is None:
        _content_agent = ContentAgent()
    return _content_agent


async def generate_xianyu_content(product_info: dict) -> dict:
    """为商品生成闲鱼标题+文案+标签"""
    agent = get_content_agent()
    return await agent.generate_all(product_info)


async def generate_title_only(product_info: dict) -> str:
    """仅生成标题"""
    agent = get_content_agent()
    return await agent.generate_title(product_info)
