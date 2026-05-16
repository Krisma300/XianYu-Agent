"""选品工作流 - LangGraph StateGraph

流程：并行采集 → AI评分 → 阈值过滤 → 去重检查 → 保存候选
节点间使用条件路由控制流转
"""

import asyncio

from langgraph.graph import StateGraph, END

from src.workflows.state import SourcingState
from src.agents.sourcing_agent import SourcingAgent
from src.services.source_pdd import PDDSourceAdapter
from src.services.source_1688 import Source1688Adapter
from loguru import logger

sourcing_agent = SourcingAgent()
pdd_adapter = PDDSourceAdapter()
adapter_1688 = Source1688Adapter()

SCORE_THRESHOLD = 60


async def fetch_sources_node(state: SourcingState) -> dict:
    """节点：并行从拼多多和1688获取候选商品"""
    keywords = state.get("keywords", [])
    platform = state.get("platform", "both")

    tasks = []
    for keyword in keywords:
        if platform in ("pdd", "both"):
            tasks.append(pdd_adapter.search(keyword))
        if platform in ("1688", "both"):
            tasks.append(adapter_1688.search(keyword))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    raw_products = []
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"采集异常: {result}")
            continue
        raw_products.extend(result)

    logger.info(f"[选品工作流] 采集完成: {len(raw_products)} 个商品")
    return {"raw_products": raw_products}


async def score_products_node(state: SourcingState) -> dict:
    """节点：调用SourcingAgent进行5维度评分"""
    raw_products = state.get("raw_products", [])
    logger.info(f"[选品工作流] 开始评分: {len(raw_products)} 个商品")
    result = await sourcing_agent.run(state)
    return result


def route_after_score(state: SourcingState) -> str:
    """条件路由：评分后判断是否有通过的商品"""
    scored = state.get("scored_products", [])
    if not scored:
        logger.info("[选品工作流] 无商品通过评分阈值，结束流程")
        return "end"
    return "filter"


async def filter_threshold_node(state: SourcingState) -> dict:
    """节点：过滤低于阈值的商品"""
    scored = state.get("scored_products", [])
    filtered = [p for p in scored if p.get("ai_score", 0) >= SCORE_THRESHOLD]

    dropped = len(scored) - len(filtered)
    logger.info(
        f"[选品工作流] 阈值过滤: 保留 {len(filtered)} 个，丢弃 {dropped} 个（阈值={SCORE_THRESHOLD}）"
    )
    return {"scored_products": filtered}


async def check_duplicate_node(state: SourcingState) -> dict:
    """节点：检查是否已存在于商品库"""
    scored = state.get("scored_products", [])
    # TODO: 接入实际商品库查询，按 source_type + source_id 去重
    # 当前暂不做过滤，全部视为新商品
    logger.info(f"[选品工作流] 去重检查: {len(scored)} 个待入库")
    return {"scored_products": scored}


def route_after_duplicate(state: SourcingState) -> str:
    """条件路由：去重后判断是否有新商品需要保存"""
    scored = state.get("scored_products", [])
    if not scored:
        logger.info("[选品工作流] 所有商品均已存在，结束流程")
        return "end"
    return "save"


async def save_candidates_node(state: SourcingState) -> dict:
    """节点：保存通过筛选的候选商品到数据库"""
    scored = state.get("scored_products", [])
    saved_ids = []

    # TODO: 接入实际数据库写入
    for product in scored:
        source_id = product.get("source_id", "")
        saved_ids.append(source_id)

    logger.info(f"[选品工作流] 保存完成: {len(saved_ids)} 个候选商品")
    return {"saved_product_ids": saved_ids}


def build_sourcing_workflow():
    """构建选品工作流"""
    graph = StateGraph(SourcingState)

    # 添加节点
    graph.add_node("fetch_sources", fetch_sources_node)
    graph.add_node("score_products", score_products_node)
    graph.add_node("filter_threshold", filter_threshold_node)
    graph.add_node("check_duplicate", check_duplicate_node)
    graph.add_node("save_candidates", save_candidates_node)

    # 入口
    graph.set_entry_point("fetch_sources")

    # 采集 → 评分
    graph.add_edge("fetch_sources", "score_products")

    # 条件分支：评分结果
    graph.add_conditional_edges(
        "score_products",
        route_after_score,
        {"filter": "filter_threshold", "end": END},
    )

    # 阈值过滤 → 去重检查
    graph.add_edge("filter_threshold", "check_duplicate")

    # 条件分支：去重结果
    graph.add_conditional_edges(
        "check_duplicate",
        route_after_duplicate,
        {"save": "save_candidates", "end": END},
    )

    # 保存 → 结束
    graph.add_edge("save_candidates", END)

    return graph.compile()


# 导出工作流单例
sourcing_workflow = build_sourcing_workflow()
