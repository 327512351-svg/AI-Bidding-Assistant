from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """
    全局配置：
    - 默认从项目根目录下的 `.env` 加载（本仓库提供 `env.example` 作为模板）
    - 可被真实环境变量覆盖
    """

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- App ----
    app_env: str = Field(default="dev", validation_alias="APP_ENV")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    # ---- OpenAI ----
    openai_api_key: Optional[SecretStr] = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5.2", validation_alias="OPENAI_MODEL")
    openai_base_url: str = Field(default="https://api.openai.com/v1", validation_alias="OPENAI_BASE_URL")

    # ---- LLM Provider (OpenAI-compatible) ----
    llm_provider: str = Field(default="deepseek", validation_alias="LLM_PROVIDER")

    # ---- DeepSeek (OpenAI-compatible API) ----
    deepseek_api_key: Optional[SecretStr] = Field(default=None, validation_alias="DEEPSEEK_API_KEY")
    deepseek_model: str = Field(default="deepseek-chat", validation_alias="DEEPSEEK_MODEL")
    deepseek_base_url: str = Field(default="https://api.deepseek.com/v1", validation_alias="DEEPSEEK_BASE_URL")

    # ---- Storage ----
    vector_db_dir: Path = Field(default=BASE_DIR / "data" / "vector_db", validation_alias="VECTOR_DB_DIR")

    # ---- Embeddings ----
    embeddings_model: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        validation_alias="EMBEDDINGS_MODEL",
    )

    # ---- Chunking / Retrieval ----
    chunk_size: int = Field(default=1200, validation_alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=150, validation_alias="CHUNK_OVERLAP")
    top_k_retrieval: int = Field(default=5, validation_alias="TOP_K_RETRIEVAL")

    # ---- Metrics / thresholds ----
    target_prepare_days: int = 2
    target_automation_rate: float = 0.60
    target_consistency_rate: float = 0.90
    target_win_rate_uplift_min: float = 0.10
    target_win_rate_uplift_max: float = 0.20

    def ensure_dirs(self) -> None:
        self.vector_db_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()


