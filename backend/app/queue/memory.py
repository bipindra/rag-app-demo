"""In-process asyncio.Queue-backed implementation — for local/dev mode."""
import asyncio
import uuid

import structlog

from app.queue.base import JobHandler

log = structlog.get_logger(__name__)


class MemoryQueue:
    """Single-process, in-memory queue using asyncio.Queue per job type."""

    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue] = {}
        self._tasks: list[asyncio.Task] = []
        self._running = False

    async def enqueue(self, job_type: str, payload: dict) -> str:
        if job_type not in self._queues:
            self._queues[job_type] = asyncio.Queue()
        msg_id = str(uuid.uuid4())
        await self._queues[job_type].put({"id": msg_id, **payload})
        log.debug("memory_queue_enqueued", job_type=job_type, msg_id=msg_id)
        return msg_id

    async def start_consuming(self, handlers: dict[str, JobHandler]) -> None:
        self._running = True
        for job_type, handler in handlers.items():
            if job_type not in self._queues:
                self._queues[job_type] = asyncio.Queue()
            task = asyncio.create_task(
                self._consume_loop(job_type, handler),
                name=f"consumer-{job_type}",
            )
            self._tasks.append(task)
            log.info("memory_consumer_started", job_type=job_type)

        # Keep coroutine alive until cancelled
        try:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        except asyncio.CancelledError:
            pass

    async def _consume_loop(self, job_type: str, handler: JobHandler) -> None:
        q = self._queues[job_type]
        while True:
            payload = await q.get()
            try:
                await handler(payload)
            except asyncio.CancelledError:
                q.task_done()
                raise
            except Exception as exc:
                log.error("memory_consumer_error", job_type=job_type, error=str(exc))
            finally:
                q.task_done()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        self._running = False
        log.info("memory_queue_stopped")
