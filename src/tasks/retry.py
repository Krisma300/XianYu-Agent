"""重试策略封装"""

import asyncio
import random
from typing import Callable, TypeVar, Any
from functools import wraps

from loguru import logger

T = TypeVar("T")


def retry_async(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exponential: bool = True,
    exceptions: tuple = (Exception,),
):
    """异步重试装饰器

    Args:
        max_retries: 最大重试次数
        base_delay: 基础延迟（秒）
        max_delay: 最大延迟（秒）
        exponential: 是否指数退避
        exceptions: 需要重试的异常类型
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        if exponential:
                            delay = min(base_delay * (2 ** attempt) + random.uniform(0, 1), max_delay)
                        else:
                            delay = base_delay + random.uniform(0, 1)
                        logger.warning(
                            f"{func.__name__} 尝试 {attempt + 1}/{max_retries + 1} 失败: {e}. "
                            f"等待 {delay:.1f}s 后重试..."
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"{func.__name__} 重试 {max_retries} 次后仍然失败: {e}")

            raise last_exception

        return wrapper
    return decorator
