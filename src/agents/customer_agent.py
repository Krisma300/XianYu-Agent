"""客服Agent（优化版）

参考 xianyu-auto-reply-fix 的优化：
1. 合并意图识别+回复生成 → 单次 LLM 调用（节省 50% API 成本和延迟）
2. 会话级处理锁（防止同一买家消息并发处理）
3. 议价轮次控制（分轮递减折扣，有最大轮次和折扣上限）
4. 人工介入暂停检测
"""

import asyncio
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from src.agents.base import BaseAgent
from loguru import logger

# ============================================================
# 统一意图+回复 Prompt（一次调用完成两个任务）
# 参考 xianyu-auto-reply-fix 的 _build_unified_system_prompt
# ============================================================
UNIFIED_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是闲鱼卖家AI客服。同时完成意图识别和回复生成。

步骤：
1. 先判断买家意图
2. 根据意图生成合适回复
3. 返回结构化结果

意图类别：
- inquiry: 商品咨询（价格、规格、成色等）
- bargain: 议价砍价
- address: 确认收货地址/修改地址
- aftersale: 售后问题（退货、退款、质量问题）
- deal: 成交信号（"我要了"、"拍了"、"已付款"）
- chat: 闲聊/无明确意图
- complaint: 投诉/不满

回复规则：
- 口语化，像真实个人卖家
- 简短直接（1-3句话）
- 不提及具体进货渠道
- 禁止违禁词：微信、VX、转账、线下
- 议价时：坚守价格底线，已让步{bargain_round}次，最多{max_bargain_rounds}次
- 当前让步幅度：{current_discount}（每轮递增，不超过{max_discount}%）
- 售后时：礼貌处理，复杂问题转人工
- 成交时：确认订单，感谢买家

你的身份：
- 店铺名：{store_name}
- 商品：{product_title}
- 售价：{price}元
- 最低价：{min_price}元（成本+最低利润，绝不能低于此价）

输出JSON格式：
{{"intent": "意图类别", "confidence": 0.95, "sentiment": "positive/neutral/negative", "reply": "回复内容", "action": "send|escalate|confirm_deal"}}"""),
    ("human", """买家消息：{message}
对话历史（最近3条）：{history}
买家画像：{buyer_history}

请分析并回复："""),
])

# 会话级锁（参考 xianyu-auto-reply-fix 的 _chat_locks）
_session_locks: dict[str, asyncio.Lock] = {}


def _get_session_lock(session_id: str) -> asyncio.Lock:
    """获取会话级锁"""
    if session_id not in _session_locks:
        _session_locks[session_id] = asyncio.Lock()
    return _session_locks[session_id]


# 议价轮次跟踪
_bargain_state: dict[str, dict] = {}  # session_id -> {round, max_rounds, max_discount}


def _get_bargain_state(session_id: str) -> dict:
    """获取议价状态"""
    if session_id not in _bargain_state:
        _bargain_state[session_id] = {
            "round": 0,
            "max_rounds": 3,
            "max_discount": 15,  # 最多让利 15%
        }
    return _bargain_state[session_id]


class CustomerAgent(BaseAgent):
    """客服Agent（优化版）

    核心改进：
    - 单次 LLM 调用完成意图识别 + 回复生成
    - 会话级锁防止并发
    - 议价轮次自动控制
    """

    def __init__(self, **kwargs):
        super().__init__(name="CustomerAgent", temperature=0.4, **kwargs)

    async def analyze_and_reply(self, state: dict) -> dict:
        """统一分析+回复（单次 LLM 调用）"""
        incoming = state.get("incoming_messages", [])
        if not incoming:
            return {"reply_content": "", "should_escalate": False, "deal_detected": False}

        last_msg = incoming[-1]
        message_text = last_msg.get("content", "")
        product_info = state.get("source_product", {})
        session_id = state.get("session_id", "")

        # 获取议价状态
        bargain = _get_bargain_state(session_id)

        chain = UNIFIED_PROMPT | self.llm | JsonOutputParser()
        try:
            result = await chain.ainvoke({
                "message": message_text,
                "history": str(state.get("conversation_history", [])[-3:])[:300],
                "buyer_history": str(state.get("buyer_profile", {}))[:200],
                "product_title": product_info.get("title", ""),
                "price": product_info.get("selling_price", 0),
                "min_price": product_info.get("source_price", 0) * 1.1,
                "store_name": product_info.get("store_name", "好物小店"),
                "bargain_round": bargain["round"],
                "max_bargain_rounds": bargain["max_rounds"],
                "current_discount": f"{bargain['round'] * 3}%",
                "max_discount": f"{bargain['max_discount']}%",
            })

            intent = result.get("intent", "chat")
            action = result.get("action", "send")
            confidence = result.get("confidence", 0.5)

            # 更新议价轮次
            if intent == "bargain" and action == "send":
                bargain["round"] += 1

            # 判断转人工
            should_escalate = (
                intent in ("aftersale", "complaint")
                or action == "escalate"
                or confidence < 0.5
                or (intent == "bargain" and bargain["round"] > bargain["max_rounds"])
            )

            # 判断成交
            deal_detected = intent == "deal" or action == "confirm_deal"

            return {
                "intent": intent,
                "sentiment": result.get("sentiment", "neutral"),
                "reply_content": result.get("reply", ""),
                "should_escalate": should_escalate,
                "deal_detected": deal_detected,
            }

        except Exception as e:
            logger.error(f"统一分析回复失败: {e}")
            return {
                "intent": "chat",
                "sentiment": "neutral",
                "reply_content": "好的，稍等一下哦~",
                "should_escalate": False,
                "deal_detected": False,
            }

    async def run(self, state: dict) -> dict:
        """工作流节点入口（带会话锁）"""
        session_id = state.get("session_id", "")

        # 会话级锁：防止同一买家消息被并发处理
        lock = _get_session_lock(session_id)
        async with lock:
            return await self.analyze_and_reply(state)

    # ---- 兼容旧接口（逐步废弃） ----

    async def classify_intent(self, message: str, **kwargs) -> dict:
        """向后兼容：意图识别（已合并到 analyze_and_reply）"""
        logger.warning("classify_intent 已废弃，请使用 analyze_and_reply")
        return {"intent": "chat", "confidence": 0.5, "key_info": ""}

    async def generate_reply(self, message: str, **kwargs) -> dict:
        """向后兼容：回复生成（已合并到 analyze_and_reply）"""
        logger.warning("generate_reply 已废弃，请使用 analyze_and_reply")
        return {"reply": "好的，稍等一下哦~", "action": "send", "confidence": 0.3}
