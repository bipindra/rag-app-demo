"""Queue protocol and shared types."""
from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

JobHandler = Callable[[dict], Awaitable[None]]

# Canonical job type constants
JOB_RAG_INGEST = "rag.ingest"
JOB_RAG_CHAT = "rag.chat"
JOB_NOTIFY = "rag.notify"

ALL_JOB_TYPES = [JOB_RAG_INGEST, JOB_RAG_CHAT, JOB_NOTIFY]


@runtime_checkable
class QueueBackend(Protocol):
    async def enqueue(self, job_type: str, payload: dict) -> str:
        """Publish a job; return an opaque message ID."""
        ...

    async def start_consuming(self, handlers: dict[str, JobHandler]) -> None:
        """Subscribe and continuously consume messages until cancelled."""
        ...

    async def stop(self) -> None:
        """Gracefully stop consumers and release resources."""
        ...
