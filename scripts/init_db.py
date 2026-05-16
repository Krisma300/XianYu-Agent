"""数据库初始化脚本

运行: python scripts/init_db.py
"""

import asyncio
import sys
from pathlib import Path

# 将项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.engine import init_db, close_db
from src.utils.logger import setup_logger
from loguru import logger


async def main():
    setup_logger()
    logger.info("初始化数据库...")

    # 确保 data 目录存在
    data_dir = Path(__file__).parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "images").mkdir(exist_ok=True)
    (data_dir / "cookies").mkdir(exist_ok=True)
    (data_dir / "exports").mkdir(exist_ok=True)
    (data_dir / "logs").mkdir(exist_ok=True)

    # 导入模型以注册到 Base.metadata
    from src.database.models import Config  # noqa: F401
    from src.database.engine import engine, Base
    from src.utils.helpers import generate_id

    # 创建所有表
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("数据库表创建完成 ✓")

    # 插入默认配置
    from src.database.engine import async_session_factory

    async with async_session_factory() as session:
        # 检查是否已有配置（防止重复插入）
        from sqlalchemy import select
        result = await session.execute(select(Config).limit(1))
        if result.scalar_one_or_none() is None:
            defaults = [
                Config(id=generate_id(), scope="global", key="daily_publish_limit", value="20", value_type="int"),
                Config(id=generate_id(), scope="global", key="min_profit_margin", value="15", value_type="float"),
                Config(id=generate_id(), scope="global", key="auto_reply_enabled", value="true", value_type="bool"),
                Config(id=generate_id(), scope="global", key="notify_on_new_order", value="true", value_type="bool"),
            ]
            for cfg in defaults:
                session.add(cfg)
            await session.commit()
            logger.info("默认配置已写入 ✓")
        else:
            logger.info("默认配置已存在，跳过 ✓")

    logger.info("数据库初始化完成")

    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
