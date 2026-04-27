"""Shared FastAPI dependencies: DB session, auth placeholder."""
from collections.abc import AsyncGenerator
from typing import Annotated

import structlog
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import get_db

log = structlog.get_logger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# DB session dependency
# ---------------------------------------------------------------------------

DbSession = Annotated[AsyncSession, Depends(get_db)]


# ---------------------------------------------------------------------------
# Auth placeholder — enforces X-API-Key when API_KEY is configured
# ---------------------------------------------------------------------------

async def require_auth(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """
    Thin RBAC placeholder.  When API_KEY is set in config, all admin/chat
    routes require the matching header.  Set API_KEY="" to disable (dev mode).
    """
    if settings.API_KEY and x_api_key != settings.API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key",
        )


Auth = Annotated[None, Depends(require_auth)]


# ---------------------------------------------------------------------------
# Queue dependency — resolves from app.state set in lifespan
# ---------------------------------------------------------------------------

def get_queue(request: Request):
    return request.app.state.queue
