from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置，密钥只走环境变量 / .env，不写死。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "万象叙事"
    env: str = "dev"
    api_prefix: str = "/api/v1"
    log_json: bool = False
    log_level: str = "INFO"

    # 默认本地轻量模式：SQLite；生产改为 mysql+aiomysql
    database_url: str = "sqlite+aiosqlite:///./data/narratives.db"

    jwt_secret: str = "dev-only-secret-please-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 120
    refresh_token_days: int = 7

    # 模型推理：默认接云端 Qwen（DashScope OpenAI 兼容模式）
    # 本地 Ollama 14B 硬件不支持，统一走云端；未配置 API Key 时自动降级为 Fake 模型
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    # 同时接受 LLM_API_KEY 与 DASHSCOPE_API_KEY（OpenAI 兼容端点的 Key）
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "DASHSCOPE_API_KEY"),
    )
    llm_model: str = "qwen-plus"
    llm_timeout_seconds: int = 30
    llm_temperature: float = 0.8
    llm_max_retries: int = 2

    max_rounds_default: int = 50
    # 单轮最多登场角色数
    max_chars_per_round: int = 3
    # 测试/本地冒烟时同步执行轮次任务（不启用后台任务）
    run_tasks_inline: bool = False

    # ---- RAG / 世界知识库（M2）----
    upload_dir: str = "data/uploads"
    max_upload_mb: int = 20
    allowed_extensions: list[str] = ["txt", "md", "pdf", "docx"]
    embedding_mode: str = "auto"  # auto | hash | cloud
    embedding_model: str = "text-embedding-v3"
    embedding_dim: int = 256
    qdrant_url: str | None = None
    qdrant_collection: str = "world_chunks"
    rerank_url: str | None = None
    rag_world_top_k: int = 5
    rag_memory_top_k: int = 3
    rag_history_top_k: int = 3
    chunk_min_tokens: int = 200
    chunk_max_tokens: int = 500
    chunk_overlap_ratio: float = 0.2
    short_term_rounds: int = 20

    # ---- M5 记忆摘要 / 导出 ----
    export_dir: str = "data/exports"
    summary_interval: int = 10
    summary_window: int = 10
    decay_lambda: float = 0.05

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
