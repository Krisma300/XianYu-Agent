"""闲鱼 WebSocket 消息实时监听

参考 xianyu-auto-reply-fix 的方案：
- 直连 wss://wss-goofish.dingtalk.com/
- 用 Cookie 的 _m_h5_tk 通过 JS 算法生成签名 token
- Protobuf 解码消息
- 心跳保活 + Token 自动刷新

优势：毫秒级实时，不依赖浏览器 DOM 轮询
"""

import asyncio
import json
import time
import hashlib
import base64
from enum import Enum
from typing import Optional, Callable, Awaitable
from dataclasses import dataclass, field

import websockets
from loguru import logger

from config.settings import get_settings

settings = get_settings()

# 闲鱼 WebSocket 地址
XIANYU_WS_URL = "wss://wss-goofish.dingtalk.com/"

# 心跳配置
HEARTBEAT_INTERVAL = 15  # 秒
HEARTBEAT_TIMEOUT = 30   # 秒
TOKEN_REFRESH_INTERVAL = 20 * 3600  # 20小时
SESSION_KEEPALIVE_INTERVAL = 10 * 60  # 10分钟


class ConnectionState(Enum):
    """连接状态机（参考 xianyu-auto-reply-fix）"""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"
    CLOSED = "closed"


@dataclass
class XianyuMessage:
    """解析后的闲鱼消息"""
    msg_id: str = ""
    session_id: str = ""  # 会话ID
    sender_id: str = ""   # 发送者ID
    sender_name: str = ""
    receiver_id: str = ""  # 接收者ID
    content: str = ""      # 消息文本内容
    msg_type: str = "text"  # text/image/item/card
    item_id: str = ""      # 关联商品ID
    direction: str = "in"  # in=收到 / out=发出
    timestamp: float = 0
    raw: dict = field(default_factory=dict)


