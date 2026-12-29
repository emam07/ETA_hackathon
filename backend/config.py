"""Central application configuration, loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# NVIDIA AI Foundry (build.nvidia.com) free-tier OpenAI-compatible endpoint.
# The OpenAI SDK works against this unchanged — only base_url + key differ.
_DEFAULT_LLM_BASE_URL = "https://integrate.api.nvidia.com/v1"
_DEFAULT_LLM_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"


class Settings(BaseSettings):
    # Loads from process env first; falls back to a local .env if present.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM provider (any OpenAI-compatible endpoint). Defaults to the
    # NVIDIA free tier with Nemotron 3.5 Lightning 30B. To use
    # xAI Grok instead: LLM_BASE_URL=https://api.x.ai/v1, LLM_MODEL=grok-4,
    # LLM_API_KEY=xai-... To use OpenAI, Ollama, vLLM, etc. — adjust likewise.
    llm_api_key: str = ""
    llm_base_url: str = _DEFAULT_LLM_BASE_URL
    llm_model: str = _DEFAULT_LLM_MODEL
    max_tokens: int = 2048

    # --- Legacy Grok env vars (spec §10.1) kept as fallback aliases: if
    # LLM_API_KEY is unset but GROK_API_KEY is set, the effective LLM points at
    # Grok. This keeps an existing Grok-only .env working without edits.
    grok_api_key: str = ""
    grok_base_url: str = "https://api.x.ai/v1"
    grok_model: str = "grok-4"

    database_url: str = "postgresql://epc:epc@postgres:5432/epcdb"
    redis_url: str = "redis://redis:6379/0"

    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 500
    chunk_overlap: int = 100
    max_retrieval_chunks: int = 8

    # Shared-secret login for this single-user demo deployment. Keep the
    # secret in .env and never expose it through Vite's public environment.
    api_auth_secret: str = ""
    api_auth_cookie_secure: bool = False

    # Local volume where uploaded documents are stored:
    #   {uploads_dir}/{project_id}/{filename}
    uploads_dir: str = "/app/uploads"

    # CORS origins allowed to call the API
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def effective_llm_api_key(self) -> str:
        """The API key actually used: LLM_API_KEY wins, else legacy GROK_API_KEY."""
        return self.llm_api_key or self.grok_api_key or ""

    @property
    def effective_llm_base_url(self) -> str:
        """Base URL matching whichever key is in effect."""
        if self.llm_api_key:
            return self.llm_base_url
        if self.grok_api_key:
            return self.grok_base_url
        return self.llm_base_url

    @property
    def effective_llm_model(self) -> str:
        """Model id matching whichever key is in effect."""
        if self.llm_api_key:
            return self.llm_model
        if self.grok_api_key:
            return self.grok_model
        return self.llm_model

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
