"""闲鱼AI自动运营系统 - 主入口

FastAPI 应用 + APScheduler 定时任务 + 生命周期管理
"""

import asyncio
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

from config.settings import get_settings
from src.utils.logger import setup_logger
from src.database.engine import init_db, close_db
from src.database.redis_client import close_redis

settings = get_settings()


# ============================================================
# 定时任务定义
# ============================================================
async def scheduled_check_messages():
    """定时检查所有账号的新消息"""
    from src.database.engine import async_session_factory
    from src.database.models import Account
    from sqlalchemy import select

    logger.info("[定时任务] 检查新消息...")
    # TODO: 遍历所有活跃账号，检查新消息
    # async with async_session_factory() as session:
    #     result = await session.execute(
    #         select(Account).where(Account.status == "active", Account.is_deleted == False)
    #     )
    #     for account in result.scalars():
    #         await check_messages_workflow(account.id)


async def scheduled_sync_logistics():
    """定时同步物流信息"""
    logger.info("[定时任务] 同步物流...")


async def scheduled_check_sessions():
    """定时检查账号登录状态"""
    from src.services.session_manager import get_session_manager
    logger.info("[定时任务] 检查登录状态...")
    sm = get_session_manager()
    await sm.check_all_sessions()


# ============================================================
# 应用生命周期
# ============================================================
scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    setup_logger()
    logger.info("=" * 60)
    logger.info("闲鱼AI自动运营系统 启动中...")
    logger.info("=" * 60)

    # 初始化数据库
    await init_db()
    logger.info("数据库已初始化")

    # 注册定时任务
    scheduler.add_job(
        scheduled_check_messages,
        "interval",
        seconds=settings.xianyu_message_poll_interval,
        id="check_messages",
        name="检查新消息",
    )
    scheduler.add_job(
        scheduled_sync_logistics,
        "interval",
        minutes=10,
        id="sync_logistics",
        name="同步物流",
    )
    scheduler.add_job(
        scheduled_check_sessions,
        "interval",
        minutes=30,
        id="check_sessions",
        name="检查登录状态",
    )
    scheduler.start()
    logger.info("定时任务调度器已启动")

    # 注册工作流
    from src.workflows.orchestrator import get_orchestrator
    from src.workflows.publishing_wf import publishing_workflow
    from src.workflows.customer_wf import customer_workflow
    from src.workflows.fulfillment_wf import fulfillment_workflow

    orchestrator = get_orchestrator()
    orchestrator.register_workflow("publishing", publishing_workflow)
    orchestrator.register_workflow("customer", customer_workflow)
    orchestrator.register_workflow("fulfillment", fulfillment_workflow)
    logger.info("工作流已注册")

    logger.info("系统启动完成 ✓")

    yield

    # 关闭时
    scheduler.shutdown(wait=False)
    logger.info("定时任务已停止")

    from src.services.browser_svc import shutdown_browser_service
    await shutdown_browser_service()
    logger.info("浏览器已关闭")

    await close_db()
    await close_redis()
    logger.info("系统已关闭")


# ============================================================
# FastAPI 应用
# ============================================================
app = FastAPI(
    title="闲鱼AI自动运营系统",
    description="全链路自动化运营：采集→AI分析→文案生成→自动发布→智能客服→自动履约→利润统计",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
from src.api import products, tasks, stores, orders, agents, ws

app.include_router(products.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(stores.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(agents.router, prefix="/api")
app.include_router(ws.router)

# 静态文件
app.mount("/dashboard", StaticFiles(directory="ui/dashboard", html=True), name="dashboard")


@app.get("/")
async def root():
    return {
        "name": "闲鱼AI自动运营系统",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    """健康检查"""
    from src.services.browser_svc import _browser_service
    browser_running = _browser_service is not None and _browser_service.is_running

    return {
        "status": "healthy",
        "database": "connected",
        "browser": "running" if browser_running else "stopped",
        "scheduler": "running" if scheduler.running else "stopped",
    }


# ============================================================
# 启动入口
# ============================================================
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_debug,
        log_level="debug" if settings.app_debug else "info",
    )
