"""pytest 公共 fixtures

提供模拟数据库会话、Redis、时间控制等共享测试资源。
"""

import asyncio
import time
import types
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database.engine import Base


# ============================================================
# 事件循环
# ============================================================
@pytest.fixture(scope="session")
def event_loop():
    """共享事件循环，避免每个测试重复创建"""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ============================================================
# 内存 SQLite 数据库
# ============================================================
@pytest_asyncio.fixture
async def db_engine():
    """创建内存 SQLite 异步引擎（每个测试独立）"""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncSession:
    """提供独立的异步数据库会话（自动回滚）"""
    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()


# ============================================================
# Mock 外部依赖
# ============================================================
@pytest.fixture
def mock_redis():
    """模拟 Redis 客户端"""
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    redis.exists = AsyncMock(return_value=False)
    redis.expire = AsyncMock(return_value=True)
    redis.hget = AsyncMock(return_value=None)
    redis.hset = AsyncMock(return_value=True)
    redis.hgetall = AsyncMock(return_value={})
    return redis


@pytest.fixture
def mock_browser_service():
    """模拟浏览器服务"""
    svc = AsyncMock()
    ctx = AsyncMock()
    page = AsyncMock()
    ctx.new_page = AsyncMock(return_value=page)
    ctx.__aenter__ = AsyncMock(return_value=ctx)
    ctx.__aexit__ = AsyncMock(return_value=False)
    svc.get_context = MagicMock(return_value=ctx)
    return svc


@pytest.fixture
def mock_session_factory():
    """模拟 SQLAlchemy async_session_factory"""
    session = AsyncMock(spec=AsyncSession)
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.execute = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()

    factory = MagicMock()
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    factory.return_value = ctx
    return factory, session


# ============================================================
# 时间控制
# ============================================================
@pytest.fixture
def frozen_time(monkeypatch):
    """冻结 time.time() 返回值"""
    _state = types.SimpleNamespace(now=time.time())

    def fake_time():
        return _state.now

    def advance(seconds: float):
        _state.now += seconds

    monkeypatch.setattr("time.time", fake_time)
    _state.advance = advance
    return _state


@pytest.fixture
def fixed_now():
    """返回固定的 datetime"""
    return datetime(2026, 5, 16, 12, 0, 0)
