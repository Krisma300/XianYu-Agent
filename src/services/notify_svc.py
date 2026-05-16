"""通知服务

支持企业微信机器人、钉钉机器人推送通知
"""

import httpx
from loguru import logger
from config.settings import get_settings

settings = get_settings()


class NotifyService:
    """通知服务"""

    @staticmethod
    async def send_wecom(text: str, mentioned: list[str] = None):
        """发送企业微信通知"""
        if not settings.wecom_webhook_url or not settings.notify_enabled:
            return

        payload = {
            "msgtype": "text",
            "text": {
                "content": text,
                "mentioned_list": mentioned or [],
            },
        }

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(settings.wecom_webhook_url, json=payload)
                logger.info("企业微信通知已发送")
        except Exception as e:
            logger.error(f"企业微信通知失败: {e}")

    @staticmethod
    async def send_dingtalk(text: str):
        """发送钉钉通知"""
        if not settings.dingtalk_webhook_url or not settings.notify_enabled:
            return

        payload = {
            "msgtype": "text",
            "text": {"content": text},
        }

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(settings.dingtalk_webhook_url, json=payload)
                logger.info("钉钉通知已发送")
        except Exception as e:
            logger.error(f"钉钉通知失败: {e}")

    @staticmethod
    async def notify(text: str, level: str = "info"):
        """统一通知入口"""
        prefix = {"info": "ℹ️", "warning": "⚠️", "error": "🚨", "success": "✅"}.get(level, "")
        message = f"{prefix} [闲鱼AI] {text}"

        await NotifyService.send_wecom(message)
        await NotifyService.send_dingtalk(message)


# 快捷方法
async def notify_login_expired(account_id: str):
    await NotifyService.notify(f"账号 {account_id} 登录已过期，请重新扫码", "warning")


async def notify_captcha(account_id: str):
    await NotifyService.notify(f"账号 {account_id} 触发验证码，请人工处理", "error")


async def notify_new_order(order_info: dict):
    await NotifyService.notify(
        f"新订单! 商品: {order_info.get('product_title', '')} | 金额: ¥{order_info.get('price', 0)}",
        "success",
    )


async def notify_publish_success(product_title: str):
    await NotifyService.notify(f"商品发布成功: {product_title}", "success")
