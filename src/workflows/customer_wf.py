"""客服工作流 - LangGraph StateGraph（增强版）

新增集成：
- 人工介入暂停机制（AutoReplyPauseManager）
- 会话级处理锁
- 议价轮次控制
"""

from langgraph.graph import StateGraph, END

from src.workflows.state import CustomerState
from src.agents.customer_agent import CustomerAgent
from src.services.pause_manager import get_pause_manager
from loguru import logger

customer_agent = CustomerAgent()
pause_manager = get_pause_manager()


async def check_pause_node(state: CustomerState) -> dict:
    """节点：检查会话是否处于暂停状态"""
    session_id = state.get("session_id", "")
    if await pause_manager.is_paused(session_id):
        await pause_manager.record_message_during_pause(session_id)
        logger.info(f"[客服工作流] 会话 {session_id} 处于暂停中，跳过处理")
        return {"reply_content": "", "should_escalate": False, "deal_detected": False,
                "_paused": True}
    return {"_paused": False}


async def analyze_message_node(state: CustomerState) -> dict:
    """节点：统一分析消息 + 生成回复（单次LLM调用）"""
    logger.info(f"[客服工作流] 分析消息: session={state.get('session_id')}")
    result = await customer_agent.run(state)
    return result


async def send_reply_node(state: CustomerState) -> dict:
    """节点：发送回复"""
    reply = state.get("reply_content", "")
    logger.info(f"[客服工作流] 发送回复: {reply[:50]}...")
    return {}


async def escalate_node(state: CustomerState) -> dict:
    """节点：转人工 + 暂停会话"""
    session_id = state.get("session_id", "")
    logger.warning(f"[客服工作流] 转人工: session={session_id}")

    # 转人工时自动暂停 AI 回复
    await pause_manager.pause(session_id, reason="escalated")
    return {"should_escalate": True}


async def trigger_deal_node(state: CustomerState) -> dict:
    """节点：触发成交流程"""
    session_id = state.get("session_id", "")
    logger.info(f"[客服工作流] 检测到成交信号: session={session_id}")
    return {"deal_detected": True}


def route_after_check(state: CustomerState) -> str:
    """路由：暂停检查后"""
    if state.get("_paused"):
        return "end"
    return "analyze"


def route_decision(state: CustomerState) -> str:
    """路由决策"""
    if state.get("should_escalate"):
        return "escalate"
    if state.get("deal_detected"):
        return "deal"
    return "reply"


def build_customer_workflow():
    """构建客服工作流"""
    graph = StateGraph(CustomerState)

    graph.add_node("check_pause", check_pause_node)
    graph.add_node("analyze", analyze_message_node)
    graph.add_node("reply", send_reply_node)
    graph.add_node("escalate", escalate_node)
    graph.add_node("deal", trigger_deal_node)

    graph.set_entry_point("check_pause")

    graph.add_conditional_edges(
        "check_pause",
        route_after_check,
        {"analyze": "analyze", "end": END},
    )

    graph.add_conditional_edges(
        "analyze",
        route_decision,
        {"reply": "reply", "escalate": "escalate", "deal": "deal"},
    )

    graph.add_edge("reply", END)
    graph.add_edge("escalate", END)
    graph.add_edge("deal", END)

    return graph.compile()


customer_workflow = build_customer_workflow()
