"""闲鱼发布商品操作

完整的发布流程：填写标题 → 上传图片 → 填写描述 → 设置价格 → 选择分类 → 发布
"""

import os
import random
from pathlib import Path
from playwright.async_api import Page

from loguru import logger
from src.browser.controller import XianyuController, ActionResult

XIANYU_PUBLISH = "https://www.goofish.com/publish"

publish_controller = XianyuController("publish")


@publish_controller.action(description="导航到发布页面", need_login=True, timeout=20)
async def navigate_to_publish(page: Page) -> ActionResult:
    """打开闲鱼发布页面"""
    try:
        await page.goto(XIANYU_PUBLISH, wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_timeout(2000)

        url = page.url
        if "login" in url:
            return ActionResult(success=False, action_name="navigate_to_publish",
                                error="未登录，跳转到了登录页")

        logger.info("已到达发布页面")
        return ActionResult(success=True, action_name="navigate_to_publish")

    except Exception as e:
        return ActionResult(success=False, action_name="navigate_to_publish", error=str(e))


@publish_controller.action(description="填写商品标题", need_login=True, timeout=15)
async def fill_title(page: Page, title: str) -> ActionResult:
    """填写商品标题

    Args:
        title: 标题（建议30字以内）
    """
    try:
        # 查找标题输入框（多个可能的选择器）
        title_selectors = [
            'input[placeholder*="标题"]',
            'input[placeholder*="title"]',
            'textarea[placeholder*="标题"]',
            '#title',
            '[class*="title"] input',
            '[class*="title"] textarea',
        ]

        title_input = None
        for sel in title_selectors:
            try:
                title_input = await page.wait_for_selector(sel, timeout=3000)
                if title_input:
                    break
            except Exception:
                continue

        if not title_input:
            # 通用方案：通过JS查找
            title_input = await page.query_selector('input[type="text"]:first-of-type')

        if not title_input:
            return ActionResult(success=False, action_name="fill_title",
                                error="未找到标题输入框")

        # 清空并逐字输入（模拟人类打字）
        await title_input.click()
        await title_input.fill("")
        await page.wait_for_timeout(300)

        for char in title:
            await title_input.type(char, delay=50 + random.randint(0, 100))

        await page.wait_for_timeout(500)
        logger.info(f"标题已填写: {title}")
        return ActionResult(success=True, action_name="fill_title", data={"title": title})

    except Exception as e:
        return ActionResult(success=False, action_name="fill_title", error=str(e))


@publish_controller.action(description="上传商品图片", need_login=True, timeout=60)
async def upload_images(page: Page, image_paths: list[str]) -> ActionResult:
    """上传商品图片

    Args:
        image_paths: 本地图片路径列表
    """
    try:
        uploaded = 0
        for img_path in image_paths:
            if not os.path.exists(img_path):
                logger.warning(f"图片不存在，跳过: {img_path}")
                continue

            # 查找文件上传input
            file_input = await page.query_selector('input[type="file"][accept*="image"]')
            if not file_input:
                # 点击上传按钮触发文件选择
                upload_btn_selectors = [
                    '[class*="upload"] input[type="file"]',
                    '[class*="image-upload"] input',
                    'input[type="file"]',
                ]
                for sel in upload_btn_selectors:
                    file_input = await page.query_selector(sel)
                    if file_input:
                        break

            if not file_input:
                return ActionResult(success=False, action_name="upload_images",
                                    error="未找到文件上传控件")

            await file_input.set_input_files(img_path)
            await page.wait_for_timeout(2000)  # 等待上传完成
            uploaded += 1
            logger.info(f"图片已上传 ({uploaded}/{len(image_paths)}): {img_path}")

        return ActionResult(success=True, action_name="upload_images",
                            data={"uploaded": uploaded, "total": len(image_paths)})

    except Exception as e:
        return ActionResult(success=False, action_name="upload_images", error=str(e))


@publish_controller.action(description="填写商品描述", need_login=True, timeout=20)
async def fill_description(page: Page, description: str) -> ActionResult:
    """填写商品描述详情"""
    try:
        desc_selectors = [
            'textarea[placeholder*="描述"]',
            'textarea[placeholder*="详情"]',
            'textarea[placeholder*="description"]',
            '[class*="description"] textarea',
            '[class*="editor"] [contenteditable="true"]',
            'textarea:not([placeholder*="标题"])',
        ]

        desc_input = None
        for sel in desc_selectors:
            try:
                desc_input = await page.wait_for_selector(sel, timeout=2000)
                if desc_input:
                    break
            except Exception:
                continue

        if not desc_input:
            return ActionResult(success=False, action_name="fill_description",
                                error="未找到描述输入框")

        await desc_input.click()
        await desc_input.fill("")

        # 分段输入长文本
        chunk_size = 20
        for i in range(0, len(description), chunk_size):
            chunk = description[i:i + chunk_size]
            await desc_input.type(chunk, delay=30 + random.randint(0, 50))
            await page.wait_for_timeout(100)

        logger.info(f"描述已填写 ({len(description)}字)")
        return ActionResult(success=True, action_name="fill_description")

    except Exception as e:
        return ActionResult(success=False, action_name="fill_description", error=str(e))


@publish_controller.action(description="设置价格", need_login=True, timeout=10)
async def set_price(page: Page, price: float) -> ActionResult:
    """设置商品价格"""
    try:
        price_str = f"{price:.2f}"

        price_selectors = [
            'input[placeholder*="价格"]',
            'input[placeholder*="price"]',
            'input[type="number"]',
            '[class*="price"] input',
        ]

        price_input = None
        for sel in price_selectors:
            try:
                price_input = await page.wait_for_selector(sel, timeout=2000)
                if price_input:
                    break
            except Exception:
                continue

        if not price_input:
            return ActionResult(success=False, action_name="set_price",
                                error="未找到价格输入框")

        await price_input.click()
        await price_input.fill("")
        await page.wait_for_timeout(200)
        await price_input.type(price_str, delay=80)

        logger.info(f"价格已设置: {price_str}")
        return ActionResult(success=True, action_name="set_price",
                            data={"price": price})

    except Exception as e:
        return ActionResult(success=False, action_name="set_price", error=str(e))


@publish_controller.action(description="设置运费", need_login=True, timeout=10)
async def set_shipping(page: Page, shipping_option: str = "free") -> ActionResult:
    """设置运费选项

    Args:
        shipping_option: free(包邮) | buyer(买家付) | specific(指定运费)
    """
    try:
        if shipping_option == "free":
            # 点击包邮选项
            free_selectors = [
                'text=包邮',
                'label:has-text("包邮")',
                '[class*="shipping"] label:has-text("包邮")',
            ]
            for sel in free_selectors:
                try:
                    await page.click(sel, timeout=3000)
                    logger.info("已选择包邮")
                    return ActionResult(success=True, action_name="set_shipping",
                                        data={"option": "free"})
                except Exception:
                    continue

        return ActionResult(success=True, action_name="set_shipping",
                            data={"option": shipping_option, "note": "跳过运费设置"})

    except Exception as e:
        return ActionResult(success=False, action_name="set_shipping", error=str(e))


@publish_controller.action(description="选择商品分类", need_login=True, timeout=15)
async def select_category(page: Page, category_path: list[str]) -> ActionResult:
    """选择商品分类

    Args:
        category_path: 分类路径 ["数码", "手机", "手机配件"]
    """
    try:
        for cat_name in category_path:
            # 点击分类选项
            cat_selectors = [
                f'text="{cat_name}"',
                f'[class*="category"]:has-text("{cat_name}")',
                f'li:has-text("{cat_name}")',
                f'label:has-text("{cat_name}")',
            ]

            clicked = False
            for sel in cat_selectors:
                try:
                    await page.click(sel, timeout=3000)
                    clicked = True
                    await page.wait_for_timeout(1000)
                    break
                except Exception:
                    continue

            if not clicked:
                logger.warning(f"未找到分类选项: {cat_name}")

        logger.info(f"分类已选择: {' > '.join(category_path)}")
        return ActionResult(success=True, action_name="select_category",
                            data={"category": category_path})

    except Exception as e:
        return ActionResult(success=False, action_name="select_category", error=str(e))


@publish_controller.action(description="设置新旧程度", need_login=True, timeout=10)
async def set_condition(page: Page, condition: str = "全新") -> ActionResult:
    """设置商品新旧程度

    Args:
        condition: 全新 | 几乎全新 | 有瑕疵 | 老旧
    """
    try:
        condition_selectors = [
            f'text="{condition}"',
            f'label:has-text("{condition}")',
            f'[class*="condition"]:has-text("{condition}")',
        ]

        for sel in condition_selectors:
            try:
                await page.click(sel, timeout=3000)
                logger.info(f"新旧程度已设置: {condition}")
                return ActionResult(success=True, action_name="set_condition",
                                    data={"condition": condition})
            except Exception:
                continue

        return ActionResult(success=True, action_name="set_condition",
                            data={"condition": condition, "note": "未找到选项，跳过"})

    except Exception as e:
        return ActionResult(success=False, action_name="set_condition", error=str(e))


@publish_controller.action(description="点击发布按钮", need_login=True, timeout=20)
async def click_publish(page: Page) -> ActionResult:
    """点击最终发布按钮"""
    try:
        publish_selectors = [
            'button:has-text("发布")',
            'button:has-text("立即发布")',
            '[class*="publish"] button',
            '[class*="submit"] button',
            'button[type="submit"]',
        ]

        for sel in publish_selectors:
            try:
                btn = await page.wait_for_selector(sel, timeout=3000)
                if btn and await btn.is_visible():
                    await btn.click()
                    await page.wait_for_timeout(3000)

                    # 检查是否发布成功
                    success_indicators = await page.evaluate("""
                        () => {
                            const text = document.body.innerText;
                            return {
                                hasSuccess: text.includes('发布成功') || text.includes('上架成功'),
                                hasError: text.includes('发布失败') || text.includes('违规'),
                                currentUrl: window.location.href
                            };
                        }
                    """)

                    if success_indicators.get("hasSuccess"):
                        logger.info("商品发布成功!")
                        return ActionResult(success=True, action_name="click_publish",
                                            data={"published": True})

                    if success_indicators.get("hasError"):
                        return ActionResult(success=False, action_name="click_publish",
                                            error="发布失败，可能包含违规内容")

                    # 没有明确成功/失败提示，截图记录
                    logger.info("发布按钮已点击，等待结果确认")
                    return ActionResult(success=True, action_name="click_publish",
                                        data={"published": "pending"})

            except Exception:
                continue

        return ActionResult(success=False, action_name="click_publish",
                            error="未找到发布按钮")

    except Exception as e:
        return ActionResult(success=False, action_name="click_publish", error=str(e))


# ============================================================
# 完整发布序列
# ============================================================
PUBLISH_SEQUENCE = [
    {"action": "navigate_to_publish", "args": {}},
    {"action": "fill_title", "args": {"title": "{{title}}"}},
    {"action": "upload_images", "args": {"image_paths": "{{image_paths}}"}},
    {"action": "fill_description", "args": {"description": "{{description}}"}},
    {"action": "set_price", "args": {"price": "{{price}}"}},
    {"action": "set_shipping", "args": {"shipping_option": "free"}},
    {"action": "set_condition", "args": {"condition": "全新"}},
    {"action": "click_publish", "args": {}},
]
