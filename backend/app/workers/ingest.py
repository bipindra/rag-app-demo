"""
RAG ingestion worker.

Consumes rag.ingest jobs.  Payload must contain `job_id` (optional) and/or
`document_id`.

Session strategy: each logical phase uses its own short-lived session so that
a failure in one phase never leaves a different session in an error state.
SQLAlchemy/asyncpg require an explicit rollback before any new SQL on a session
that hit an error; isolating phases into separate sessions is the safest pattern.
"""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Chunk, Document, DocumentStatus, Job, JobStatus
from app.db.session import AsyncSessionLocal
from app.rag.chunker import chunk_text
from app.rag.embedder import embed_texts

log = structlog.get_logger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def handle_ingest(payload: dict) -> None:
    job_id: int | None = payload.get("job_id")
    document_id: int | None = payload.get("document_id")

    # ── Phase 1: mark job RUNNING, resolve document_id ──────────────────────
    document_id = await _mark_running(job_id, document_id)
    if document_id is None:
        log.error("ingest_missing_document_id", payload=payload)
        await _mark_job_failed(job_id, "Missing document_id in payload")
        return

    # ── Phase 2: do the work ─────────────────────────────────────────────────
    try:
        chunks_created = await _process(document_id, job_id)
        log.info("ingest_complete", document_id=document_id, chunks=chunks_created)
    except Exception as exc:
        log.exception("ingest_failed", document_id=document_id, error=str(exc))
        await _mark_document_failed(document_id)
        await _mark_job_failed(job_id, str(exc))


# ---------------------------------------------------------------------------
# Phase helpers — each opens/closes its own session
# ---------------------------------------------------------------------------

async def _mark_running(job_id: int | None, document_id: int | None) -> int | None:
    """Mark the job RUNNING and return the resolved document_id."""
    if not job_id:
        return document_id

    async with AsyncSessionLocal() as session:
        job = (await session.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
        if job is None:
            return document_id
        if document_id is None and job.payload:
            document_id = job.payload.get("document_id")
        job.status = JobStatus.RUNNING
        job.started_at = datetime.now(UTC)
        await session.commit()

    return document_id


async def _process(document_id: int, job_id: int | None) -> int:
    """
    Core ingestion: parse → chunk → embed → store.
    Returns the number of chunks created.
    Raises on any failure so the caller can do error handling in a fresh session.
    """
    async with AsyncSessionLocal() as session:
        doc = (
            await session.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if doc is None:
            raise ValueError(f"Document {document_id} not found")

        doc.status = DocumentStatus.PROCESSING
        await session.commit()

        # Parse file
        text = _read_file(doc)
        if not text.strip():
            raise ValueError("File produced no extractable text")

        # Chunk
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("Chunking produced no output")

        # Embed
        embeddings = await embed_texts([c.content for c in chunks])

        # Delete existing chunks (re-index idempotency)
        existing = (
            await session.execute(select(Chunk).where(Chunk.document_id == document_id))
        ).scalars().all()
        for ch in existing:
            await session.delete(ch)
        await session.flush()

        # Insert new chunks
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            session.add(
                Chunk(
                    document_id=document_id,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    chunk_index=i,
                    embedding=embedding,
                )
            )

        doc.status = DocumentStatus.INDEXED
        doc.checksum = _file_checksum(doc.file_path)

        if job_id:
            job = (
                await session.execute(select(Job).where(Job.id == job_id))
            ).scalar_one_or_none()
            if job:
                job.status = JobStatus.COMPLETED
                job.finished_at = datetime.now(UTC)
                job.result = {"chunks_created": len(chunks)}

        await session.commit()
        return len(chunks)


async def _mark_document_failed(document_id: int) -> None:
    async with AsyncSessionLocal() as session:
        try:
            doc = (
                await session.execute(select(Document).where(Document.id == document_id))
            ).scalar_one_or_none()
            if doc:
                doc.status = DocumentStatus.FAILED
                await session.commit()
        except Exception as exc:
            log.error("mark_document_failed_error", document_id=document_id, error=str(exc))


async def _mark_job_failed(job_id: int | None, error: str) -> None:
    if not job_id:
        return
    async with AsyncSessionLocal() as session:
        try:
            job = (
                await session.execute(select(Job).where(Job.id == job_id))
            ).scalar_one_or_none()
            if job:
                job.status = JobStatus.FAILED
                job.error = error
                job.finished_at = datetime.now(UTC)
                await session.commit()
        except Exception as exc:
            log.error("mark_job_failed_error", job_id=job_id, error=str(exc))


# ---------------------------------------------------------------------------
# File utilities
# ---------------------------------------------------------------------------

def _read_file(doc: Document) -> str:
    if not doc.file_path:
        raise ValueError("Document has no file_path")

    path = Path(settings.UPLOAD_DIR) / doc.file_path
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    suffix = path.suffix.lower()

    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace")

    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)

    raise ValueError(f"Unsupported file type '{suffix}'. Supported: .txt, .md, .pdf")


def _file_checksum(file_path: str | None) -> str | None:
    if not file_path:
        return None
    full = Path(settings.UPLOAD_DIR) / file_path
    if not full.exists():
        return None
    h = hashlib.sha256()
    with full.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()
