"""Central application configuration, loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Loads from process env first; falls back to a local .env if present.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    grok_api_key: str = "xai-placeholder"
    grok_base_url: str = "https://api.x.ai/v1"
    database_url: str = "postgresql://epc:epc@postgres:5432/epcdb"
    redis_url: str = "redis://redis:6379/0"

    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 500
    chunk_overlap: int = 100
    max_retrieval_chunks: int = 8

    # Local volume where uploaded documents are stored:
    #   {uploads_dir}/{project_id}/{filename}
    uploads_dir: str = "/app/uploads"

    grok_model: str = "grok-4"
    max_tokens: int = 2048

    # CORS origins allowed to call the API
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def async_database_url(self) -> str:
        """asyncpg driver URL for the FastAPI app."""
        return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    @property
    def sync_database_url(self) -> str:
        """psycopg2 driver URL for Alembic migrations."""
        return self.database_url.replace("postgresql://", "postgresql+psycopg2://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
