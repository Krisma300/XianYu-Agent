"""商品 API 路由"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional

from src.database.engine import get_db
from src.database.models import Product, XianyuProduct
from src.utils.helpers import generate_id

router = APIRouter(prefix="/products", tags=["商品管理"])


class ProductCreate(BaseModel):
    source_type: str
    source_url: Optional[str] = None
    title: str
    source_price: float
    description: Optional[str] = None
    category: Optional[str] = None
    source_images: Optional[list[str]] = None
    specs: Optional[dict] = None


class ProductResponse(BaseModel):
    id: str
    source_type: str
    title: str
    source_price: float
    ai_score: Optional[float]
    status: str
    created_at: str


@router.get("", response_model=list[dict], summary="获取商品列表")
async def list_products(
    status: str = "",
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """获取商品列表"""
    query = select(Product).where(Product.is_deleted == False)  # noqa: E712
    if status:
        query = query.where(Product.status == status)
    query = query.order_by(Product.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    products = result.scalars().all()

    return [
        {
            "id": p.id,
            "source_type": p.source_type,
            "title": p.title,
            "source_price": p.source_price,
            "ai_score": p.ai_score,
            "status": p.status,
            "category": p.category,
            "created_at": str(p.created_at),
        }
        for p in products
    ]


@router.post("", response_model=dict, summary="创建商品")
async def create_product(data: ProductCreate, db: AsyncSession = Depends(get_db)):
    """手动创建商品"""
    product = Product(
        id=generate_id(),
        source_type=data.source_type,
        source_url=data.source_url,
        title=data.title,
        source_price=data.source_price,
        description=data.description,
        category=data.category,
        source_images=data.source_images,
        specs=data.specs,
        status="sourced",
    )
    db.add(product)
    await db.commit()

    return {"id": product.id, "message": "商品创建成功"}


@router.get("/{product_id}", summary="获取商品详情")
async def get_product(product_id: str, db: AsyncSession = Depends(get_db)):
    """获取商品详情"""
    result = await db.execute(
        select(Product).where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")

    return {
        "id": product.id,
        "source_type": product.source_type,
        "source_url": product.source_url,
        "title": product.title,
        "description": product.description,
        "source_price": product.source_price,
        "category": product.category,
        "ai_score": product.ai_score,
        "ai_analysis": product.ai_analysis,
        "specs": product.specs,
        "source_images": product.source_images,
        "status": product.status,
        "created_at": str(product.created_at),
    }


@router.delete("/{product_id}", summary="删除商品")
async def delete_product(product_id: str, db: AsyncSession = Depends(get_db)):
    """软删除商品"""
    from sqlalchemy import update
    await db.execute(
        update(Product)
        .where(Product.id == product_id)
        .values(is_deleted=True)
    )
    await db.commit()
    return {"message": "已删除"}
