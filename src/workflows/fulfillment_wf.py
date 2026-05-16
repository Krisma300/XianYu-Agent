"""履约工作流 - LangGraph StateGraph

流程：确认订单 → 代下单 → 获取物流 → 通知买家
"""

from langgraph.graph import StateGraph, END

from src.workflows.state import FulfillmentState
from loguru import logger


async def validate_order_node(state: FulfillmentState) -> dict:
    """节点：验证订单信息"""
    logger.info(f"[履约工作流] 验证订单: order={state.get('order_id')}")
    return {}


async def proxy_order_node(state: FulfillmentState) -> dict:
    """节点：去拼多多/1688代下单"""
    logger.info(f"[履约工作流] 执行代下单")
    # TODO: 实现代拍逻辑
    return {"proxy_order_result": {"status": "ordered"}}


async def get_logistics_node(state: FulfillmentState) -> dict:
    """节点：获取物流单号"""
    logger.info(f"[履约工作流] 获取物流信息")
    return {"logistics_info": {"carrier": "pending", "tracking_no": "pending"}}


async def notify_buyer_node(state: FulfillmentState) -> dict:
    """节点：通知买家发货信息"""
    logger.info(f"[履约工作流] 通知买家")
    return {"buyer_notified": True}


async def handle_error_node(state: FulfillmentState) -> dict:
    """节点：错误处理"""
    errors = state.get("errors", [])
    logger.error(f"[履约工作流] 错误: {errors}")
    return {}


def route_after_validate(state: FulfillmentState) -> str:
    if state.get("errors"):
        return "error"
    return "proxy_order"


def route_after_proxy(state: FulfillmentState) -> str:
    result = state.get("proxy_order_result", {})
    if result.get("status") == "ordered":
        return "logistics"
    return "error"


def build_fulfillment_workflow():
    graph = StateGraph(FulfillmentState)

    graph.add_node("validate", validate_order_node)
    graph.add_node("proxy_order", proxy_order_node)
    graph.add_node("logistics", get_logistics_node)
    graph.add_node("notify", notify_buyer_node)
    graph.add_node("error", handle_error_node)

    graph.set_entry_point("validate")

    graph.add_conditional_edges("validate", route_after_validate,
                                {"proxy_order": "proxy_order", "error": "error"})
    graph.add_conditional_edges("proxy_order", route_after_proxy,
                                {"logistics": "logistics", "error": "error"})
    graph.add_edge("logistics", "notify")
    graph.add_edge("notify", END)
    graph.add_edge("error", END)

    return graph.compile()


fulfillment_workflow = build_fulfillment_workflow()
