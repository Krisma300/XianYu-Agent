"""发布工作流 - LangGraph StateGraph

流程：生成内容 → 图片处理 → 去重检查 → 发布到闲鱼
参考 LangGraph 的条件分支和重试机制
"""

from langgraph.graph import StateGraph, END

from src.workflows.state import PublishingState
from src.agents.content_agent import ContentAgent
from src.agents.image_agent import ImageAgent
from src.agents.publishing_agent import PublishingAgent
from loguru import logger

content_agent = ContentAgent()
image_agent = ImageAgent()
publishing_agent = PublishingAgent()


async def generate_content_node(state: PublishingState) -> dict:
    """节点：AI生成标题/文案/标签"""
    logger.info(f"[发布工作流] 生成内容: product={state.get('product_id')}")
    result = await content_agent.run(state)
    return result


async def process_images_node(state: PublishingState) -> dict:
    """节点：图片去重+处理"""
    logger.info(f"[发布工作流] 处理图片")
    result = await image_agent.run({
        "source_images": state.get("processed_images", []),
    })
    return result


async def check_duplicate_node(state: PublishingState) -> dict:
    """节点：检查内容是否重复"""
    # TODO: 与已发布商品对比去重
    return {"errors": []}


async def publish_node(state: PublishingState) -> dict:
    """节点：发布到闲鱼"""
    logger.info(f"[发布工作流] 开始发布: account={state.get('account_id')}")
    result = await publishing_agent.run(state)
    return result


async def error_handler_node(state: PublishingState) -> dict:
    """节点：错误处理 + 重试"""
    retry_count = state.get("retry_count", 0) + 1
    logger.warning(f"[发布工作流] 重试 {retry_count}/{state.get('max_retries', 3)}")
    return {"retry_count": retry_count}


def should_publish(state: PublishingState) -> str:
    """条件分支：是否继续发布"""
    errors = state.get("errors", [])
    if errors:
        return "handle_error"
    return "publish"


def should_retry(state: PublishingState) -> str:
    """条件分支：是否重试"""
    result = state.get("publish_result", {})
    if result and result.get("success"):
        return "end"
    if state.get("retry_count", 0) >= state.get("max_retries", 3):
        return "end"
    return "handle_error"


def build_publishing_workflow():
    """构建发布工作流"""
    graph = StateGraph(PublishingState)

    # 添加节点
    graph.add_node("generate_content", generate_content_node)
    graph.add_node("process_images", process_images_node)
    graph.add_node("check_duplicate", check_duplicate_node)
    graph.add_node("publish", publish_node)
    graph.add_node("handle_error", error_handler_node)

    # 入口
    graph.set_entry_point("generate_content")

    # 线性边
    graph.add_edge("generate_content", "process_images")
    graph.add_edge("process_images", "check_duplicate")

    # 条件分支：去重检查
    graph.add_conditional_edges(
        "check_duplicate",
        should_publish,
        {"publish": "publish", "handle_error": "handle_error"},
    )

    # 条件分支：发布结果
    graph.add_conditional_edges(
        "publish",
        should_retry,
        {"end": END, "handle_error": "handle_error"},
    )

    # 错误处理 → 重试生成
    graph.add_edge("handle_error", "generate_content")

    return graph.compile()


# 编译工作流
publishing_workflow = build_publishing_workflow()