class XianyuWebSocketClient:
    """闲鱼 WebSocket 客户端

    实时监听闲鱼消息，替代 Playwright DOM 轮询方案。
    参考 xianyu-auto-reply-fix 的 XianyuLive 类的核心逻辑。
    """

    def __init__(self, account_id: str, cookies: dict):
        self.account_id = account_id
        self.cookies = cookies

        # 连接状态
        self.state = ConnectionState.DISCONNECTED
        self._ws: Optional[websockets.WebSocketClientProtocol] = None

        # 回调
        self._message_handler: Optional[Callable[[XianyuMessage], Awaitable[None]]] = None
        self._state_change_handler: Optional[Callable[[ConnectionState], Awaitable[None]]] = None

        # 内部任务
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._token_refresh_task: Optional[asyncio.Task] = None
        self._listen_task: Optional[asyncio.Task] = None

        # Token
        self._token: str = ""
        self._token_expire: float = 0

        # 重连
        self._reconnect_count = 0
        self._max_reconnect = 10
        self._reconnect_base_delay = 5

    def on_message(self, handler: Callable[[XianyuMessage], Awaitable[None]]):
        """注册消息处理器"""
        self._message_handler = handler

    def on_state_change(self, handler: Callable[[ConnectionState], Awaitable[None]]):
        """注册状态变化处理器"""
        self._state_change_handler = handler

    async def _set_state(self, new_state: ConnectionState):
        """切换连接状态"""
        old_state = self.state
        self.state = new_state
        logger.info(f"[{self.account_id}] 连接状态: {old_state.value} -> {new_state.value}")
        if self._state_change_handler:
            try:
                await self._state_change_handler(new_state)
            except Exception as e:
                logger.error(f"状态变化回调异常: {e}")

    def _generate_sign(self, data: str, timestamp: str) -> str:
        """生成闲鱼 API 签名

        参考 xianyu-auto-reply-fix 的签名算法：
        1. 从 Cookie 的 _m_h5_tk 提取 token
        2. 拼接 token + timestamp + app_key + data
        3. MD5 签名

        注意：闲鱼可能更新签名算法，需要持续维护
        """
        h5_tk = self.cookies.get("_m_h5_tk", "")
        # _m_h5_tk 格式: token_timestamp
        token = h5_tk.split("_")[0] if "_" in h5_tk else h5_tk

        app_key = "23456789"  # 闲鱼 H5 appKey
        sign_str = f"{token}&{timestamp}&{app_key}&{data}"
        return hashlib.md5(sign_str.encode()).hexdigest()

    def _build_ws_headers(self) -> dict:
        """构建 WebSocket 连接 headers"""
        cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        return {
            "Host": "wss-goofish.dingtalk.com",
            "Connection": "Upgrade",
            "Upgrade": "websocket",
            "Sec-WebSocket-Version": "13",
            "Cookie": cookie_str,
            "User-Agent": self.cookies.get("User-Agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36"),
        }

    async def connect(self):
        """建立 WebSocket 连接"""
        if self.state == ConnectionState.CONNECTED:
            logger.warning(f"[{self.account_id}] 已连接，跳过")
            return

        await self._set_state(ConnectionState.CONNECTING)

        try:
            headers = self._build_ws_headers()

            self._ws = await websockets.connect(
                XIANYU_WS_URL,
                additional_headers=headers,
                ping_interval=HEARTBEAT_INTERVAL,
                ping_timeout=HEARTBEAT_TIMEOUT,
                close_timeout=10,
            )

            await self._set_state(ConnectionState.CONNECTED)
            self._reconnect_count = 0

            # 启动后台任务
            self._listen_task = asyncio.create_task(self._listen_loop())
            self._token_refresh_task = asyncio.create_task(self._token_refresh_loop())

            logger.info(f"[{self.account_id}] WebSocket 已连接")

        except Exception as e:
            await self._set_state(ConnectionState.FAILED)
            logger.error(f"[{self.account_id}] 连接失败: {e}")
            await self._schedule_reconnect()

    async def disconnect(self):
        """主动断开连接"""
        await self._set_state(ConnectionState.CLOSED)
        await self._cancel_tasks()

        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def _listen_loop(self):
        """消息监听循环"""
        try:
            async for raw_msg in self._ws:
                try:
                    message = self._parse_message(raw_msg)
                    if message and self._message_handler:
                        await self._message_handler(message)
                except Exception as e:
                    logger.error(f"[{self.account_id}] 消息处理异常: {e}")

        except websockets.ConnectionClosed:
            logger.warning(f"[{self.account_id}] 连接已关闭")
            if self.state != ConnectionState.CLOSED:
                await self._set_state(ConnectionState.DISCONNECTED)
                await self._schedule_reconnect()

        except Exception as e:
            logger.error(f"[{self.account_id}] 监听循环异常: {e}")
            if self.state != ConnectionState.CLOSED:
                await self._set_state(ConnectionState.FAILED)
                await self._schedule_reconnect()

    def _parse_message(self, raw: str | bytes) -> Optional[XianyuMessage]:
        """解析原始消息

        闲鱼消息格式：
        - 文本消息：JSON 格式
        - Protobuf 消息：二进制格式（需 blackboxprotobuf 解码）

        此处实现基础 JSON 解析，Protobuf 解析需参考对方项目的解码逻辑
        """
        try:
            if isinstance(raw, bytes):
                # 尝试 JSON 解码
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    # Protobuf 格式，需要 blackboxprotobuf 解码
                    # from blackboxprotobuf import decode_message
                    # data, _ = decode_message(raw)
                    logger.debug(f"[{self.account_id}] 收到 Protobuf 消息（暂不解码）")
                    return None
            else:
                data = json.loads(raw)

            # 解析消息字段
            return XianyuMessage(
                msg_id=str(data.get("msgId", data.get("msg_id", ""))),
                session_id=str(data.get("sessionId", data.get("session_id", ""))),
                sender_id=str(data.get("senderUserId", data.get("sender_id", ""))),
                sender_name=data.get("senderNick", data.get("sender_name", "")),
                receiver_id=str(data.get("receiverUserId", data.get("receiver_id", ""))),
                content=data.get("text", data.get("content", "")),
                msg_type=data.get("msgType", data.get("msg_type", "text")),
                item_id=str(data.get("itemId", data.get("item_id", ""))),
                direction="in",
                timestamp=time.time(),
                raw=data,
            )

        except Exception as e:
            logger.debug(f"[{self.account_id}] 消息解析失败: {e}")
            return None

    async def _token_refresh_loop(self):
        """Token 定时刷新循环"""
        while self.state == ConnectionState.CONNECTED:
            try:
                await asyncio.sleep(TOKEN_REFRESH_INTERVAL)
                if self.state != ConnectionState.CONNECTED:
                    break
                await self._refresh_token()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[{self.account_id}] Token 刷新异常: {e}")

    async def _refresh_token(self):
        """刷新 Token"""
        try:
            import httpx
            async with httpx.AsyncClient(cookies=self.cookies, timeout=10) as client:
                # 调用闲鱼 API 保活 + 刷新 token
                resp = await client.get(
                    "https://h5api.m.goofish.com/h5/mtop.taobao.idlemtopshop.loginuser.get/1.0/",
                    params={"t": str(int(time.time() * 1000))},
                )
                if resp.status_code == 200:
                    # 从响应中提取新的 _m_h5_tk
                    new_token = resp.cookies.get("_m_h5_tk", "")
                    if new_token:
                        self.cookies["_m_h5_tk"] = new_token
                        logger.info(f"[{self.account_id}] Token 已刷新")
                else:
                    logger.warning(f"[{self.account_id}] Token 刷新响应: {resp.status_code}")

        except Exception as e:
            logger.error(f"[{self.account_id}] Token 刷新失败: {e}")

    async def _schedule_reconnect(self):
        """调度重连（指数退避）"""
        if self._reconnect_count >= self._max_reconnect:
            await self._set_state(ConnectionState.FAILED)
            logger.error(f"[{self.account_id}] 重连次数耗尽，转为 FAILED 状态")
            return

        self._reconnect_count += 1
        delay = min(
            self._reconnect_base_delay * (2 ** (self._reconnect_count - 1)) + __import__("random").uniform(0, 5),
            300,  # 最大 5 分钟
        )

        logger.info(
            f"[{self.account_id}] {delay:.0f}s 后重连 "
            f"({self._reconnect_count}/{self._max_reconnect})"
        )

        await self._set_state(ConnectionState.RECONNECTING)
        await asyncio.sleep(delay)

        if self.state == ConnectionState.RECONNECTING:
            await self.connect()

    async def _cancel_tasks(self):
        """取消所有后台任务"""
        for task in [self._heartbeat_task, self._token_refresh_task, self._listen_task]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass


