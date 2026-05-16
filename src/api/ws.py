"""WebSocket 实时推送"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

router = APIRouter()

# 活跃的 WebSocket 连接
_active_connections: list[WebSocket] = []


@router.websocket("/ws/realtime")
async def realtime_updates(ws: WebSocket):
    """WebSocket 实时推送：新订单、消息、任务状态"""
    await ws.accept()
    _active_connections.append(ws)
    logger.info(f"WebSocket 已连接，当前连接数: {len(_active_connections)}")

    try:
        while True:
            # 接收客户端心跳
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        _active_connections.remove(ws)
        logger.info(f"WebSocket 已断开，当前连接数: {len(_active_connections)}")


async def broadcast(event_type: str, data: dict):
    """向所有连接广播消息"""
    import json
    message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)

    disconnected = []
    for ws in _active_connections:
        try:
            await ws.send_text(message)
        except Exception:
            disconnected.append(ws)

    for ws in disconnected:
        _active_connections.remove(ws)
