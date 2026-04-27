"""Queue factory — returns the configured backend."""
from app.config import get_settings
from app.queue.base import QueueBackend


async def build_queue() -> QueueBackend:
    settings = get_settings()
    if settings.QUEUE_BACKEND == "nats":
        from app.queue.nats_backend import NatsQueue
        q = NatsQueue()
        await q.connect()
        return q
    else:
        from app.queue.memory import MemoryQueue
        return MemoryQueue()
