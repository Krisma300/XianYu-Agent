"""发布Agent

使用浏览器自动化完成闲鱼商品发布全流程
"""

from src.agents.base import BaseAgent
from src.services.browser_svc import get_browser_service
from src.services.anti_detect_svc import AntiDetectService
from src.browser.actions.publish import publish_controller
from loguru import logger


class PublishingAgent(BaseAgent):
    """发布Agent

    职责：控制浏览器完成闲鱼商品发布
    """

    def __init__(self, **kwargs):
        super().__init__(name="PublishingAgent", model_provider="openai", model_name="gpt-4o-mini", **kwargs)

    async def run(self, state: dict) -> dict:
        """执行发布流程"""
        account_id = state.get("account_id", "")
        content = state.get("generated_content", {})
        images = state.get("processed_images", [])
        price = state.get("selling_price", 0)
        product_info = state.get("source_product", {})

        if not content:
            return {"publish_result": {"success": False, "error": "缺少生成的内容"}, "errors": ["缺少生成的内容"]}

        browser_svc = await get_browser_service()

        try:
            async with browser_svc.get_context(account_id) as context:
                page = await context.new_page()

                # 执行发布序列
                anti_detect = AntiDetectService()

                # 1. 导航到发布页
                result = await publish_controller.execute("navigate_to_publish", page)
                if not result.success:
                    return {"publish_result": {"success": False, "error": result.error}}

                await anti_detect.think_delay(1, 3)

                # 2. 填写标题
                result = await publish_controller.execute("fill_title", page, title=content.get("title", ""))
                if not result.success:
                    return {"publish_result": {"success": False, "error": f"标题填写失败: {result.error}"}}

                await anti_detect.think_delay(1, 2)

                # 3. 上传图片
                if images:
                    result = await publish_controller.execute("upload_images", page, image_paths=images)
                    if not result.success:
                        logger.warning(f"图片上传失败: {result.error}")

                await anti_detect.think_delay(1, 3)

                # 4. 填写描述
                result = await publish_controller.execute(
                    "fill_description", page, description=content.get("description", "")
                )

                await anti_detect.think_delay(1, 2)

                # 5. 设置价格
                result = await publish_controller.execute("set_price", page, price=price)

                await anti_detect.think_delay(1, 2)

                # 6. 包邮
                await publish_controller.execute("set_shipping", page, shipping_option="free")

                await anti_detect.think_delay(1, 2)

                # 7. 设置新旧程度
                await publish_controller.execute("set_condition", page, condition="全新")

                await anti_detect.think_delay(2, 5)

                # 8. 点击发布
                result = await publish_controller.execute("click_publish", page)

                await page.close()

                # 保存 storageState
                storage_path = f"data/cookies/state_{account_id}.json"
                await browser_svc.save_storage_state(account_id, storage_path)

                if result.success:
                    logger.info(f"商品发布成功: {content.get('title', '')}")
                    return {
                        "publish_result": {
                            "success": True,
                            "title": content.get("title"),
                            "operation_log": publish_controller.operation_log,
                        }
                    }
                else:
                    return {
                        "publish_result": {"success": False, "error": result.error},
                        "errors": [result.error or "发布失败"],
                    }

        except Exception as e:
            logger.error(f"发布流程异常: {e}")
            return {
                "publish_result": {"success": False, "error": str(e)},
                "errors": [str(e)],
            }
