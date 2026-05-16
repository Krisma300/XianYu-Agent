"""反检测行为模拟服务

三层防御策略的 L2 层：
- 鼠标轨迹模拟（贝塞尔曲线）
- 打字速度随机化
- 页面滚动节奏
- 操作间"思考时间"
"""

import asyncio
import math
import random
import time
from typing import Optional

from playwright.async_api import Page
from config.settings import get_settings


class AntiDetectService:
    """人类行为模拟服务"""

    @staticmethod
    async def human_move(page: Page, x: float, y: float, steps: int = 0):
        """模拟人类鼠标移动轨迹（贝塞尔曲线）

        Args:
            page: Playwright Page
            x: 目标X坐标
            y: 目标Y坐标
            steps: 移动步数（0 = 自动）
        """
        # 获取当前鼠标位置（估测为页面中心）
        current_x = random.randint(200, 800)
        current_y = random.randint(200, 500)

        if steps == 0:
            distance = math.sqrt((x - current_x) ** 2 + (y - current_y) ** 2)
            steps = max(10, int(distance / 10))

        # 贝塞尔曲线控制点
        cp1_x = current_x + (x - current_x) * 0.3 + random.randint(-50, 50)
        cp1_y = current_y + (y - current_y) * 0.3 + random.randint(-50, 50)
        cp2_x = current_x + (x - current_x) * 0.7 + random.randint(-30, 30)
        cp2_y = current_y + (y - current_y) * 0.7 + random.randint(-30, 30)

        for i in range(steps + 1):
            t = i / steps
            # 三次贝塞尔曲线
            bx = (
                (1 - t) ** 3 * current_x
                + 3 * (1 - t) ** 2 * t * cp1_x
                + 3 * (1 - t) * t ** 2 * cp2_x
                + t ** 3 * x
            )
            by = (
                (1 - t) ** 3 * current_y
                + 3 * (1 - t) ** 2 * t * cp1_y
                + 3 * (1 - t) * t ** 2 * cp2_y
                + t ** 3 * y
            )

            await page.mouse.move(bx, by)
            await asyncio.sleep(random.uniform(0.005, 0.02))

    @staticmethod
    async def human_click(page: Page, selector: str):
        """模拟人类点击：移动过去 + 停顿 + 点击"""
        try:
            element = await page.wait_for_selector(selector, timeout=5000)
            if element:
                box = await element.bounding_box()
                if box:
                    # 目标点加随机偏移
                    target_x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
                    target_y = box["y"] + box["height"] * random.uniform(0.3, 0.7)

                    # 移动过去
                    await AntiDetectService.human_move(page, target_x, target_y)

                    # 停顿（"思考"时间）
                    await asyncio.sleep(random.uniform(0.1, 0.3))

                    # 点击
                    await page.mouse.click(target_x, target_y)
                    return True
        except Exception:
            pass
        return False

    @staticmethod
    async def human_type(page: Page, selector: str, text: str, clear_first: bool = True):
        """模拟人类打字速度"""
        element = await page.wait_for_selector(selector, timeout=5000)
        if not element:
            return

        await element.click()
        if clear_first:
            await element.fill("")
            await asyncio.sleep(random.uniform(0.1, 0.3))

        for char in text:
            await page.keyboard.type(char)
            # 中文输入较慢，英文较快
            if ord(char) > 127:
                await asyncio.sleep(random.uniform(0.05, 0.15))
            else:
                await asyncio.sleep(random.uniform(0.03, 0.1))

            # 偶尔停顿（"思考"）
            if random.random() < 0.05:
                await asyncio.sleep(random.uniform(0.3, 0.8))

    @staticmethod
    async def human_scroll(page: Page, direction: str = "down", amount: int = 0):
        """模拟人类滚动

        Args:
            direction: up | down
            amount: 滚动像素（0 = 随机）
        """
        if amount == 0:
            amount = random.randint(100, 500)

        if direction == "up":
            amount = -amount

        # 分多次滚动（不是一次到位）
        steps = random.randint(3, 8)
        step_amount = amount / steps

        for _ in range(steps):
            await page.mouse.wheel(0, int(step_amount))
            await asyncio.sleep(random.uniform(0.05, 0.15))

    @staticmethod
    async def random_page_browse(page: Page, min_seconds: float = 2, max_seconds: float = 8):
        """模拟随机浏览行为（无目的地看页面）"""
        duration = random.uniform(min_seconds, max_seconds)
        end_time = time.time() + duration

        while time.time() < end_time:
            action = random.choice(["scroll", "move", "wait"])
            if action == "scroll":
                await AntiDetectService.human_scroll(page, random.choice(["up", "down"]))
            elif action == "move":
                await AntiDetectService.human_move(
                    page,
                    random.randint(100, 1000),
                    random.randint(100, 600),
                )
            else:
                await asyncio.sleep(random.uniform(0.5, 2))

    @staticmethod
    async def think_delay(min_sec: float = 1.0, max_sec: float = 5.0):
        """模拟"思考"延迟（操作间的人类反应时间）"""
        await asyncio.sleep(random.uniform(min_sec, max_sec))

    @staticmethod
    async def page_load_wait(page: Page, extra_wait: bool = True):
        """等待页面加载完成 + 额外随机等待"""
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass

        if extra_wait:
            await asyncio.sleep(random.uniform(1, 3))

    @staticmethod
    def get_random_operation_delay() -> float:
        """获取随机操作间隔（符合闲鱼节奏）"""
        settings = get_settings()
        return random.uniform(
            settings.xianyu_operation_delay_min,
            settings.xianyu_operation_delay_max,
        )
