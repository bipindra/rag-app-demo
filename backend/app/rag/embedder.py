"""OpenAI embeddings with batching."""
import asyncio

import structlog
from openai import AsyncOpenAI

from app.config import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


async def embed_texts(texts: list[str], batch_size: int = 100) -> list[list[float]]:
    """
    Embed a list of strings, batching to stay under API limits.
    Returns one embedding vector per input string (same order).
    """
    if not texts:
        return []

    client = _get_client()
    results: list[list[float]] = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = await client.embeddings.create(
            model=settings.OPENAI_EMBEDDING_MODEL,
            input=batch,
        )
        # API returns embeddings in the same order as input
        batch_embeddings = [d.embedding for d in sorted(response.data, key=lambda x: x.index)]
        results.extend(batch_embeddings)
        log.debug("embedded_batch", start=i, count=len(batch))

    return results


async def embed_query(text: str) -> list[float]:
    embeddings = await embed_texts([text])
    return embeddings[0]
