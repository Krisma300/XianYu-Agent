"""SQLAlchemy ORM 数据模型

对应 xianyu-ai-schema.sql 中的14张表
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime,
    ForeignKey, Index, UniqueConstraint, CheckConstraint, JSON, Enum as SAEnum,
)
from sqlalchemy.orm import relationship
from src.database.engine import Base


def utcnow():
    return datetime.utcnow()


# ============================================================
# 1. 账号表
# ============================================================
class Account(Base):
    __tablename__ = "account"

    id = Column(String(32), primary_key=True)
    name = Column(String(100), nullable=False, comment="账号显示名称")
    platform = Column(String(20), nullable=False, default="xianyu", comment="平台: xianyu")
    phone = Column(String(20), comment="绑定手机号")
    cookies_path = Column(String(500), comment="Cookie文件路径")
    storage_state_path = Column(String(500), comment="Playwright storageState路径")
    proxy_config = Column(JSON, comment="代理配置")
    fingerprint = Column(JSON, comment="浏览器指纹配置")
    status = Column(String(20), nullable=False, default="active",
                    comment="状态: active/paused/banned/expired")
    last_login_at = Column(DateTime, comment="最后登录时间")
    last_active_at = Column(DateTime, comment="最后活跃时间")
    daily_publish_count = Column(Integer, default=0, comment="今日已发布数")
    daily_publish_reset = Column(DateTime, comment="发布计数重置日期")
    notes = Column(Text, comment="备注")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    xianyu_products = relationship("XianyuProduct", back_populates="account")
    orders = relationship("Order", back_populates="account")
    chat_sessions = relationship("ChatSession", back_populates="account")

    __table_args__ = (
        Index("idx_account_status", "status"),
    )


# ============================================================
# 2. 采集商品表
# ============================================================
class Product(Base):
    __tablename__ = "product"

    id = Column(String(32), primary_key=True)
    source_type = Column(String(20), nullable=False, comment="来源: pdd/1688/taobao")
    source_id = Column(String(100), comment="来源平台商品ID")
    source_url = Column(String(1000), comment="来源URL")
    title = Column(String(500), nullable=False, comment="原始标题")
    description = Column(Text, comment="原始描述")
    source_price = Column(Float, nullable=False, comment="来源价格")
    source_images = Column(JSON, comment="来源图片URL列表")
    category = Column(String(100), comment="商品类目")
    specs = Column(JSON, comment="规格参数")
    sales_volume = Column(Integer, comment="销量")
    rating = Column(Float, comment="评分")
    seller_name = Column(String(200), comment="卖家名称")
    ai_score = Column(Float, comment="AI适销评分 0-100")
    ai_analysis = Column(Text, comment="AI分析详情")
    status = Column(String(20), default="sourced",
                    comment="状态: sourced/analyzed/selected/rejected/archived")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    xianyu_products = relationship("XianyuProduct", back_populates="product")

    __table_args__ = (
        UniqueConstraint("source_type", "source_id", name="uq_product_source"),
        Index("idx_product_source_type", "source_type"),
        Index("idx_product_status", "status"),
        Index("idx_product_ai_score", "ai_score"),
    )


# ============================================================
# 3. 闲鱼商品表
# ============================================================
class XianyuProduct(Base):
    __tablename__ = "xianyu_product"

    id = Column(String(32), primary_key=True)
    account_id = Column(String(32), ForeignKey("account.id"), nullable=False)
    product_id = Column(String(32), ForeignKey("product.id"), nullable=False)
    xianyu_item_id = Column(String(100), comment="闲鱼商品ID")

    # AI生成内容
    ai_title = Column(String(100), nullable=False, comment="AI生成标题")
    ai_description = Column(Text, comment="AI生成详情文案")
    ai_tags = Column(JSON, comment="AI生成标签列表")
    ai_images = Column(JSON, comment="处理后图片路径列表")

    # 定价
    selling_price = Column(Float, nullable=False, comment="售价")
    original_price = Column(Float, comment="原价(划线价)")
    shipping_fee = Column(Float, default=0, comment="运费")

    # 分类属性
    category = Column(String(100), comment="闲鱼类目")
    condition_level = Column(String(20), default="全新", comment="新旧程度")
    location = Column(String(200), comment="发货地")

    # 状态
    status = Column(String(20), nullable=False, default="drafting",
                    comment="状态: drafting/publishing/listed/delisted/sold/sold_out/error/archived")
    view_count = Column(Integer, default=0, comment="浏览量")
    fav_count = Column(Integer, default=0, comment="收藏量")
    want_count = Column(Integer, default=0, comment="想要数")

    published_at = Column(DateTime, comment="发布时间")
    delisted_at = Column(DateTime, comment="下架时间")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    account = relationship("Account", back_populates="xianyu_products")
    product = relationship("Product", back_populates="xianyu_products")
    orders = relationship("Order", back_populates="xianyu_product")

    __table_args__ = (
        Index("idx_xp_account", "account_id"),
        Index("idx_xp_product", "product_id"),
        Index("idx_xp_status", "status"),
        Index("idx_xp_account_status", "account_id", "status"),
    )


# ============================================================
# 4. 客户会话表
# ============================================================
class ChatSession(Base):
    __tablename__ = "chat_session"

    id = Column(String(32), primary_key=True)
    account_id = Column(String(32), ForeignKey("account.id"), nullable=False)
    buyer_id = Column(String(100), nullable=False, comment="买家ID")
    buyer_name = Column(String(200), comment="买家昵称")
    buyer_avatar = Column(String(500), comment="买家头像")
    xianyu_product_id = Column(String(32), ForeignKey("xianyu_product.id"), comment="咨询商品")
    status = Column(String(20), default="active",
                    comment="状态: active/closed/archived")
    last_message_at = Column(DateTime, comment="最后消息时间")
    ai_enabled = Column(Boolean, default=True, comment="AI是否接管")
    sentiment = Column(String(20), comment="情感倾向: positive/neutral/negative")
    intent = Column(String(50), comment="最近意图: inquiry/bargain/aftersale/deal/chat")
    tags = Column(JSON, comment="会话标签")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    account = relationship("Account", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session")

    __table_args__ = (
        Index("idx_cs_account", "account_id"),
        Index("idx_cs_buyer", "buyer_id"),
        Index("idx_cs_status", "status"),
        Index("idx_cs_last_msg", "last_message_at"),
    )


# ============================================================
# 5. 聊天消息表
# ============================================================
class ChatMessage(Base):
    __tablename__ = "chat_message"

    id = Column(String(32), primary_key=True)
    session_id = Column(String(32), ForeignKey("chat_session.id"), nullable=False)
    direction = Column(String(10), nullable=False, comment="方向: in/out")
    content = Column(Text, nullable=False, comment="消息内容")
    msg_type = Column(String(20), default="text", comment="类型: text/image/item/card")
    intent_classified = Column(String(50), comment="AI识别意图")
    sentiment_classified = Column(String(20), comment="AI识别情感")
    replied_by = Column(String(20), default="ai", comment="回复方: ai/human")
    ai_model = Column(String(50), comment="使用的AI模型")
    ai_confidence = Column(Float, comment="AI置信度")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)

    # 关系
    session = relationship("ChatSession", back_populates="messages")

    __table_args__ = (
        Index("idx_cm_session", "session_id"),
        Index("idx_cm_created", "created_at"),
    )


# ============================================================
# 6. 订单表
# ============================================================
class Order(Base):
    __tablename__ = "order"

    id = Column(String(32), primary_key=True)
    account_id = Column(String(32), ForeignKey("account.id"), nullable=False)
    xianyu_product_id = Column(String(32), ForeignKey("xianyu_product.id"), nullable=False)
    chat_session_id = Column(String(32), ForeignKey("chat_session.id"), comment="关联会话")
    xianyu_order_id = Column(String(100), comment="闲鱼订单号")

    # 买家信息
    buyer_id = Column(String(100), comment="买家ID")
    buyer_name = Column(String(200), comment="买家昵称")
    buyer_phone = Column(String(20), comment="买家电话")
    buyer_address = Column(Text, comment="收货地址")

    # 价格
    selling_price = Column(Float, nullable=False, comment="成交价")
    shipping_fee = Column(Float, default=0, comment="运费")

    # 状态
    status = Column(String(20), nullable=False, default="pending",
                    comment="状态: pending/paid/purchased/shipping/delivered/completed/refunded/disputed/cancelled")

    # 物流
    logistics_company = Column(String(50), comment="快递公司")
    logistics_no = Column(String(100), comment="快递单号")
    logistics_status = Column(String(50), comment="物流状态")

    # 时间
    paid_at = Column(DateTime, comment="付款时间")
    shipped_at = Column(DateTime, comment="发货时间")
    delivered_at = Column(DateTime, comment="签收时间")
    completed_at = Column(DateTime, comment="完成时间")
    refunded_at = Column(DateTime, comment="退款时间")

    notes = Column(Text, comment="备注")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    account = relationship("Account", back_populates="orders")
    xianyu_product = relationship("XianyuProduct", back_populates="orders")
    proxy_orders = relationship("ProxyOrder", back_populates="order")
    profit = relationship("Profit", back_populates="order", uselist=False)
    shipments = relationship("Shipment", back_populates="order")

    __table_args__ = (
        Index("idx_order_account", "account_id"),
        Index("idx_order_status", "status"),
        Index("idx_order_buyer", "buyer_id"),
        Index("idx_order_created", "created_at"),
        Index("idx_order_account_status", "account_id", "status"),
    )


# ============================================================
# 7. 代拍订单表
# ============================================================
class ProxyOrder(Base):
    __tablename__ = "proxy_order"

    id = Column(String(32), primary_key=True)
    order_id = Column(String(32), ForeignKey("order.id"), nullable=False)
    source_platform = Column(String(20), nullable=False, comment="采购平台: pdd/1688")
    source_product_id = Column(String(100), comment="来源商品ID")
    source_url = Column(String(1000), comment="来源商品URL")
    source_order_id = Column(String(100), comment="来源平台订单号")

    # 采购信息
    quantity = Column(Integer, default=1, comment="数量")
    unit_cost = Column(Float, nullable=False, comment="单价")
    total_cost = Column(Float, nullable=False, comment="总成本")
    shipping_cost = Column(Float, default=0, comment="采购运费")

    # 收货信息(闲鱼买家的地址，用于代拍)
    receiver_name = Column(String(100), comment="收货人")
    receiver_phone = Column(String(20), comment="收货电话")
    receiver_address = Column(Text, comment="收货地址")

    # 状态
    status = Column(String(20), nullable=False, default="pending",
                    comment="状态: pending/ordered/paid/shipping/delivered/completed/failed/refunded")
    retry_count = Column(Integer, default=0, comment="重试次数")
    max_retries = Column(Integer, default=3, comment="最大重试")

    # 物流
    source_logistics_company = Column(String(50), comment="上游快递公司")
    source_logistics_no = Column(String(100), comment="上游快递单号")

    ordered_at = Column(DateTime, comment="下单时间")
    failed_reason = Column(Text, comment="失败原因")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    order = relationship("Order", back_populates="proxy_orders")

    __table_args__ = (
        Index("idx_po_order", "order_id"),
        Index("idx_po_status", "status"),
    )


# ============================================================
# 8. 物流跟踪表
# ============================================================
class Shipment(Base):
    __tablename__ = "shipment"

    id = Column(String(32), primary_key=True)
    order_id = Column(String(32), ForeignKey("order.id"), nullable=False)
    carrier = Column(String(50), nullable=False, comment="快递公司")
    tracking_no = Column(String(100), nullable=False, comment="快递单号")
    status = Column(String(50), default="in_transit",
                    comment="状态: pending/picked_up/in_transit/delivered/exception")
    latest_update = Column(Text, comment="最新物流信息")
    tracking_data = Column(JSON, comment="完整物流轨迹")
    synced_to_xianyu = Column(Boolean, default=False, comment="是否已同步到闲鱼")
    estimated_delivery = Column(DateTime, comment="预计送达")
    delivered_at = Column(DateTime, comment="实际签收时间")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    order = relationship("Order", back_populates="shipments")

    __table_args__ = (
        Index("idx_ship_order", "order_id"),
        Index("idx_ship_tracking", "tracking_no"),
    )


# ============================================================
# 9. 利润记录表
# ============================================================
class Profit(Base):
    __tablename__ = "profit"

    id = Column(String(32), primary_key=True)
    order_id = Column(String(32), ForeignKey("order.id"), nullable=False, unique=True)
    account_id = Column(String(32), ForeignKey("account.id"), nullable=False)

    # 收入
    revenue = Column(Float, nullable=False, comment="售价收入")
    shipping_income = Column(Float, default=0, comment="运费收入")

    # 成本
    product_cost = Column(Float, nullable=False, comment="商品成本")
    shipping_cost = Column(Float, default=0, comment="发货运费")
    platform_fee = Column(Float, default=0, comment="平台手续费")
    packaging_cost = Column(Float, default=0, comment="包装成本")
    other_cost = Column(Float, default=0, comment="其他成本")

    # 利润
    gross_profit = Column(Float, nullable=False, comment="毛利润")
    net_profit = Column(Float, nullable=False, comment="净利润")
    margin_pct = Column(Float, comment="利润率%")

    profit_date = Column(DateTime, nullable=False, comment="利润归属日期")
    notes = Column(Text, comment="备注")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # 关系
    order = relationship("Order", back_populates="profit")

    __table_args__ = (
        Index("idx_profit_account", "account_id"),
        Index("idx_profit_date", "profit_date"),
    )


# ============================================================
# 10. 异步任务表
# ============================================================
class Task(Base):
    __tablename__ = "task"

    id = Column(String(32), primary_key=True)
    task_type = Column(String(50), nullable=False, comment="任务类型: sourcing/publish/reply/order/logistics")
    workflow_name = Column(String(100), comment="工作流名称")
    agent_name = Column(String(50), comment="执行Agent")
    related_type = Column(String(50), comment="关联对象类型")
    related_id = Column(String(32), comment="关联对象ID")
    account_id = Column(String(32), comment="关联账号")

    priority = Column(Integer, default=5, comment="优先级 1-10, 1最高")
    status = Column(String(20), nullable=False, default="pending",
                    comment="状态: pending/running/success/failed/retrying/cancelled")
    progress = Column(Integer, default=0, comment="进度 0-100")

    input_data = Column(JSON, comment="输入数据快照")
    output_data = Column(JSON, comment="输出数据快照")
    error_detail = Column(Text, comment="错误详情")

    retry_count = Column(Integer, default=0, comment="已重试次数")
    max_retries = Column(Integer, default=3, comment="最大重试次数")

    scheduled_at = Column(DateTime, comment="计划执行时间")
    started_at = Column(DateTime, comment="实际开始时间")
    finished_at = Column(DateTime, comment="完成时间")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        Index("idx_task_type", "task_type"),
        Index("idx_task_status", "status"),
        Index("idx_task_priority", "priority"),
        Index("idx_task_related", "related_type", "related_id"),
        Index("idx_task_scheduled", "scheduled_at"),
    )


# ============================================================
# 11. Agent记忆表
# ============================================================
class Memory(Base):
    __tablename__ = "memory"

    id = Column(String(32), primary_key=True)
    namespace = Column(String(100), nullable=False, comment="命名空间: buyer:{id}/product:{id}/global")
    memory_type = Column(String(20), nullable=False, comment="类型: preference/interaction/knowledge/pattern")
    content = Column(Text, nullable=False, comment="记忆内容")
    embedding_id = Column(String(100), comment="mem0向量ID")
    importance = Column(Integer, default=5, comment="重要性 1-10")
    access_count = Column(Integer, default=0, comment="访问次数")
    last_accessed = Column(DateTime, comment="最后访问时间")
    expires_at = Column(DateTime, comment="过期时间")
    metadata_json = Column(JSON, comment="元数据")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        Index("idx_mem_namespace", "namespace"),
        Index("idx_mem_type", "memory_type"),
        Index("idx_mem_importance", "importance"),
    )


# ============================================================
# 12. 爆品分析表
# ============================================================
class Analytics(Base):
    __tablename__ = "analytics"

    id = Column(String(32), primary_key=True)
    account_id = Column(String(32), ForeignKey("account.id"), nullable=False)
    product_id = Column(String(32), ForeignKey("product.id"), nullable=False)
    xianyu_product_id = Column(String(32), ForeignKey("xianyu_product.id"), comment="闲鱼商品ID")

    snapshot_date = Column(DateTime, nullable=False, comment="快照日期")
    view_count = Column(Integer, default=0)
    fav_count = Column(Integer, default=0)
    want_count = Column(Integer, default=0)
    message_count = Column(Integer, default=0, comment="咨询数")
    order_count = Column(Integer, default=0, comment="成交数")

    conversion_rate = Column(Float, comment="转化率%")
    hot_score = Column(Float, comment="综合热度评分")
    trend = Column(String(20), comment="趋势: rising/stable/declining")

    created_at = Column(DateTime, default=utcnow)

    __table_args__ = (
        Index("idx_analytics_account", "account_id"),
        Index("idx_analytics_product", "product_id"),
        Index("idx_analytics_date", "snapshot_date"),
        Index("idx_analytics_hot", "hot_score"),
    )


# ============================================================
# 13. 系统配置表
# ============================================================
class Config(Base):
    __tablename__ = "config"

    id = Column(String(32), primary_key=True)
    scope = Column(String(20), nullable=False, default="global",
                   comment="范围: global/account/module")
    scope_id = Column(String(32), comment="范围ID(账号ID/模块名)")
    key = Column(String(100), nullable=False, comment="配置键")
    value = Column(Text, comment="配置值")
    value_type = Column(String(20), default="string", comment="类型: string/int/float/bool/json")
    encrypted = Column(Boolean, default=False, comment="是否加密存储")
    description = Column(Text, comment="配置说明")
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("scope", "scope_id", "key", name="uq_config_scope_key"),
        Index("idx_config_scope", "scope", "scope_id"),
    )


# ============================================================
# 14. 审计日志表
# ============================================================
class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(String(32), primary_key=True)
    action = Column(String(50), nullable=False, comment="操作: create/update/delete/login/publish/order")
    entity_type = Column(String(50), nullable=False, comment="对象类型")
    entity_id = Column(String(32), comment="对象ID")
    account_id = Column(String(32), comment="关联账号")
    operator = Column(String(20), default="system", comment="操作者: system/ai/manual")
    data_before = Column(JSON, comment="变更前数据")
    data_after = Column(JSON, comment="变更后数据")
    ip_address = Column(String(50), comment="IP地址")
    user_agent = Column(String(500), comment="User-Agent")
    created_at = Column(DateTime, default=utcnow)

    __table_args__ = (
        Index("idx_audit_action", "action"),
        Index("idx_audit_entity", "entity_type", "entity_id"),
        Index("idx_audit_account", "account_id"),
        Index("idx_audit_created", "created_at"),
    )
