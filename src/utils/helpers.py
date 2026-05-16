"""通用工具函数"""

import asyncio
import random
import uuid
from datetime import datetime
from typing import Any


def generate_id() -> str:
    """生成唯一ID"""
    return uuid.uuid4().hex[:16]


def now_utc() -> datetime:
    """获取当前UTC时间"""
    return datetime.utcnow()


def random_delay(min_sec: float = 2.0, max_sec: float = 8.0) -> float:
    """生成随机延迟时间"""
    return random.uniform(min_sec, max_sec)


async def async_sleep_random(min_sec: float = 2.0, max_sec: float = 8.0):
    """随机延迟等待"""
    await asyncio.sleep(random_delay(min_sec, max_sec))


def calculate_profit(sell_price: float, cost: float, shipping_fee: float = 0,
                     platform_fee: float = 0, packaging_cost: float = 0) -> dict:
    """计算单笔利润"""
    net_profit = sell_price - cost - shipping_fee - platform_fee - packaging_cost
    margin = (net_profit / sell_price * 100) if sell_price > 0 else 0
    return {
        "sell_price": round(sell_price, 2),
        "cost": round(cost, 2),
        "shipping_fee": round(shipping_fee, 2),
        "platform_fee": round(platform_fee, 2),
        "packaging_cost": round(packaging_cost, 2),
        "net_profit": round(net_profit, 2),
        "margin_pct": round(margin, 2),
    }


def truncate_text(text: str, max_len: int = 100) -> str:
    """截断文本"""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def safe_json_loads(data: str, default: Any = None) -> Any:
    """安全的JSON解析"""
    import json
    try:
        return json.loads(data)
    except (json.JSONDecodeError, TypeError):
        return default
