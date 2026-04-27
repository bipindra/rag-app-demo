"""
NATS JetStream queue backend for distributed (K8s) mode.

Stream topology:
  Stream name : rag  (from settings)
  Subjects    : rag.ingest, rag.chat, rag.notify

Each worker mode creates a durable push consumer for the subjects it handles.
Messages are JSON-encoded dicts.  Ack on success, Nak with delay on transient
failure.
"""
from __future__ import annotations

import asyncio
import json
import uuid

import nats
import nats.errors
import nats.js.errors
import structlog
from nats.aio.client import Client as NATS
from nats.js.api import ConsumerConfig, DeliverPolicy, StreamConfig

from app.config import get_settings
from app.queue.base import JobHandler

log = structlog.get_logger(__name__)
settings = get_settings()

# One durable consumer name per job type — stable across pod restarts
_DURABLE_NAMES: dict[str, str] = {
    "rag.ingest": "worker-rag-ingest",
    "rag.chat": "worker-rag-chat",
    "rag.notify": "worker-rag-notify",
}

_FETCH_BATCH = 10
_FETCH_TIMEOUT = 1.0  # seconds


class NatsQueue:
    def __init__(self) -> None:
        self._nc: NATS | None = None
        self._js = None
        self._consumer_tasks: list[asyncio.Task] = []

    async def connect(self) -> None:
        self._nc = await nats.connect(settings.NATS_URL)
        self._js = self._nc.jetstream()
        await self._ensure_stream()
        log.info("nats_connected", url=settings.NATS_URL)

    async def _ensure_stream(self) -> None:
        try:
            await self._js.stream_info(settings.NATS_STREAM_NAME)
            log.debug("nats_stream_exists", stream=settings.NATS_STREAM_NAME)
        except nats.js.errors.NotFoundError:
            await self._js.add_stream(
                StreamConfig(
                    name=settings.NATS_STREAM_NAME,
                    subjects=settings.NATS_SUBJECTS,
                    max_msgs=100_000,
                    # max_age in nanoseconds — 7 days
                    max_age=7 * 24 * 60 * 60 * 1_000_000_000,
                )
            )
            log.info("nats_stream_created", stream=settings.NATS_STREAM_NAME)

    async def enqueue(self, job_type: str, payload: dict) -> str:
        msg_id = str(uuid.uuid4())
        data = json.dumps({"_id": msg_id, **payload}).encode()
        ack = await self._js.publish(job_type, data, headers={"Nats-Msg-Id": msg_id})
        log.debug("nats_published", subject=job_type, seq=ack.seq, msg_id=msg_id)
        return msg_id

    async def start_consuming(self, handlers: dict[str, JobHandler]) -> None:
        for subject, handler in handlers.items():
            task = asyncio.create_task(
                self._consume_subject(subject, handler),
                name=f"nats-consumer-{subject}",
            )
            self._consumer_tasks.append(task)
            log.info("nats_consumer_started", subject=subject)

        try:
            await asyncio.gather(*self._consumer_tasks, return_exceptions=True)
        except asyncio.CancelledError:
            pass

    async def _consume_subject(self, subject: str, handler: JobHandler) -> None:
        durable = _DURABLE_NAMES.get(subject, f"worker-{subject.replace('.', '-')}")
        sub = await self._js.subscribe(
            subject,
            durable=durable,
            config=ConsumerConfig(
                durable_name=durable,
                deliver_policy=DeliverPolicy.ALL,
                ack_wait=60,
                max_deliver=5,
            ),
        )
        log.info("nats_subscribed", subject=subject, durable=durable)

        while True:
            try:
                msgs = await sub.fetch(batch=_FETCH_BATCH, timeout=_FETCH_TIMEOUT)
                for msg in msgs:
                    try:
                        payload = json.loads(msg.data)
                        await handler(payload)
                        await msg.ack()
                    except asyncio.CancelledError:
                        await msg.nak()
                        raise
                    except Exception as exc:
                        log.error("nats_consumer_error", subject=subject, error=str(exc))
                        # Delay before redelivery
                        await msg.nak_with_delay(5)
            except nats.errors.TimeoutError:
                # No messages available — spin quietly
                continue
            except asyncio.CancelledError:
                await sub.unsubscribe()
                raise
            except Exception as exc:
                log.error("nats_fetch_error", subject=subject, error=str(exc))
                await asyncio.sleep(1)

    async def stop(self) -> None:
        for task in self._consumer_tasks:
            task.cancel()
        if self._nc and not self._nc.is_closed:
            await self._nc.drain()
        log.info("nats_queue_stopped")
