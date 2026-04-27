"""Admin — document upload and indexing trigger."""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import aiofiles
import structlog
from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import Auth, DbSession, get_queue
from app.config import get_settings
from app.db.models import Document, DocumentStatus, Job, JobStatus, Source

log = structlog.get_logger(__name__)
settings = get_settings()

router = APIRouter(tags=["admin"])


class DocumentOut(BaseModel):
    id: int
    source_id: int
    filename: str
    status: str
    checksum: str | None
    created_at: str


class IndexTriggerResponse(BaseModel):
    job_id: int
    document_id: int
    message: str


@router.get("/sources/{source_id}/documents", response_model=list[DocumentOut])
async def list_documents(source_id: int, _auth: Auth, db: DbSession) -> list[DocumentOut]:
    rows = (
        await db.execute(
            select(Document)
            .where(Document.source_id == source_id)
            .order_by(Document.created_at.desc())
        )
    ).scalars().all()
    return [
        DocumentOut(
            id=r.id,
            source_id=r.source_id,
            filename=r.filename,
            status=r.status.value,
            checksum=r.checksum,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


@router.post(
    "/sources/{source_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    source_id: int,
    file: UploadFile,
    _auth: Auth,
    db: DbSession,
) -> DocumentOut:
    source = (await db.execute(select(Source).where(Source.id == source_id))).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    allowed = {".txt", ".md", ".pdf"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported file type '{suffix}'. Allowed: {allowed}",
        )

    # Save file with unique name to avoid collisions
    unique_name = f"{uuid.uuid4().hex}{suffix}"
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / unique_name

    content = await file.read()
    async with aiofiles.open(dest, "wb") as f:
        await f.write(content)

    checksum = hashlib.sha256(content).hexdigest()

    doc = Document(
        source_id=source_id,
        filename=file.filename or unique_name,
        file_path=unique_name,
        status=DocumentStatus.PENDING,
        checksum=checksum,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)

    return DocumentOut(
        id=doc.id,
        source_id=doc.source_id,
        filename=doc.filename,
        status=doc.status.value,
        checksum=doc.checksum,
        created_at=doc.created_at.isoformat(),
    )


@router.post(
    "/documents/{document_id}/index",
    response_model=IndexTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_index(
    document_id: int,
    request: Request,
    _auth: Auth,
    db: DbSession,
) -> IndexTriggerResponse:
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")

    # Guard: reject if a pending or running ingest job already exists for this document.
    # Cast the JSON payload field to integer for comparison.
    from sqlalchemy import Integer, cast
    active_job = (
        await db.execute(
            select(Job).where(
                Job.job_type == "rag.ingest",
                Job.status.in_([JobStatus.PENDING, JobStatus.RUNNING]),
                cast(Job.payload["document_id"].astext, Integer) == document_id,
            )
        )
    ).scalar_one_or_none()

    if active_job:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document is already being indexed (job {active_job.id}, status={active_job.status.value}). Wait for it to finish or check the Jobs tab.",
        )

    job = Job(
        job_type="rag.ingest",
        status=JobStatus.PENDING,
        payload={"document_id": document_id},
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)

    queue = get_queue(request)
    await queue.enqueue("rag.ingest", {"job_id": job.id, "document_id": document_id})

    log.info("index_triggered", document_id=document_id, job_id=job.id)
    return IndexTriggerResponse(
        job_id=job.id,
        document_id=document_id,
        message=f"Ingestion job {job.id} enqueued.",
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: int, _auth: Auth, db: DbSession) -> None:
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.file_path:
        path = Path(settings.UPLOAD_DIR) / doc.file_path
        if path.exists():
            path.unlink(missing_ok=True)
    await db.delete(doc)
