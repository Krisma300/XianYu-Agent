"""订单管理 API"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.database.engine import get_db
from src.database.models import Order, Profit

router = APIRouter(prefix="/orders", tags=["订单管理"])


@router.get("", summary="获取订单列表")
async def list_orders(
    status: str = "",
    account_id: str = "",
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """获取订单列表"""
    query = select(Order).where(Order.is_deleted == False)  # noqa: E712
    if status:
        query = query.where(Order.status == status)
    if account_id:
        query = query.where(Order.account_id == account_id)
    query = query.order_by(Order.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    orders = result.scalars().all()

    return [
        {
            "id": o.id,
            "account_id": o.account_id,
            "buyer_name": o.buyer_name,
            "selling_price": o.selling_price,
            "status": o.status,
            "logistics_no": o.logistics_no,
            "created_at": str(o.created_at),
        }
        for o in orders
    ]


@router.get("/{order_id}", summary="获取订单详情")
async def get_order(order_id: str, db: AsyncSession = Depends(get_db)):
    """获取订单详情"""
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")

    return {
        "id": order.id,
        "account_id": order.account_id,
        "xianyu_product_id": order.xianyu_product_id,
        "buyer_name": order.buyer_name,
        "buyer_phone": order.buyer_phone,
        "buyer_address": order.buyer_address,
        "selling_price": order.selling_price,
        "shipping_fee": order.shipping_fee,
        "status": order.status,
        "logistics_company": order.logistics_company,
        "logistics_no": order.logistics_no,
        "created_at": str(order.created_at),
        "completed_at": str(order.completed_at) if order.completed_at else None,
    }


@router.get("/{order_id}/profit", summary="获取订单利润")
async def get_order_profit(order_id: str, db: AsyncSession = Depends(get_db)):
    """获取订单利润"""
    result = await db.execute(select(Profit).where(Profit.order_id == order_id))
    profit = result.scalar_one_or_none()

    if not profit:
        raise HTTPException(status_code=404, detail="利润记录不存在")

    return {
        "revenue": profit.revenue,
        "product_cost": profit.product_cost,
        "shipping_cost": profit.shipping_cost,
        "platform_fee": profit.platform_fee,
        "gross_profit": profit.gross_profit,
        "net_profit": profit.net_profit,
        "margin_pct": profit.margin_pct,
    }
