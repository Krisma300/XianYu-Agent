"""定时任务调度器封装"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger


class TaskScheduler:
    """任务调度器"""

    def __init__(self):
        self._scheduler = AsyncIOScheduler()

    def add_interval_job(
        self,
        func,
        seconds: int = 0,
        minutes: int = 0,
        hours: int = 0,
        job_id: str = "",
        **kwargs,
    ):
        """添加间隔任务"""
        self._scheduler.add_job(
            func,
            IntervalTrigger(seconds=seconds, minutes=minutes, hours=hours),
            id=job_id or func.__name__,
            replace_existing=True,
            **kwargs,
        )
        logger.info(f"间隔任务已添加: {job_id} | 间隔: {hours}h{minutes}m{seconds}s")

    def add_cron_job(self, func, job_id: str = "", **cron_kwargs):
        """添加定时任务"""
        self._scheduler.add_job(
            func,
            CronTrigger(**cron_kwargs),
            id=job_id or func.__name__,
            replace_existing=True,
        )
        logger.info(f"定时任务已添加: {job_id} | cron: {cron_kwargs}")

    def start(self):
        self._scheduler.start()

    def shutdown(self):
        self._scheduler.shutdown(wait=False)
