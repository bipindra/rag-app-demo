"""
Notification worker stub.

Consumes rag.notify jobs.  In v1 this just logs the notification payload.
Wire in email/webhook/Teams delivery here in a later iteration.
"""
import structlog

log = structlog.get_logger(__name__)


async def handle_notification(payload: dict) -> None:
    event = payload.get("event", "unknown")
    log.info("notification_received", event=event, payload=payload)
    # TODO: dispatch to email / webhook / MS Teams based on payload["channel"]
