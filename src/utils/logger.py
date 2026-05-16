"""日志配置 - Loguru"""

import sys
from pathlib import Path
from loguru import logger

from config.settings import get_settings


def setup_logger():
    """初始化日志系统"""
    settings = get_settings()

    # 移除默认处理器
    logger.remove()

    # 控制台输出
    logger.add(
        sys.stderr,
        level="DEBUG" if settings.app_debug else "INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>",
        colorize=True,
    )

    # 文件输出 - 运行日志
    log_dir = settings.project_root / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_dir / "app_{time:YYYY-MM-DD}.log",
        level="INFO",
        rotation="00:00",  # 每日轮转
        retention="30 days",
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}",
    )

    # 文件输出 - 错误日志
    logger.add(
        log_dir / "error_{time:YYYY-MM-DD}.log",
        level="ERROR",
        rotation="00:00",
        retention="90 days",
        encoding="utf-8",
        backtrace=True,
        diagnose=True,
    )

    return logger


# 导出 logger 供全局使用
__all__ = ["logger", "setup_logger"]
