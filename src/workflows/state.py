"""LangGraph 共享 State 定义

所有工作流的输入/输出状态类型
"""

from typing import TypedDict, Annotated, Literal, Optional
from langgraph.graph.message import add_messages


class SourcingState(TypedDict):
    """采集工作流状态"""
    keywords: list[str]
    platform: Literal["pdd", "1688", "both"]
    raw_products: list[dict]
    scored_products: list[dict]
    saved_product_ids: list[str]
    errors: list[str]
    messages: Annotated[list, add_messages]


class PublishingState(TypedDict):
    """发布工作流状态"""
    product_id: str
    account_id: str
    source_product: Optional[dict]
    generated_content: Optional[dict]  # {title, description, tags}
    processed_images: list[str]
    publish_result: Optional[dict]
    retry_count: int
    max_retries: int
    errors: list[str]
    messages: Annotated[list, add_messages]


class CustomerState(TypedDict):
    """客服工作流状态"""
    account_id: str
    session_id: str
    buyer_id: str
    incoming_messages: list[dict]
    conversation_history: list[dict]
    buyer_profile: Optional[dict]  # mem0检索的买家画像
    intent: str  # inquiry/bargain/aftersale/deal/chat
    sentiment: str  # positive/neutral/negative
    reply_content: str
    should_escalate: bool
    deal_detected: bool
    _paused: bool
    messages: Annotated[list, add_messages]


class FulfillmentState(TypedDict):
    """履约工作流状态"""
    order_id: str
    account_id: str
    order_info: Optional[dict]
    proxy_order_result: Optional[dict]
    logistics_info: Optional[dict]
    buyer_notified: bool
    errors: list[str]
    messages: Annotated[list, add_messages]


class FinanceState(TypedDict):
    """财务工作流状态"""
    account_id: str
    date_range: tuple[str, str]
    orders: list[dict]
    profit_records: list[dict]
    summary: Optional[dict]
    errors: list[str]
