"""自定义异常定义"""


class XianyuAIException(Exception):
    """系统基础异常"""

    def __init__(self, message: str, code: str = "UNKNOWN_ERROR"):
        self.message = message
        self.code = code
        super().__init__(message)


class BrowserException(XianyuAIException):
    """浏览器操作异常"""


class BrowserCrashed(BrowserException):
    """浏览器崩溃"""

    def __init__(self, message: str = "浏览器进程已崩溃"):
        super().__init__(message, code="BROWSER_CRASHED")


class LoginExpired(BrowserException):
    """登录过期"""

    def __init__(self, account_id: str = ""):
        super().__init__(f"账号 {account_id} 登录已过期", code="LOGIN_EXPIRED")


class CaptchaDetected(BrowserException):
    """检测到验证码"""

    def __init__(self):
        super().__init__("检测到验证码，需人工处理", code="CAPTCHA_DETECTED")


class PublishFailed(BrowserException):
    """发布失败"""

    def __init__(self, reason: str = ""):
        super().__init__(f"商品发布失败: {reason}", code="PUBLISH_FAILED")


class SourcingException(XianyuAIException):
    """采集异常"""


class AntiCrawlDetected(SourcingException):
    """反爬检测"""

    def __init__(self, platform: str = ""):
        super().__init__(f"平台 {platform} 触发反爬机制", code="ANTI_CRAWL")


class ContentGenException(XianyuAIException):
    """内容生成异常"""


class LLMTimeout(ContentGenException):
    """LLM调用超时"""

    def __init__(self):
        super().__init__("LLM调用超时", code="LLM_TIMEOUT")


class OrderException(XianyuAIException):
    """订单异常"""


class ProxyOrderFailed(OrderException):
    """代拍失败"""

    def __init__(self, reason: str = ""):
        super().__init__(f"代拍失败: {reason}", code="PROXY_ORDER_FAILED")


class LogisticsException(XianyuAIException):
    """物流异常"""


class ImageProcessException(XianyuAIException):
    """图片处理异常"""


class ConfigException(XianyuAIException):
    """配置异常"""