class XianyuWebSocketManager:
    """多账号 WebSocket 管理器"""

    def __init__(self):
        self._clients: dict[str, XianyuWebSocketClient] = {}

    async def start_account(self, account_id: str, cookies: dict):
        """启动指定账号的 WebSocket 监听"""
        if account_id in self._clients:
            await self.stop_account(account_id)

        client = XianyuWebSocketClient(account_id, cookies)
        self._clients[account_id] = client
        await client.connect()
        logger.info(f"[{account_id}] WebSocket 监听已启动")

    async def stop_account(self, account_id: str):
        """停止指定账号的 WebSocket 监听"""
        client = self._clients.pop(account_id, None)
        if client:
            await client.disconnect()
            logger.info(f"[{account_id}] WebSocket 监听已停止")

    async def stop_all(self):
        """停止所有账号"""
        for account_id in list(self._clients.keys()):
            await self.stop_account(account_id)

    def get_client(self, account_id: str) -> Optional[XianyuWebSocketClient]:
        """获取指定账号的客户端"""
        return self._clients.get(account_id)

    @property
    def active_accounts(self) -> list[str]:
        return list(self._clients.keys())


# 全局单例
_ws_manager: Optional[XianyuWebSocketManager] = None


def get_ws_manager() -> XianyuWebSocketManager:
    global _ws_manager
    if _ws_manager is None:
        _ws_manager = XianyuWebSocketManager()
    return _ws_manager
