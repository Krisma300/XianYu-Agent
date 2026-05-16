"""任务调度 API 路由"""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel
from typing import Optional

from src.workflows.orchestrator import get_orchestrator
from src.utils.helpers import generate_id
from loguru import logger

router = APIRouter(prefix="/tasks", tags=["任务调度"])


class SourcingRequest(BaseModel):
    keywords: list[str]
    platform: str = "pdd"
    account_id: Optional[str] = None


class PublishRequest(BaseModel):
    product_id: str
    account_id: str
    selling_price: Optional[float] = None


@router.post("/sourcing", summary="触发采集任务")
async def trigger_sourcing(req: SourcingRequest, bg: BackgroundTasks):
    """触发采集任务"""
    orchestrator = get_orchestrator()

    initial_state = {
        "keywords": req.keywords,
        "platform": req.platform,
        "raw_products": [],
        "scored_products": [],
        "saved_product_ids": [],
        "errors": [],
        "messages": [],
    }

    # 后台执行
    bg.add_task(orchestrator.run_workflow, "sourcing", initial_state)

    return {"message": "采集任务已提交", "task_type": "sourcing"}


@router.post("/publish", summary="触发发布任务")
async def trigger_publish(req: PublishRequest, bg: BackgroundTasks):
    """触发发布任务"""
    from src.database.engine import async_session_factory
    from src.database.models import Product
    from sqlalchemy import select

    # 获取商品信息
    async with async_session_factory() as session:
        result = await session.execute(
            select(Product).where(Product.id == req.product_id)
        )
        product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")

    initial_state = {
        "product_id": req.product_id,
        "account_id": req.account_id,
        "source_product": {
            "title": product.title,
            "description": product.description,
            "source_price": product.source_price,
            "selling_price": req.selling_price or product.source_price * 1.3,
            "source_type": product.source_type,
            "category": product.category,
            "specs": product.specs,
        },
        "generated_content": None,
        "processed_images": product.source_images or [],
        "publish_result": None,
        "retry_count": 0,
        "max_retries": 3,
        "errors": [],
        "messages": [],
    }

    orchestrator = get_orchestrator()
    bg.add_task(orchestrator.run_workflow, "publishing", initial_state)

    return {"message": "发布任务已提交", "product_id": req.product_id}


@router.get("/status/{task_id}", summary="查询任务状态")
async def get_task_status(task_id: str):
    """查询任务状态"""
    from src.database.engine import async_session_factory
    from src.database.models import Task
    from sqlalchemy import select

    async with async_session_factory() as session:
        result = await session.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    return {
        "id": task.id,
        "task_type": task.task_type,
        "workflow_name": task.workflow_name,
        "status": task.status,
        "progress": task.progress,
        "error_detail": task.error_detail,
        "started_at": str(task.started_at) if task.started_at else None,
        "finished_at": str(task.finished_at) if task.finished_at else None,
    }
