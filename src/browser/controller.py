"""浏览器操作控制器

参考 browser-use 的 @Controller.action 装饰器模式，但自研简化版：
- 预定义操作序列（脚本化执行，不依赖LLM决策每步操作）
- 自动重试 + 异常处理
- 操作间自动延迟（反检测）
- 操作日志记录

核心思想：确定性操作走脚本，异常分支才用LLM推理
"""

import asyncio
import time
import functools
from typing import Any, Callable, Optional
from dataclasses import dataclass, field

from loguru import logger
from playwright.async_api import Page, BrowserContext

from src.utils.exceptions import BrowserException, CaptchaDetected, LoginExpired


@dataclass
class ActionResult:
    """操作执行结果"""
    success: bool
    action_name: str
    data: Any = None
    error: Optional[str] = None
    duration_ms: float = 0
    screenshot_path: Optional[str] = None


@dataclass
class ActionConfig:
    """操作配置"""
    description: str = ""
    max_retries: int = 3
    retry_delay: float = 2.0
    timeout: float = 30.0
    need_login: bool = False
    pre_delay: tuple[float, float] = (1.0, 3.0)  # 执行前随机延迟范围
    post_delay: tuple[float, float] = (0.5, 2.0)  # 执行后随机延迟范围
    take_screenshot_on_fail: bool = True


class XianyuController:
    """闲鱼浏览器操作控制器

    参考 browser-use 的 Controller 模式，注册可执行的浏览器动作。
    区别：不用 LLM 驱动，而是预定义操作序列 + 异常分支推理。
    """

    def __init__(self, account_id: str = ""):
        self.account_id = account_id
        self._actions: dict[str, dict] = {}
        self._operation_log: list[dict] = []

    def action(
        self,
        description: str = "",
        max_retries: int = 3,
        need_login: bool = False,
        timeout: float = 30.0,
    ):
        """注册浏览器操作的装饰器

        用法：
            controller = XianyuController()

            @controller.action(description="点击发布按钮", need_login=True)
            async def click_publish(page: Page):
                await page.click('button:has-text("发布")')
        """
        def decorator(func: Callable) -> Callable:
            config = ActionConfig(
                description=description or func.__name__,
                max_retries=max_retries,
                need_login=need_login,
                timeout=timeout,
            )

            @functools.wraps(func)
            async def wrapper(page: Page, *args, **kwargs) -> ActionResult:
                return await self._execute_action(func, config, page, *args, **kwargs)

            self._actions[func.__name__] = {
                "func": wrapper,
                "config": config,
                "original": func,
            }
            return wrapper

        return decorator

    async def execute(self, action_name: str, page: Page, *args, **kwargs) -> ActionResult:
        """执行已注册的动作"""
        if action_name not in self._actions:
            return ActionResult(
                success=False,
                action_name=action_name,
                error=f"未注册的动作: {action_name}",
            )
        return await self._actions[action_name]["func"](page, *args, **kwargs)

    async def run_sequence(self, page: Page, sequence: list[dict]) -> list[ActionResult]:
        """执行操作序列

        Args:
            page: Playwright Page
            sequence: [{"action": "name", "args": {}, "optional": False}, ...]

        Returns:
            每步操作的执行结果列表
        """
        results = []
        for step in sequence:
            action_name = step["action"]
            args = step.get("args", {})
            optional = step.get("optional", False)

            logger.info(f"[{self.account_id}] 执行操作: {action_name} | {args}")
            result = await self.execute(action_name, page, **args)
            results.append(result)

            if not result.success and not optional:
                logger.error(f"[{self.account_id}] 操作失败，中断序列: {action_name} | {result.error}")
                break

        return results

    async def _execute_action(
        self,
        func: Callable,
        config: ActionConfig,
        page: Page,
        *args,
        **kwargs,
    ) -> ActionResult:
        """执行单个操作（含重试、延迟、日志）"""
        import random

        last_error = None
        for attempt in range(1, config.max_retries + 1):
            try:
                # 执行前随机延迟
                delay = random.uniform(*config.pre_delay)
                await asyncio.sleep(delay)

                start_time = time.time()

                # 执行操作
                result = await asyncio.wait_for(
                    func(page, *args, **kwargs),
                    timeout=config.timeout,
                )

                duration_ms = (time.time() - start_time) * 1000

                # 如果函数返回了ActionResult，直接使用
                if isinstance(result, ActionResult):
                    result.duration_ms = duration_ms
                    result.action_name = func.__name__
                else:
                    result = ActionResult(
                        success=True,
                        action_name=func.__name__,
                        data=result,
                        duration_ms=duration_ms,
                    )

                # 执行后随机延迟
                post_delay = random.uniform(*config.post_delay)
                await asyncio.sleep(post_delay)

                self._log_operation(result, attempt)
                return result

            except asyncio.TimeoutError:
                last_error = f"操作超时 ({config.timeout}s)"
                logger.warning(f"[{self.account_id}] {func.__name__} 尝试 {attempt}/{config.max_retries} 超时")

            except CaptchaDetected:
                logger.error(f"[{self.account_id}] {func.__name__} 检测到验证码")
                return ActionResult(
                    success=False,
                    action_name=func.__name__,
                    error="检测到验证码，需人工处理",
                )

            except LoginExpired:
                logger.error(f"[{self.account_id}] {func.__name__} 登录已过期")
                return ActionResult(
                    success=False,
                    action_name=func.__name__,
                    error="登录已过期",
                )

            except Exception as e:
                last_error = str(e)
                logger.warning(f"[{self.account_id}] {func.__name__} 尝试 {attempt}/{config.max_retries} 异常: {e}")

            # 重试延迟
            if attempt < config.max_retries:
                retry_delay = config.retry_delay * (2 ** (attempt - 1)) + random.uniform(0, 2)
                await asyncio.sleep(retry_delay)

        # 截图保存失败现场
        screenshot_path = None
        if config.take_screenshot_on_fail and page:
            try:
                screenshot_path = f"data/logs/fail_{self.account_id}_{func.__name__}_{int(time.time())}.png"
                await page.screenshot(path=screenshot_path, full_page=False)
            except Exception:
                pass

        result = ActionResult(
            success=False,
            action_name=func.__name__,
            error=last_error,
            screenshot_path=screenshot_path,
        )
        self._log_operation(result, config.max_retries)
        return result

    def _log_operation(self, result: ActionResult, attempt: int):
        """记录操作日志"""
        self._operation_log.append({
            "action": result.action_name,
            "success": result.success,
            "attempt": attempt,
            "duration_ms": result.duration_ms,
            "error": result.error,
            "timestamp": time.time(),
        })

    @property
    def registered_actions(self) -> list[str]:
        """列出所有已注册的动作"""
        return list(self._actions.keys())

    @property
    def operation_log(self) -> list[dict]:
        """获取操作日志"""
        return self._operation_log
