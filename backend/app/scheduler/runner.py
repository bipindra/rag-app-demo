"""Build and configure the APScheduler AsyncIOScheduler."""
import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.queue.base import QueueBackend
from app.scheduler.jobs import scheduled_reindex

log = structlog.get_logger(__name__)


def build_scheduler(queue: QueueBackend) -> AsyncIOScheduler:
    """
    Create a scheduler with all registered jobs.

    The returned scheduler is NOT started here — caller does scheduler.start().
    """
    scheduler = AsyncIOScheduler()

    # Re-index stale/failed documents every 30 minutes
    scheduler.add_job(
        scheduled_reindex,
        trigger="interval",
        minutes=30,
        id="reindex_stale",
        replace_existing=True,
        args=[queue],
    )

    log.info("scheduler_configured", jobs=[j.id for j in scheduler.get_jobs()])
    return scheduler
