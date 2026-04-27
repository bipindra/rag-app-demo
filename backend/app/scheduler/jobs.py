"""
APScheduler job definitions.

Re-enqueues documents that have been stuck in PENDING or FAILED state for
longer than STALE_MINUTES, but only if no active (pending/running) ingest
job already exists for them.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import select

from app.db.models import Document, DocumentStatus, Job, JobStatus
from app.db.session import AsyncSessionLocal

log = structlog.get_logger(__name__)

# Only treat a document as "stale" if it has been stuck for at least this long.
# This prevents the scheduler from immediately re-enqueuing freshly uploaded files.
STALE_MINUTES = 10


async def _enqueue_stale_documents(queue) -> None:
    stale_cutoff = datetime.now(UTC) - timedelta(minutes=STALE_MINUTES)

    async with AsyncSessionLocal() as session:
        # Fetch stale documents
        stale_docs = (
            await session.execute(
                select(Document).where(
                    Document.status.in_([DocumentStatus.PENDING, DocumentStatus.FAILED]),
                    Document.updated_at < stale_cutoff,
                )
            )
        ).scalars().all()

        if not stale_docs:
            return

        # Find document IDs that already have a pending or running job
        active_jobs = (
            await session.execute(
                select(Job).where(
                    Job.job_type == "rag.ingest",
                    Job.status.in_([JobStatus.PENDING, JobStatus.RUNNING]),
                )
            )
        ).scalars().all()

        busy_doc_ids: set[int] = set()
        for j in active_jobs:
            if j.payload and (doc_id := j.payload.get("document_id")):
                busy_doc_ids.add(int(doc_id))

        enqueued = 0
        for doc in stale_docs:
            if doc.id in busy_doc_ids:
                log.debug("scheduler_skip_busy", document_id=doc.id)
                continue

            job = Job(
                job_type="rag.ingest",
                status=JobStatus.PENDING,
                payload={"document_id": doc.id, "triggered_by": "scheduler"},
            )
            session.add(job)
            await session.flush()
            await session.refresh(job)
            await queue.enqueue("rag.ingest", {"job_id": job.id, "document_id": doc.id})
            enqueued += 1
            log.info("scheduler_enqueued_ingest", document_id=doc.id, job_id=job.id)

        if enqueued:
            await session.commit()


def scheduled_reindex(queue) -> None:
    """Sync APScheduler wrapper — runs the async coroutine on the running event loop."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(_enqueue_stale_documents(queue))
        else:
            loop.run_until_complete(_enqueue_stale_documents(queue))
    except Exception as exc:
        log.error("scheduler_reindex_error", error=str(exc))
