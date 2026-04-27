"""FastAPI application factory and lifespan orchestrator."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.logging_config import configure_logging

configure_logging()
log = structlog.get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("startup", mode=settings.MODE, queue_backend=settings.QUEUE_BACKEND)

    # Ensure upload directory exists
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)

    # Build and attach queue
    from app.queue import build_queue
    queue = await build_queue()
    app.state.queue = queue

    # Decide which workers + scheduler to start based on MODE
    background_tasks: list[asyncio.Task] = []

    mode = settings.MODE.lower()

    if _should_run_workers(mode):
        from app.workers.runner import start_workers
        task = asyncio.create_task(start_workers(queue, mode))
        background_tasks.append(task)

    scheduler = None
    if _should_run_scheduler(mode):
        from app.scheduler.runner import build_scheduler
        scheduler = build_scheduler(queue)
        scheduler.start()
        log.info("scheduler_started")

    log.info("startup_complete")
    yield

    # --- shutdown ---
    log.info("shutdown")
    if scheduler:
        scheduler.shutdown(wait=False)

    for task in background_tasks:
        task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass

    await queue.stop()
    log.info("shutdown_complete")


def _should_run_workers(mode: str) -> bool:
    return mode in ("all", "local", "worker-all", "worker-rag-ingestion", "worker-rag-chat", "worker-notification")


def _should_run_scheduler(mode: str) -> bool:
    return mode in ("all", "local", "scheduler")


def create_app() -> FastAPI:
    app = FastAPI(
        title="RAG Platform API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- routers ---
    from app.api.health import router as health_router
    app.include_router(health_router)

    from app.api.admin.sources import router as sources_router
    app.include_router(sources_router, prefix="/api/admin")

    from app.api.admin.documents import router as documents_router
    app.include_router(documents_router, prefix="/api/admin")

    from app.api.admin.jobs import router as jobs_router
    app.include_router(jobs_router, prefix="/api/admin")

    from app.api.chat import router as chat_router
    app.include_router(chat_router, prefix="/api")

    # Serve React static build in web/all mode
    static_dir = Path(__file__).parent.parent / "static"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app


app = create_app()
