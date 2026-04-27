"""Wire job type → handler and start queue consumption based on MODE."""
import structlog

from app.queue.base import JOB_NOTIFY, JOB_RAG_CHAT, JOB_RAG_INGEST, JobHandler, QueueBackend

log = structlog.get_logger(__name__)


def _get_all_handlers() -> dict[str, JobHandler]:
    from app.workers.ingest import handle_ingest
    from app.workers.chat import handle_chat
    from app.workers.notification import handle_notification

    return {
        JOB_RAG_INGEST: handle_ingest,
        JOB_RAG_CHAT: handle_chat,
        JOB_NOTIFY: handle_notification,
    }


def _get_handlers_for_mode(mode: str) -> dict[str, JobHandler]:
    from app.workers.ingest import handle_ingest
    from app.workers.chat import handle_chat
    from app.workers.notification import handle_notification

    mapping: dict[str, dict[str, JobHandler]] = {
        "worker-rag-ingestion": {JOB_RAG_INGEST: handle_ingest},
        "worker-rag-chat": {JOB_RAG_CHAT: handle_chat},
        "worker-notification": {JOB_NOTIFY: handle_notification},
    }
    if mode in mapping:
        return mapping[mode]
    # all / local / worker-all
    return _get_all_handlers()


async def start_workers(queue: QueueBackend, mode: str) -> None:
    handlers = _get_handlers_for_mode(mode)
    log.info("workers_starting", mode=mode, job_types=list(handlers.keys()))
    await queue.start_consuming(handlers)
