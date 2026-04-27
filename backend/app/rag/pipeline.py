"""
Sync RAG pipeline: embed query → retrieve → build prompt → complete.
Shared by the sync chat endpoint and the async chat worker.
"""
from dataclasses import dataclass

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.completion import complete
from app.rag.embedder import embed_query
from app.rag.prompt import build_messages
from app.rag.retriever import RetrievedChunk, retrieve

log = structlog.get_logger(__name__)


@dataclass
class ChatResult:
    answer: str
    citations: list[dict]


async def run_rag_chat(
    query: str,
    session: AsyncSession,
    source_ids: list[int] | None = None,
) -> ChatResult:
    """Execute the full RAG pipeline and return the answer with citations."""
    log.info("rag_chat_start", query_len=len(query))

    # 1. Embed the query
    query_vec = await embed_query(query)

    # 2. Retrieve relevant chunks
    chunks: list[RetrievedChunk] = await retrieve(query_vec, session, source_ids=source_ids)
    log.debug("rag_retrieved", count=len(chunks))

    # 3. Build prompt messages
    messages = build_messages(query, chunks)

    # 4. Get completion
    answer = await complete(messages)

    # 5. Build citations from retrieved chunks
    citations = [
        {
            "chunk_id": c.chunk_id,
            "document_id": c.document_id,
            "filename": c.filename,
            "score": round(c.score, 4),
            "snippet": c.content[:200],
        }
        for c in chunks
    ]

    log.info("rag_chat_done", answer_len=len(answer), citations=len(citations))
    return ChatResult(answer=answer, citations=citations)
