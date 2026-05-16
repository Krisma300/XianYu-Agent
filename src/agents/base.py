"""Agent 基类

所有 Agent 的抽象基类，封装 LLM 调用 + 工具注册
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool

from config.settings import get_settings

settings = get_settings()


class BaseAgent(ABC):
    """Agent 基类"""

    def __init__(
        self,
        name: str,
        model_provider: str = "",
        model_name: str = "",
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ):
        self.name = name
        self.temperature = temperature
        self.max_tokens = max_tokens

        # 确定 LLM 提供者
        self.provider = model_provider or settings.default_llm_provider
        self.model_name = model_name or self._default_model()
        self._llm: Optional[BaseChatModel] = None

    def _default_model(self) -> str:
        if self.provider == "anthropic":
            return settings.anthropic_model
        return settings.openai_model_gpt4o

    @property
    def llm(self) -> BaseChatModel:
        """懒加载 LLM 实例"""
        if self._llm is None:
            self._llm = self._create_llm()
        return self._llm

    def _create_llm(self) -> BaseChatModel:
        """创建 LLM 实例"""
        if self.provider == "anthropic":
            return ChatAnthropic(
                model=self.model_name,
                api_key=settings.anthropic_api_key,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=60,
            )
        else:
            return ChatOpenAI(
                model=self.model_name,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=60,
            )

    def get_mini_llm(self) -> BaseChatModel:
        """获取轻量模型（用于批量评分等成本敏感场景）"""
        if self.provider == "anthropic":
            return ChatAnthropic(
                model="claude-haiku-4-5-20251001",
                api_key=settings.anthropic_api_key,
                temperature=0.2,
                max_tokens=1024,
            )
        return ChatOpenAI(
            model=settings.openai_model_mini,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            temperature=0.2,
            max_tokens=1024,
        )

    @abstractmethod
    async def run(self, state: dict) -> dict:
        """运行 Agent（子类实现）"""
        ...
