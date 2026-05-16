"""物流查询服务

支持快递100 API查询物流状态
"""

import httpx
from typing import Optional
from loguru import logger
from config.settings import get_settings

settings = get_settings()


class LogisticsService:
    """物流查询服务"""

    BASE_URL = "https://api.kuaidi100.com"

    async def query(self, carrier: str, tracking_no: str) -> dict:
        """查询物流状态

        Args:
            carrier: 快递公司代码 (如 "sf" = 顺丰, "yt" = 圆通)
            tracking_no: 快递单号

        Returns:
            物流信息 {status, latest_update, tracking_data}
        """
        if not settings.kuaidi100_customer_id:
            logger.warning("快递100 API未配置")
            return {"status": "unknown", "latest_update": "API未配置"}

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/poll",
                    params={
                        "com": carrier,
                        "num": tracking_no,
                        "resultv2": 1,
                        "show": 0,
                        "muti": 1,
                        "customer": settings.kuaidi100_customer_id,
                    },
                )

                if resp.status_code == 200:
                    data = resp.json()
                    status = data.get("status", "0")
                    info_list = data.get("data", [])

                    latest = info_list[0] if info_list else {}

                    return {
                        "status": self._parse_status(status),
                        "latest_update": latest.get("context", ""),
                        "tracking_data": info_list,
                        "carrier": carrier,
                        "tracking_no": tracking_no,
                    }

                return {"status": "query_failed", "latest_update": f"查询失败: {resp.status_code}"}

        except Exception as e:
            logger.error(f"物流查询异常: {e}")
            return {"status": "error", "latest_update": str(e)}

    def _parse_status(self, status: str) -> str:
        """解析快递状态码"""
        mapping = {
            "0": "pending",       # 待查询
            "1": "in_transit",    # 运输中
            "2": "delivered",     # 已签收
            "3": "exception",     # 问题件
            "4": "pending",       # 待取件
            "5": "picked_up",     # 已取件
        }
        return mapping.get(status, "unknown")

    async def get_supported_carriers(self) -> list[dict]:
        """获取支持的快递公司列表"""
        return [
            {"code": "sf", "name": "顺丰速运"},
            {"code": "yt", "name": "圆通速递"},
            {"code": "zt", "name": "中通快递"},
            {"code": "yd", "name": "韵达快递"},
            {"code": "jd", "name": "京东物流"},
            {"code": "ems", "name": "EMS"},
            {"code": "db", "name": "德邦快递"},
            {"code": "jt", "name": "极兔速递"},
            {"code": "pc", "name": "百世快递"},
        ]


# 全局单例
_logistics_svc: Optional[LogisticsService] = None


def get_logistics_service() -> LogisticsService:
    global _logistics_svc
    if _logistics_svc is None:
        _logistics_svc = LogisticsService()
    return _logistics_svc
