"""数据校验工具"""

import re
from typing import Optional


def validate_phone(phone: str) -> bool:
    """校验中国手机号"""
    pattern = r"^1[3-9]\d{9}$"
    return bool(re.match(pattern, phone))


def validate_price(price: float) -> bool:
    """校验价格合理性"""
    return 0 < price < 100000


def validate_tracking_no(tracking_no: str) -> bool:
    """校验快递单号格式"""
    return len(tracking_no) >= 8 and tracking_no.isalnum()


def sanitize_html(text: str) -> str:
    """清理HTML标签"""
    clean = re.sub(r"<[^>]+>", "", text)
    return clean.strip()


def validate_xianyu_title(title: str) -> tuple[bool, str]:
    """校验闲鱼标题"""
    if not title:
        return False, "标题不能为空"
    if len(title) > 30:
        return False, f"标题过长({len(title)}/30字)"
    if len(title) < 5:
        return False, f"标题过短({len(title)}/5字)"
    forbidden = ["微信", "VX", "wx", "QQ", "转账", "线下"]
    for word in forbidden:
        if word in title:
            return False, f"标题包含违禁词: {word}"
    return True, ""
