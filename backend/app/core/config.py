"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Centralized runtime settings for MWI Intelligence Agent."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MWI Intelligence Agent"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = True

    repo_root: Path = DEFAULT_REPO_ROOT
    dataset_dir: Path = Field(default_factory=lambda: DEFAULT_REPO_ROOT / "mwi_dataset")
    storage_dir: Path = Field(default_factory=lambda: DEFAULT_REPO_ROOT / "backend" / "data")

    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 900
    chunk_overlap: int = 150

    llm_provider: str = "none"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.1

    sql_max_rows: int = 100
    sql_timeout_seconds: float = 5.0

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def sqlite_db_path(self) -> Path:
        """Path to the read-only enterprise SQLite database."""
        return self.dataset_dir / "database" / "mwi_enterprise.db"

    @property
    def ingestion_db_path(self) -> Path:
        """Path to the internal metadata, FTS5, and telemetry SQLite store."""
        return self.storage_dir / "ingestion_store.db"

    @property
    def faiss_index_dir(self) -> Path:
        """Directory storing persisted FAISS index and vector mappings."""
        return self.storage_dir / "faiss_index"

    @property
    def cors_origin_list(self) -> List[str]:
        """Parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def llm_configured(self) -> bool:
        """True when an external or local LLM provider is configured."""
        provider = self.llm_provider.strip().lower()
        if provider in ("", "none"):
            return False
        if provider == "ollama":
            return bool(self.llm_model)
        return bool(self.llm_api_key and self.llm_model)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
