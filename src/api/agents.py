"""Agent 状态与控制 API"""

from fastapi import APIRouter
from src.agents.content_agent import ContentAgent
from src.services.content_svc import generate_xianyu_content
from pydantic import BaseModel

router = APIRouter(prefix="/agents", tags=["Agent控制"])


class ContentGenRequest(BaseModel):
    title: str
    source_price: float
    selling_price: float = 0
    description: str = ""
    source_type: str = "pdd"
    category: str = ""


@router.post("/content/generate", summary="AI生成闲鱼商品内容")
async def generate_content(req: ContentGenRequest):
    """AI生成闲鱼商品内容"""
    product_info = {
        "title": req.title,
        "source_price": req.source_price,
        "selling_price": req.selling_price or req.source_price * 1.3,
        "description": req.description,
        "source_type": req.source_type,
        "category": req.category,
    }

    result = await generate_xianyu_content(product_info)
    return result


@router.get("/status", summary="获取所有Agent状态")
async def agent_status():
    """获取所有 Agent 状态"""
    return {
        "agents": [
            {"name": "SourcingAgent", "status": "ready"},
            {"name": "ContentAgent", "status": "ready"},
            {"name": "PublishingAgent", "status": "ready"},
            {"name": "CustomerAgent", "status": "ready"},
            {"name": "FulfillmentAgent", "status": "ready"},
            {"name": "FinanceAgent", "status": "ready"},
            {"name": "ImageAgent", "status": "ready"},
        ]
    }
