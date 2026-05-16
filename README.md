# 闲鱼AI自动运营系统

> 全链路自动化运营：采集 → AI分析 → 文案生成 → 自动发布 → 智能客服 → 自动履约 → 利润统计

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    UI (Web Dashboard)                    │
│  商品管理 │ 订单看板 │ 利润报表 │ 店铺管理 │ Agent监控   │
└─────────────────────────┬───────────────────────────────┘
                          │ REST + WebSocket
┌─────────────────────────▼───────────────────────────────┐
│                   API (FastAPI)                          │
│  /products  /orders  /accounts  /tasks  /agents  /ws    │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│              Workflows (LangGraph)                       │
│  采集 → 发布 → 客服 → 履约 → 财务                        │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│              Agents (Multi-Agent)                        │
│  Sourcing │ Content │ Publishing │ Customer │ Fulfill   │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│              Services (Browser/Llm/Memory)               │
│  Playwright + 反检测 │ mem0记忆 │ Redis队列 │ 通知服务   │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│              Infrastructure                              │
│  SQLite/PostgreSQL │ Redis │ Loguru │ PaddleOCR          │
└─────────────────────────────────────────────────────────┘
```

## 快速开始

### 1. 环境准备

```bash
# Python 3.11+
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -e ".[dev]"

# 安装 Playwright 浏览器
playwright install chromium

# Redis (Docker)
docker run -d -p 6379:6379 redis:7-alpine
```

### 2. 配置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env，填入你的 API Key
# - OPEN_API_KEY (必须)
# - ANTHROPIC_API_KEY (可选，用于客服Agent)
# - MEM0_API_KEY (可选，不填使用本地模式)
```

### 3. 初始化数据库

```bash
python scripts/init_db.py
```

### 4. 启动系统

```bash
python main.py
```

访问 http://localhost:8000/docs 查看 API 文档

### 5. 使用流程

```bash
# 1. 创建闲鱼账号
curl -X POST http://localhost:8000/api/accounts \
  -H "Content-Type: application/json" \
  -d '{"name": "我的闲鱼号", "platform": "xianyu"}'

# 2. 触发扫码登录
curl -X POST http://localhost:8000/api/accounts/{account_id}/login

# 3. 创建商品（或触发自动采集）
curl -X POST http://localhost:8000/api/products \
  -H "Content-Type: application/json" \
  -d '{"source_type": "pdd", "title": "某商品", "source_price": 29.9}'

# 4. 触发AI发布
curl -X POST http://localhost:8000/api/tasks/publish \
  -H "Content-Type: application/json" \
  -d '{"product_id": "xxx", "account_id": "xxx"}'

# 5. AI生成内容（测试用）
curl -X POST http://localhost:8000/api/agents/content/generate \
  -H "Content-Type: application/json" \
  -d '{"title": "蓝牙耳机", "source_price": 29.9}'
```

## 项目结构

