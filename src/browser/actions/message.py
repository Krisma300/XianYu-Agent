"""闲鱼消息读取与回复操作"""

from playwright.async_api import Page
from loguru import logger
from src.browser.controller import XianyuController, ActionResult

XIANYU_MESSAGE = "https://www.goofish.com/message"

message_controller = XianyuController("message")


@message_controller.action(description="导航到消息页面", need_login=True, timeout=20)
async def navigate_to_messages(page: Page) -> ActionResult:
    """打开闲鱼消息列表"""
    try:
        await page.goto(XIANYU_MESSAGE, wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_timeout(2000)
        return ActionResult(success=True, action_name="navigate_to_messages")
    except Exception as e:
        return ActionResult(success=False, action_name="navigate_to_messages", error=str(e))


@message_controller.action(description="获取未读消息列表", need_login=True, timeout=15)
async def get_unread_messages(page: Page) -> ActionResult:
    """获取当前所有未读消息

    Returns:
        [{"buyer_id": "", "buyer_name": "", "last_message": "", "unread_count": 0}, ...]
    """
    try:
        messages = await page.evaluate("""
            () => {
                const items = document.querySelectorAll(
                    '[class*="message-item"], [class*="chat-list"] [class*="item"], ' +
                    '[class*="conversation"], [class*="session-item"]'
                );
                const result = [];
                items.forEach(item => {
                    const name = item.querySelector(
                        '[class*="name"], [class*="nickname"], [class*="title"]'
                    );
                    const msg = item.querySelector(
                        '[class*="last-msg"], [class*="preview"], [class*="content"]'
                    );
                    const badge = item.querySelector(
                        '[class*="badge"], [class*="unread"], [class*="count"]'
                    );

                    result.push({
                        name: name ? name.innerText.trim() : '',
                        lastMessage: msg ? msg.innerText.trim() : '',
                        unreadCount: badge ? parseInt(badge.innerText) || 1 : 0,
                        hasUnread: !!badge,
                    });
                });
                return result;
            }
        """)

        unread = [m for m in messages if m.get("hasUnread")]
        logger.info(f"获取到 {len(messages)} 个会话，{len(unread)} 个未读")

        return ActionResult(success=True, action_name="get_unread_messages",
                            data={"all": messages, "unread": unread})

    except Exception as e:
        return ActionResult(success=False, action_name="get_unread_messages", error=str(e))


@message_controller.action(description="点击进入会话", need_login=True, timeout=10)
async def click_conversation(page: Page, buyer_name: str) -> ActionResult:
    """点击进入与特定买家的会话"""
    try:
        selectors = [
            f'text="{buyer_name}"',
            f'[class*="name"]:has-text("{buyer_name}")',
            f'[class*="item"]:has-text("{buyer_name}")',
        ]

        for sel in selectors:
            try:
                await page.click(sel, timeout=5000)
                await page.wait_for_timeout(1500)
                logger.info(f"已进入与 {buyer_name} 的会话")
                return ActionResult(success=True, action_name="click_conversation",
                                    data={"buyer_name": buyer_name})
            except Exception:
                continue

        return ActionResult(success=False, action_name="click_conversation",
                            error=f"未找到买家: {buyer_name}")

    except Exception as e:
        return ActionResult(success=False, action_name="click_conversation", error=str(e))


@message_controller.action(description="读取会话消息", need_login=True, timeout=15)
async def read_messages(page: Page) -> ActionResult:
    """读取当前会话的所有消息"""
    try:
        messages = await page.evaluate("""
            () => {
                const msgs = document.querySelectorAll(
                    '[class*="message-content"], [class*="chat-item"], ' +
                    '[class*="msg-item"], [class*="bubble"]'
                );
                const result = [];
                msgs.forEach(msg => {
                    const isMine = msg.classList.toString().includes('right') ||
                                   msg.classList.toString().includes('self') ||
                                   msg.classList.toString().includes('mine') ||
                                   msg.closest('[class*="right"], [class*="self"]');
                    const text = msg.querySelector(
                        '[class*="text"], [class*="content"], span, p'
                    );
                    if (text && text.innerText.trim()) {
                        result.push({
                            content: text.innerText.trim(),
                            direction: isMine ? 'out' : 'in',
                        });
                    }
                });
                return result;
            }
        """)

        logger.info(f"读取到 {len(messages)} 条消息")
        return ActionResult(success=True, action_name="read_messages",
                            data={"messages": messages})

    except Exception as e:
        return ActionResult(success=False, action_name="read_messages", error=str(e))


@message_controller.action(description="发送消息", need_login=True, timeout=15)
async def send_message(page: Page, content: str) -> ActionResult:
    """在当前会话中发送消息

    Args:
        content: 消息文本
    """
    try:
        # 查找输入框
        input_selectors = [
            '[class*="input"] textarea',
            '[class*="input"] [contenteditable="true"]',
            '[class*="editor"] textarea',
            'textarea[placeholder*="输入"]',
            'textarea[placeholder*="input"]',
        ]

        input_el = None
        for sel in input_selectors:
            try:
                input_el = await page.wait_for_selector(sel, timeout=3000)
                if input_el:
                    break
            except Exception:
                continue

        if not input_el:
            return ActionResult(success=False, action_name="send_message",
                                error="未找到消息输入框")

        # 输入消息
        await input_el.click()
        await input_el.fill("")
        await page.wait_for_timeout(200)

        # 模拟人类打字
        for char in content:
            await input_el.type(char, delay=30 + __import__("random").randint(0, 70))

        await page.wait_for_timeout(500)

        # 点击发送按钮
        send_selectors = [
            'button:has-text("发送")',
            '[class*="send"] button',
            '[class*="send"]',
            'button[type="submit"]',
        ]

        for sel in send_selectors:
            try:
                await page.click(sel, timeout=3000)
                logger.info(f"消息已发送: {content[:50]}...")
                return ActionResult(success=True, action_name="send_message",
                                    data={"content": content})
            except Exception:
                continue

        # 备选方案：回车发送
        await input_el.press("Enter")
        logger.info(f"消息已发送(Enter): {content[:50]}...")
        return ActionResult(success=True, action_name="send_message",
                            data={"content": content, "method": "enter"})

    except Exception as e:
        return ActionResult(success=False, action_name="send_message", error=str(e))


@message_controller.action(description="检测成交信号", need_login=True, timeout=10)
async def detect_deal_signal(page: Page) -> ActionResult:
    """检测当前会话是否包含成交信号

    通过页面元素判断是否有买家拍下/付款的系统消息
    """
    try:
        signal = await page.evaluate("""
            () => {
                const text = document.body.innerText;
                const dealKeywords = [
                    '已拍下', '已付款', '已购买', '买家已付款',
                    '等待发货', '去发货', '已卖出', '交易成功'
                ];
                for (const kw of dealKeywords) {
                    if (text.includes(kw)) return { detected: true, keyword: kw };
                }
                return { detected: false };
            }
        """)

        if signal.get("detected"):
            logger.info(f"检测到成交信号: {signal.get('keyword')}")
            return ActionResult(success=True, action_name="detect_deal_signal",
                                data={"deal_detected": True, "keyword": signal["keyword"]})

        return ActionResult(success=True, action_name="detect_deal_signal",
                            data={"deal_detected": False})

    except Exception as e:
        return ActionResult(success=False, action_name="detect_deal_signal", error=str(e))
