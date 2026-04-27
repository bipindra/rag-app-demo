"""Chat API — sync and async RAG endpoints."""
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Auth, DbSession, get_queue
from app.db.models import Conversation, Job, JobStatus, Message, MessageRole
from app.db.session import AsyncSessionLocal
from app.rag.pipeline import run_rag_chat

log = structlog.get_logger(__name__)

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    query: str
    conversation_id: int | None = None
    source_ids: list[int] | None = None


class CitationOut(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    score: float
    snippet: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[CitationOut]
    conversation_id: int
    message_id: int


class AsyncChatResponse(BaseModel):
    job_id: int
    message: str = "Job enqueued. Poll /api/jobs/{job_id} for status."


class JobStatusResponse(BaseModel):
    id: int
    job_type: str
    status: str
    result: dict | None
    error: str | None


# ---------------------------------------------------------------------------
# Sync chat
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=ChatResponse)
async def chat_sync(
    req: ChatRequest,
    _auth: Auth,
    db: DbSession,
) -> ChatResponse:
    """Synchronous RAG: embed → retrieve → complete in one request."""
    if not req.query.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="query is empty")

    # Resolve or create conversation
    conv_id = await _resolve_conversation(db, req.conversation_id, req.query)

    # Run pipeline
    result = await run_rag_chat(req.query, db, source_ids=req.source_ids)

    # Persist messages
    user_msg = Message(
        conversation_id=conv_id,
        role=MessageRole.USER,
        content=req.query,
    )
    assistant_msg = Message(
        conversation_id=conv_id,
        role=MessageRole.ASSISTANT,
        content=result.answer,
        citations=result.citations,
    )
    db.add(user_msg)
    db.add(assistant_msg)
    await db.flush()
    await db.refresh(assistant_msg)

    return ChatResponse(
        answer=result.answer,
        citations=[CitationOut(**c) for c in result.citations],
        conversation_id=conv_id,
        message_id=assistant_msg.id,
    )


# ---------------------------------------------------------------------------
# Async chat (enqueue job, poll for result)
# ---------------------------------------------------------------------------

@router.post("/chat/async", response_model=AsyncChatResponse)
async def chat_async(
    req: ChatRequest,
    request: Request,
    _auth: Auth,
    db: DbSession,
) -> AsyncChatResponse:
    """Enqueue a RAG chat job; client polls /api/jobs/{job_id} for the result."""
    if not req.query.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="query is empty")

    conv_id = await _resolve_conversation(db, req.conversation_id, req.query)

    job = Job(
        job_type="rag.chat",
        status=JobStatus.PENDING,
        payload={
            "query": req.query,
            "conversation_id": conv_id,
            "source_ids": req.source_ids,
        },
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)

    queue = get_queue(request)
    await queue.enqueue("rag.chat", {"job_id": job.id})

    return AsyncChatResponse(job_id=job.id)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: int,
    _auth: Auth,
    db: DbSession,
) -> JobStatusResponse:
    from sqlalchemy import select
    row = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobStatusResponse(
        id=row.id,
        job_type=row.job_type,
        status=row.status.value,
        result=row.result,
        error=row.error,
    )


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

@router.get("/conversations", tags=["chat"])
async def list_conversations(_auth: Auth, db: DbSession) -> list[dict]:
    from sqlalchemy import select
    rows = (await db.execute(select(Conversation).order_by(Conversation.created_at.desc()))).scalars().all()
    return [{"id": r.id, "title": r.title, "created_at": r.created_at.isoformat()} for r in rows]


@router.get("/conversations/{conv_id}/messages", tags=["chat"])
async def get_messages(conv_id: int, _auth: Auth, db: DbSession) -> list[dict]:
    from sqlalchemy import select
    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv_id)
            .order_by(Message.created_at)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "role": r.role.value,
            "content": r.content,
            "citations": r.citations,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

async def _resolve_conversation(db: AsyncSession, conv_id: int | None, query: str) -> int:
    if conv_id:
        from sqlalchemy import select
        row = (await db.execute(select(Conversation).where(Conversation.id == conv_id))).scalar_one_or_none()
        if row:
            return row.id
    # Create new conversation with a title derived from the first query
    conv = Conversation(title=query[:80])
    db.add(conv)
    await db.flush()
    await db.refresh(conv)
    return conv.id
