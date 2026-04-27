"""Admin — CRUD for RAG sources."""
from __future__ import annotations

from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import Auth, DbSession
from app.db.models import Source, SourceType

router = APIRouter(tags=["admin"])


class SourceCreate(BaseModel):
    name: str
    source_type: SourceType = SourceType.UPLOAD
    url: str | None = None
    meta: dict = {}


class SourceOut(BaseModel):
    id: int
    name: str
    source_type: str
    url: str | None
    meta: dict
    created_at: str

    model_config = {"from_attributes": True}


@router.get("/sources", response_model=list[SourceOut])
async def list_sources(_auth: Auth, db: DbSession) -> list[SourceOut]:
    rows = (await db.execute(select(Source).order_by(Source.created_at.desc()))).scalars().all()
    return [
        SourceOut(
            id=r.id,
            name=r.name,
            source_type=r.source_type.value,
            url=r.url,
            meta=r.meta,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


@router.post("/sources", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
async def create_source(body: SourceCreate, _auth: Auth, db: DbSession) -> SourceOut:
    source = Source(
        name=body.name,
        source_type=body.source_type,
        url=body.url,
        meta=body.meta,
    )
    db.add(source)
    await db.flush()
    await db.refresh(source)
    return SourceOut(
        id=source.id,
        name=source.name,
        source_type=source.source_type.value,
        url=source.url,
        meta=source.meta,
        created_at=source.created_at.isoformat(),
    )


@router.get("/sources/{source_id}", response_model=SourceOut)
async def get_source(source_id: int, _auth: Auth, db: DbSession) -> SourceOut:
    row = (await db.execute(select(Source).where(Source.id == source_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return SourceOut(
        id=row.id,
        name=row.name,
        source_type=row.source_type.value,
        url=row.url,
        meta=row.meta,
        created_at=row.created_at.isoformat(),
    )


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(source_id: int, _auth: Auth, db: DbSession) -> None:
    row = (await db.execute(select(Source).where(Source.id == source_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Source not found")
    await db.delete(row)
