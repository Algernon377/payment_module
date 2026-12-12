import asyncio
import logging
from datetime import UTC, datetime

from app.broker.rabbit import publish_payment_event
from app.config import settings
from app.db.repositories.outbox_repository import OutboxRepository
from app.db.session import session_factory

logger = logging.getLogger(__name__)


async def publish_pending_events() -> int:
    """Publish a batch of unpublished events and mark them as published in one transaction."""
    async with session_factory.begin() as session:
        events = await OutboxRepository(session).get_unpublished_for_update(settings.outbox_batch_size)
        for event in events:
            await publish_payment_event(event.payload, message_id=str(event.id))
            event.published_at = datetime.now(UTC)
        return len(events)


async def run_outbox_publisher() -> None:
    """Publish outbox events forever, pausing between passes unless a full batch shows there is more to publish.

    A failed pass is logged and retried after the pause.
    """
    while True:
        published = 0
        try:
            published = await publish_pending_events()
            if published:
                logger.info("Published %s outbox events", published)
        except Exception:
            logger.exception("Outbox publishing failed, will retry")

        if published < settings.outbox_batch_size:
            await asyncio.sleep(settings.outbox_poll_interval_seconds)