```
xianyu-ai-operator/
├── main.py                  # FastAPI 入口 + APScheduler
├── pyproject.toml           # 项目配置
├── .env.example             # 环境变量模板
├── config/
│   ├── settings.py          # Pydantic 全局配置
│   └── prompts/             # LLM Prompt 模板
├── src/
│   ├── agents/              # 7个 AI Agent
│   │   ├── base.py          # Agent 基类
│   │   ├── sourcing_agent.py    # 采集评分
│   │   ├── content_agent.py     # 文案生成
│   │   ├── publishing_agent.py  # 自动发布
│   │   ├── customer_agent.py    # 智能客服
│   │   ├── fulfillment_agent.py # 履约处理
│   │   ├── finance_agent.py     # 利润计算
│   │   └── image_agent.py       # 图片处理
│   ├── workflows/           # LangGraph 工作流
│   │   ├── state.py             # State 定义
│   │   ├── publishing_wf.py     # 发布工作流
│   │   ├── customer_wf.py       # 客服工作流
│   │   ├── fulfillment_wf.py    # 履约工作流
│   │   └── orchestrator.py      # 编排器
│   ├── services/            # 业务服务层
│   │   ├── browser_svc.py       # Playwright 浏览器管理
│   │   ├── anti_detect_svc.py   # 反检测行为模拟
│   │   ├── session_manager.py   # 多账号会话管理
│   │   ├── proxy_pool.py        # 代理IP池
│   │   ├── content_svc.py       # LLM内容生成
│   │   ├── memory_svc.py        # mem0 记忆
│   │   ├── image_svc.py         # 图片处理
│   │   ├── order_svc.py         # 订单服务
│   │   ├── logistics_svc.py     # 物流查询
│   │   ├── notify_svc.py        # 消息通知
│   │   ├── source_pdd.py        # 拼多多适配器
│   │   └── source_1688.py       # 1688适配器
│   ├── browser/             # 浏览器自动化底层
│   │   ├── controller.py        # @action 装饰器
│   │   ├── stealth.py           # 反检测注入
│   │   ├── fingerprint.py       # 指纹生成
│   │   └── actions/             # 具体操作
│   │       ├── auth.py              # 登录
│   │       ├── publish.py           # 发布
│   │       └── message.py           # 消息
│   ├── database/            # 数据层
│   │   ├── engine.py            # SQLAlchemy 引擎
│   │   ├── models.py            # 14 张 ORM 模型
│   │   ├── repositories.py      # Repository 模式
│   │   └── redis_client.py      # Redis 封装
│   ├── api/                 # FastAPI 路由
│   │   ├── products.py          # 商品 CRUD
│   │   ├── orders.py            # 订单管理
│   │   ├── stores.py            # 账号管理
│   │   ├── tasks.py             # 任务调度
│   │   ├── agents.py            # Agent 控制
│   │   └── ws.py                # WebSocket
│   ├── tasks/               # 定时任务
│   └── utils/               # 工具函数
├── data/                    # 运行时数据
│   ├── images/              # 商品图片
│   ├── cookies/             # 登录态存储
│   ├── exports/             # 导出文件
│   └── logs/                # 日志文件
├── scripts/                 # 运维脚本
├── tests/                   # 测试用例
└── docs/                    # 文档
```

## 技术栈

| 技术 | 用途 | 替代方案 |
|------|------|----------|
| FastAPI | Web框架 + API | Flask/Django |
| Playwright | 浏览器自动化 | Selenium |
| LangChain/LangGraph | 多Agent编排 | AutoGen/CrewAI |
| mem0 | Agent长期记忆 | 向量数据库自建 |
| Redis | 任务队列 + 缓存 | RabbitMQ |
| SQLite/PostgreSQL | 数据存储 | MySQL |
| PaddleOCR | 图片文字识别 | Tesseract |
| APScheduler | 定时任务 | Celery |

## 核心功能模块

### 第一阶段：浏览器自动控制
- Playwright 浏览器管理（Context 隔离、多账号）
- 三层反检测（指纹 + 行为 + 节拍）
- 闲鱼扫码登录 + Cookie 持久化
- 商品发布自动化（标题、图片、描述、价格、分类）

### 第二阶段：AI 文案生成
- 基于 LangChain 的 Prompt 链
- 标题生成（口语化、SEO优化）
- 详情文案生成（200-500字）
- 标签/关键词推荐

### 第三阶段：AI 客服自动回复
- 消息意图识别（咨询/议价/售后/成交）
- 情感分析
- 智能回复生成
- 议价策略（价格底线保护）
- 转人工机制

### 第四阶段：自动代拍与发货
- 拼多多/1688 自动下单
- 物流单号获取与同步
- 买家通知

### 第五阶段：利润统计与爆品分析
- 单笔利润自动计算
- 日/周/月利润报表
- 爆品热度评分
- 趋势分析（rising/stable/declining）

## 配置项

详见 `.env.example`

## 开发

```bash
# 运行测试
pytest

# 代码检查
ruff check src/

# 类型检查
mypy src/
```

## License

仅供学习研究使用。请遵守各平台规则和相关法律法规。
