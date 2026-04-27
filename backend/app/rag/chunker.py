"""Token-aware text chunker with configurable size and overlap."""
from dataclasses import dataclass

import tiktoken

from app.config import get_settings

settings = get_settings()


@dataclass
class Chunk:
    content: str
    token_count: int
    chunk_index: int


def _get_encoder() -> tiktoken.Encoding:
    # cl100k_base covers gpt-4 and text-embedding-3-* models
    return tiktoken.get_encoding("cl100k_base")


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[Chunk]:
    """
    Split `text` into overlapping token windows.

    Returns an ordered list of Chunk objects.  Empty or whitespace-only
    text produces an empty list rather than an empty chunk.
    """
    text = text.strip()
    if not text:
        return []

    enc = _get_encoder()
    chunk_size = chunk_size or settings.CHUNK_SIZE
    overlap = overlap or settings.CHUNK_OVERLAP

    token_ids = enc.encode(text)
    total = len(token_ids)

    if total == 0:
        return []

    chunks: list[Chunk] = []
    start = 0
    idx = 0

    while start < total:
        end = min(start + chunk_size, total)
        window_ids = token_ids[start:end]
        content = enc.decode(window_ids)
        chunks.append(Chunk(content=content, token_count=len(window_ids), chunk_index=idx))
        idx += 1
        if end == total:
            break
        start = end - overlap

    return chunks
