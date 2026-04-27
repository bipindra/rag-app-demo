"""pgvector similarity search for RAG retrieval."""
from dataclasses import dataclass

import structlog
from sqlalchemy import literal_column, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Chunk, Document

log = structlog.get_logger(__name__)
settings = get_settings()


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    filename: str
    content: str
    score: float


async def retrieve(
    query_embedding: list[float],
    session: AsyncSession,
    top_k: int | None = None,
    source_ids: list[int] | None = None,
) -> list[RetrievedChunk]:
    """
    Return the top-k chunks by cosine similarity to `query_embedding`.

    pgvector's <=> operator is cosine *distance* (0 = identical, 2 = opposite),
    so score = 1 - distance puts 1.0 at the top.
    """
    k = top_k or settings.RETRIEVAL_TOP_K

    # Render the vector as a pgvector literal: '[0.1,0.2,...]'
    vec_literal = "[" + ",".join(str(v) for v in query_embedding) + "]"

    # literal_column() supports .label(); text() does not in SQLAlchemy 2.x.
    distance_expr = literal_column(
        f"(chunks.embedding <=> '{vec_literal}'::vector)"
    )
    score_expr = literal_column(
        f"1 - (chunks.embedding <=> '{vec_literal}'::vector)"
    ).label("score")

    stmt = (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.content,
            Document.filename,
            score_expr,
        )
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.embedding.is_not(None))
        .order_by(distance_expr)   # ASC: smallest distance = most similar
        .limit(k)
    )

    if source_ids:
        stmt = stmt.where(Document.source_id.in_(source_ids))

    rows = (await session.execute(stmt)).all()
    return [
        RetrievedChunk(
            chunk_id=row.id,
            document_id=row.document_id,
            filename=row.filename,
            content=row.content,
            score=float(row.score),
        )
        for row in rows
    ]
