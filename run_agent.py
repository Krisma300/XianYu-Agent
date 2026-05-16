"""独立运行单个 Agent 的脚本

用法：
    python run_agent.py --agent sourcing --input '{"title":"测试商品","price":29.9}'
    python run_agent.py --agent customer --input '{"buyer_id":"abc","message":"你好"}'
    python run_agent.py --agent publish --input '{"product_id":"xxx"}' --provider anthropic
"""

import argparse
import asyncio
import json
import sys

from loguru import logger

from src.agents.base import BaseAgent

# Agent 名称 -> 类路径映射
AGENT_REGISTRY: dict[str, str] = {
    "sourcing": "src.agents.sourcing_agent:SourcingAgent",
    "content": "src.agents.content_agent:ContentAgent",
    "image": "src.agents.image_agent:ImageAgent",
    "publish": "src.agents.publishing_agent:PublishingAgent",
    "customer": "src.agents.customer_agent:CustomerAgent",
    "fulfillment": "src.agents.fulfillment_agent:FulfillmentAgent",
    "finance": "src.agents.finance_agent:FinanceAgent",
}


def _import_agent(agent_name: str) -> type[BaseAgent]:
    """动态导入 Agent 类"""
    path = AGENT_REGISTRY.get(agent_name)
    if not path:
        logger.error(f"未知 Agent: {agent_name}，可选: {list(AGENT_REGISTRY.keys())}")
        sys.exit(1)

    module_path, class_name = path.rsplit(":", 1)
    from importlib import import_module
    module = import_module(module_path)
    return getattr(module, class_name)


async def main():
    parser = argparse.ArgumentParser(description="独立运行单个 Agent")
    parser.add_argument(
        "--agent", "-a",
        required=True,
        choices=list(AGENT_REGISTRY.keys()),
        help=f"Agent 名称，可选: {', '.join(AGENT_REGISTRY.keys())}",
    )
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="输入数据（JSON 字符串）",
    )
    parser.add_argument(
        "--provider", "-p",
        default="",
        help="LLM 提供者（openai/anthropic），默认使用配置文件",
    )
    parser.add_argument(
        "--model", "-m",
        default="",
        help="模型名称，覆盖默认模型",
    )
    parser.add_argument(
        "--temperature", "-t",
        type=float,
        default=0.3,
        help="温度参数（0-1），默认 0.3",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="启用详细日志输出",
    )

    args = parser.parse_args()

    # 日志级别
    if args.verbose:
        logger.remove()
        logger.add(sys.stderr, level="DEBUG")
    else:
        logger.remove()
        logger.add(sys.stderr, level="INFO")

    # 解析输入
    try:
        input_data = json.loads(args.input)
    except json.JSONDecodeError as e:
        logger.error(f"输入 JSON 解析失败: {e}")
        sys.exit(1)

    # 实例化 Agent
    agent_cls = _import_agent(args.agent)
    agent = agent_cls(
        name=args.agent,
        model_provider=args.provider,
        model_name=args.model,
        temperature=args.temperature,
    )

    logger.info(f"启动 Agent: {args.agent} provider={agent.provider} model={agent.model_name}")
    logger.debug(f"输入数据: {input_data}")

    # 运行
    try:
        result = await agent.run(input_data)
        logger.info(f"Agent 执行完成")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        logger.error(f"Agent 执行失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
