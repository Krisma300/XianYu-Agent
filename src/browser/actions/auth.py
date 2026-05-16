"""闲鱼登录与会话管理操作"""

from pathlib import Path
from playwright.async_api import Page

from loguru import logger
from src.browser.controller import XianyuController, ActionResult
from src.utils.exceptions import LoginExpired, CaptchaDetected

# 闲鱼URL
XIANYU_HOME = "https://www.goofish.com"
XIANYU_LOGIN = "https://www.goofish.com/login"

# 创建认证专用控制器
auth_controller = XianyuController("auth")


@auth_controller.action(description="检查登录状态", timeout=15)
async def check_login_status(page: Page) -> ActionResult:
    """检查当前是否已登录闲鱼

    通过检测页面上的用户头像/昵称元素判断
    """
    try:
        # 导航到首页
        await page.goto(XIANYU_HOME, wait_until="domcontentloaded", timeout=15000)
        await page.wait_for_timeout(2000)

        # 检查登录态：查找用户头像或昵称
        # 闲鱼PC端登录后右上角会显示头像
        is_logged_in = await page.evaluate("""
            () => {
                // 检查是否存在用户信息元素
                const avatar = document.querySelector('.header-avatar, .user-avatar, [class*="avatar"]');
                const nickname = document.querySelector('.header-nickname, .user-name, [class*="nickname"]');
                const loginBtn = document.querySelector('[class*="login"], [class*="登录"]');
                return {
                    hasAvatar: !!avatar,
                    hasNickname: !!nickname,
                    hasLoginBtn: !!loginBtn,
                    url: window.location.href
                };
            }
        """)

        if is_logged_in.get("hasAvatar") or is_logged_in.get("hasNickname"):
            logger.info("闲鱼登录状态正常")
            return ActionResult(success=True, action_name="check_login_status",
                                data={"logged_in": True})

        # 可能被跳转到登录页
        if "login" in is_logged_in.get("url", ""):
            logger.warning("未登录，当前在登录页")
            return ActionResult(success=True, action_name="check_login_status",
                                data={"logged_in": False})

        logger.info("无法确定登录状态，默认为已登录")
        return ActionResult(success=True, action_name="check_login_status",
                            data={"logged_in": True, "uncertain": True})

    except Exception as e:
        return ActionResult(success=False, action_name="check_login_status",
                            error=f"检查登录状态异常: {e}")


@auth_controller.action(description="等待扫码登录", timeout=120)
async def wait_for_qr_login(page: Page, storage_path: str = "") -> ActionResult:
    """打开登录页面等待用户扫码登录

    Args:
        page: Playwright Page
        storage_path: storageState 保存路径
    """
    try:
        await page.goto(XIANYU_LOGIN, wait_until="domcontentloaded", timeout=20000)
        logger.info("已打开闲鱼登录页，请扫码登录...")

        # 截图展示二维码
        qr_screenshot = f"data/images/qr_login_{int(__import__('time').time())}.png"
        await page.screenshot(path=qr_screenshot, full_page=False)
        logger.info(f"二维码截图已保存: {qr_screenshot}")

        # 等待登录成功（URL跳转或出现用户头像）
        try:
            # 等待URL变化或出现登录后元素
            await page.wait_for_function("""
                () => {
                    const url = window.location.href;
                    return !url.includes('/login') ||
                           document.querySelector('.header-avatar, .user-avatar, [class*="avatar"]');
                }
            """, timeout=120000)
        except Exception:
            return ActionResult(success=False, action_name="wait_for_qr_login",
                                error="等待登录超时(120s)")

        # 保存 storageState
        if storage_path:
            context = page.context
            await context.storage_state(path=storage_path)
            logger.info(f"StorageState 已保存: {storage_path}")

        return ActionResult(success=True, action_name="wait_for_qr_login",
                            data={"storage_path": storage_path})

    except Exception as e:
        return ActionResult(success=False, action_name="wait_for_qr_login",
                            error=str(e))


@auth_controller.action(description="恢复登录会话", timeout=30)
async def restore_session(page: Page, storage_path: str) -> ActionResult:
    """使用已保存的 storageState 恢复登录会话

    Args:
        page: Playwright Page
        storage_path: storageState 文件路径
    """
    path = Path(storage_path)
    if not path.exists():
        return ActionResult(success=False, action_name="restore_session",
                            error=f"storageState 文件不存在: {storage_path}")

    try:
        # 使用已有的 context（通过 browser_svc 加载 storageState）
        # 此处仅做验证
        await page.goto(XIANYU_HOME, wait_until="domcontentloaded", timeout=15000)
        await page.wait_for_timeout(2000)

        # 检查是否恢复了登录
        result = await check_login_status(page)
        if result.success and result.data.get("logged_in"):
            logger.info("会话恢复成功")
            return ActionResult(success=True, action_name="restore_session",
                                data={"restored": True})

        logger.warning("会话恢复失败，storageState 可能已过期")
        return ActionResult(success=False, action_name="restore_session",
                            error="会话已过期，需要重新登录")

    except Exception as e:
        return ActionResult(success=False, action_name="restore_session",
                            error=str(e))


@auth_controller.action(description="检测验证码", timeout=5)
async def detect_captcha(page: Page) -> ActionResult:
    """检测当前页面是否出现验证码"""
    try:
        has_captcha = await page.evaluate("""
            () => {
                const captchaSelectors = [
                    '[class*="captcha"]', '[class*="verify"]',
                    '[class*="slider"]', '[id*="captcha"]',
                    '[class*="nc_"]', '.J_MIDDLEWARE_FRAME_WIDGET',
                    '#nocaptcha', '[class*="risk"]'
                ];
                for (const sel of captchaSelectors) {
                    if (document.querySelector(sel)) return true;
                }
                return false;
            }
        """)

        if has_captcha:
            logger.warning("检测到验证码/风控页面")
            raise CaptchaDetected()

        return ActionResult(success=True, action_name="detect_captcha",
                            data={"has_captcha": False})

    except CaptchaDetected:
        raise
    except Exception as e:
        return ActionResult(success=True, action_name="detect_captcha",
                            data={"has_captcha": False, "check_error": str(e)})
