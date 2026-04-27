"""
RAG async chat worker.

Consumes rag.chat jobs.  Payload must contain `job_id`; the job row holds
the query, conversation_id, and optional source_ids.
"""
from __future__ import annotations

from datetime import UTC, datetime

import structlog
from sqlalchemy import select

from app.db.models import Job, JobStatus, Message, MessageRole
from app.db.session import AsyncSessionLocal
from app.rag.pipeline import run_rag_chat

log = structlog.get_logger(__name__)


async def handle_chat(payload: dict) -> None:
    job_id: int | None = payload.get("job_id")
    if job_id is None:
        log.error("chat_worker_missing_job_id", payload=payload)
        return

    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
        if job is None:
            log.error("chat_worker_job_not_found", job_id=job_id)
            return

        job.status = JobStatus.RUNNING
        job.started_at = datetime.now(UTC)
        await session.commit()

        try:
            query: str = job.payload.get("query", "")
            conv_id: int | None = job.payload.get("conversation_id")
            source_ids: list[int] | None = job.payload.get("source_ids")

            result = await run_rag_chat(query, session, source_ids=source_ids)

            # Persist the assistant message
            if conv_id:
                msg = Message(
                    conversation_id=conv_id,
                    role=MessageRole.ASSISTANT,
                    content=result.answer,
                    citations=result.citations,
                    job_id=job_id,
                )
                session.add(msg)

            job.status = JobStatus.COMPLETED
            job.finished_at = datetime.now(UTC)
            job.result = {"answer": result.answer, "citations": result.citations}
            await session.commit()
            log.info("chat_worker_complete", job_id=job_id)

        except Exception as exc:
            log.exception("chat_worker_failed", job_id=job_id, error=str(exc))
            job.status = JobStatus.FAILED
            job.error = str(exc)
            job.finished_at = datetime.now(UTC)
            await session.commit()
