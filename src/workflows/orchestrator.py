"""顶层工作流编排器

协调所有子工作流的调度和触发
参考 n8n 的节点触发 + Flowise 的链式编排模式
"""

import asyncio
import uuid
from typing import Optional, Callable
from datetime import datetime

from loguru import logger
from src.database.engine import async_session_factory
from src.database.models import Task, XianyuProduct, Order, Account
from sqlalchemy import select, update


class WorkflowOrchestrator:
    """工作流编排器

    职责：
    - 管理工作流注册和调度
    - 事件触发工作流
    - 任务状态跟踪
    """

    def __init__(self):
        self._workflows: dict[str, Callable] = {}
        self._event_handlers: dict[str, list[Callable]] = {}

    def register_workflow(self, name: str, workflow_fn: Callable):
        """注册工作流"""
        self._workflows[name] = workflow_fn
        logger.info(f"工作流已注册: {name}")

    def on_event(self, event_name: str, handler: Callable):
        """注册事件处理器"""
        if event_name not in self._event_handlers:
            self._event_handlers[event_name] = []
        self._event_handlers[event_name].append(handler)

    async def emit_event(self, event_name: str, data: dict):
        """触发事件"""
        handlers = self._event_handlers.get(event_name, [])
        for handler in handlers:
            try:
                await handler(data)
            except Exception as e:
                logger.error(f"事件处理器异常 {event_name}: {e}")

    async def run_workflow(self, name: str, initial_state: dict) -> dict:
        """执行工作流"""
        if name not in self._workflows:
            raise ValueError(f"未注册的工作流: {name}")

        logger.info(f"执行工作流: {name}")

        # 创建任务记录
        task_id = uuid.uuid4().hex[:16]
        await self._create_task(task_id, name, initial_state)

        try:
            workflow = self._workflows[name]
            result = await workflow.ainvoke(initial_state)

            await self._update_task(task_id, "success", result)
            logger.info(f"工作流完成: {name}")
            return result

        except Exception as e:
            await self._update_task(task_id, "failed", error=str(e))
            logger.error(f"工作流失败: {name} | {e}")
            raise

    async def _create_task(self, task_id: str, workflow_name: str, input_data: dict):
        """创建任务记录"""
        try:
            async with async_session_factory() as session:
                task = Task(
                    id=task_id,
                    task_type=workflow_name.split("_")[0] if "_" in workflow_name else workflow_name,
                    workflow_name=workflow_name,
                    status="running",
                    input_data=input_data,
                    started_at=datetime.utcnow(),
                )
                session.add(task)
                await session.commit()
        except Exception as e:
            logger.warning(f"创建任务记录失败: {e}")

    async def _update_task(self, task_id: str, status: str, output: dict = None, error: str = ""):
        """更新任务记录"""
        try:
            async with async_session_factory() as session:
                await session.execute(
                    update(Task)
                    .where(Task.id == task_id)
                    .values(
                        status=status,
                        output_data=output,
                        error_detail=error,
                        finished_at=datetime.utcnow(),
                        progress=100 if status == "success" else 0,
                    )
                )
                await session.commit()
        except Exception as e:
            logger.warning(f"更新任务记录失败: {e}")


# 全局编排器实例
_orchestrator: Optional[WorkflowOrchestrator] = None


def get_orchestrator() -> WorkflowOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = WorkflowOrchestrator()
    return _orchestrator
