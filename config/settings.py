"""全局配置管理 - Pydantic Settings"""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).parent.parent


class AppSettings(BaseSettings):
    """应用配置，从 .env 自动加载"""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 系统
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    secret_key: str = "dev-secret-key"

    # 数据库
    database_url: str = "sqlite+aiosqlite:///./data/xianyu.db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LLM - OpenAI
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model_gpt4o: str = "gpt-4o"
    openai_model_mini: str = "gpt-4o-mini"

    # LLM - Anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"

    # 默认LLM
    default_llm_provider: str = "openai"

    # mem0
    mem0_api_key: str = ""
    mem0_local_mode: bool = True
    mem0_vector_store_url: str = ""

    # OCR
    paddle_device: str = "cpu"

    # 物流
    kuaidi100_customer_id: str = ""
    kuaidi100_api_key: str = ""
    kuaidi100_secret: str = ""

    # 通知
    wecom_webhook_url: str = ""
    dingtalk_webhook_url: str = ""
    notify_enabled: bool = True

    # 代理
    proxy_api_url: str = ""
    proxy_api_key: str = ""

    # 闲鱼
    xianyu_daily_publish_limit: int = 20
    xianyu_operation_delay_min: float = 2.0
    xianyu_operation_delay_max: float = 8.0
    xianyu_message_poll_interval: int = 30
    xianyu_message_poll_active: int = 5

    # 采集
    sourcing_daily_limit: int = 100
    sourcing_delay_min: float = 3.0
    sourcing_delay_max: float = 10.0

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    @property
    def data_dir(self) -> Path:
        return PROJECT_ROOT / "data"

    @property
    def cookies_dir(self) -> Path:
        return PROJECT_ROOT / "data" / "cookies"

    @property
    def images_dir(self) -> Path:
        return PROJECT_ROOT / "data" / "images"


@lru_cache
def get_settings() -> AppSettings:
    """获取全局配置实例（单例）"""
    return AppSettings()
