"""Admin — job monitor."""
from __future__ import annotations

from pydantic import BaseModel
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import Auth, DbSession
from app.db.models import Job, JobStatus

router = APIRouter(tags=["admin"])


class JobOut(BaseModel):
    id: int
    job_type: str
    status: str
    payload: dict
    result: dict | None
    error: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None


def _to_out(j: Job) -> JobOut:
    return JobOut(
        id=j.id,
        job_type=j.job_type,
        status=j.status.value,
        payload=j.payload,
        result=j.result,
        error=j.error,
        created_at=j.created_at.isoformat(),
        started_at=j.started_at.isoformat() if j.started_at else None,
        finished_at=j.finished_at.isoformat() if j.finished_at else None,
    )


@router.get("/jobs", response_model=list[JobOut])
async def list_jobs(
    _auth: Auth,
    db: DbSession,
    limit: int = 50,
    status: str | None = None,
) -> list[JobOut]:
    stmt = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if status:
        try:
            # Convert the raw string ("completed") to the JobStatus enum so
            # SQLAlchemy binds the correct lowercase value to the PG enum column.
            job_status = JobStatus(status.lower())
        except ValueError:
            valid = [s.value for s in JobStatus]
            raise HTTPException(status_code=400, detail=f"Invalid status '{status}'. Valid values: {valid}")
        stmt = stmt.where(Job.status == job_status)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_out(j) for j in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(job_id: int, _auth: Auth, db: DbSession) -> JobOut:
    row = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return _to_out(row)
