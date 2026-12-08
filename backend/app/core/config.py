from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置，密钥只走环境变量 / .env，不写死。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "万象叙事"
    env: str = "dev"
    api_prefix: str = "/api/v1"

    # 默认本地轻量模式：SQLite；生产改为 mysql+aiomysql
    database_url: str = "sqlite+aiosqlite:///./data/narratives.db"

    jwt_secret: str = "dev-only-secret-please-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 120
    refresh_token_days: int = 7

    # 模型推理：默认接云端 Qwen（DashScope OpenAI 兼容模式）
    # 本地 Ollama 14B 硬件不支持，统一走云端；未配置 API Key 时自动降级为 Fake 模型
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen-plus"
    llm_timeout_seconds: int = 30
    llm_temperature: float = 0.8
    llm_max_retries: int = 2

    max_rounds_default: int = 50
    # 单轮最多登场角色数
    max_chars_per_round: int = 3
    # 测试/本地冒烟时同步执行轮次任务（不启用后台任务）
    run_tasks_inline: bool = False

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
