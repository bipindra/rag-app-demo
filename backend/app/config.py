from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Runtime mode
    MODE: str = "all"
    # all | local: API + scheduler + all workers (in-memory, for dev)
    # web:          API only
    # scheduler:    APScheduler only
    # worker-rag-ingestion | worker-rag-chat | worker-notification | worker-all

    # Queue backend
    QUEUE_BACKEND: Literal["memory", "nats"] = "memory"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://rag:rag@localhost:5432/rag"
    DATABASE_POOL_SIZE: int = 5

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_EMBEDDING_DIM: int = 1536
    OPENAI_CHAT_MODEL: str = "gpt-4o-mini"
    OPENAI_MAX_CONTEXT_TOKENS: int = 6000

    # NATS JetStream
    NATS_URL: str = "nats://localhost:4222"
    NATS_STREAM_NAME: str = "rag"
    NATS_SUBJECTS: list[str] = ["rag.ingest", "rag.chat", "rag.notify"]

    # RAG chunking
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50
    RETRIEVAL_TOP_K: int = 5

    # File storage
    UPLOAD_DIR: str = "uploads"

    # Auth placeholder — set a non-empty value to require X-API-Key header
    API_KEY: str = ""

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    # Observability
    CORRELATION_ID_HEADER: str = "X-Correlation-ID"


@lru_cache
def get_settings() -> Settings:
    return Settings()
