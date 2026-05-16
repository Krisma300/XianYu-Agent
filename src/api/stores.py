"""账号/店铺管理 API"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from pydantic import BaseModel
from typing import Optional

from src.database.engine import get_db, async_session_factory
from src.database.models import Account
from src.utils.helpers import generate_id

router = APIRouter(prefix="/accounts", tags=["账号管理"])


class AccountCreate(BaseModel):
    name: str
    platform: str = "xianyu"
    phone: Optional[str] = None
    proxy_config: Optional[dict] = None


@router.get("", summary="获取账号列表")
async def list_accounts(db: AsyncSession = Depends(get_db)):
    """获取账号列表"""
    result = await db.execute(
        select(Account)
        .where(Account.is_deleted == False)  # noqa: E712
        .order_by(Account.created_at.desc())
    )
    accounts = result.scalars().all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "platform": a.platform,
            "phone": a.phone,
            "status": a.status,
            "last_login_at": str(a.last_login_at) if a.last_login_at else None,
            "daily_publish_count": a.daily_publish_count,
            "created_at": str(a.created_at),
        }
        for a in accounts
    ]


@router.post("", summary="创建账号")
async def create_account(data: AccountCreate, db: AsyncSession = Depends(get_db)):
    """创建账号"""
    account = Account(
        id=generate_id(),
        name=data.name,
        platform=data.platform,
        phone=data.phone,
        proxy_config=data.proxy_config,
        status="active",
    )
    db.add(account)
    await db.commit()
    return {"id": account.id, "message": "账号创建成功"}


@router.post("/{account_id}/login", summary="触发扫码登录")
async def trigger_login(account_id: str):
    """触发扫码登录"""
    from src.services.session_manager import get_session_manager
    sm = get_session_manager()

    # 异步触发登录
    import asyncio
    asyncio.create_task(sm.ensure_login(account_id, force_interactive=True))

    return {"message": "登录流程已触发，请查看浏览器窗口扫码"}


@router.get("/{account_id}/status", summary="获取账号登录状态")
async def get_account_status(account_id: str):
    """获取账号登录状态"""
    from src.services.session_manager import get_session_manager
    sm = get_session_manager()
    status = sm.get_status(account_id)
    return {"account_id": account_id, **status}
