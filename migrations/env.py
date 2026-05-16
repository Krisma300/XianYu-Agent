"""Alembic 迁移环境配置

支持 async engine，从 src.database.models 导入 metadata
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from config.settings import get_settings
from src.database.models import Base

# Alembic Config 对象
config = context.config

# 注入日志配置
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 从 settings 获取数据库 URL，覆盖 alembic.ini 中的占位符
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

# 目标 metadata（所有 ORM 模型）
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """离线模式：生成 SQL 脚本，不连接数据库"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """在线模式：实际连接数据库执行迁移"""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """异步在线模式：创建 async engine 执行迁移"""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """在线模式入口：运行异步迁移"""
    asyncio.run(run_async_migrations())


# 根据模式选择迁移方式
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
