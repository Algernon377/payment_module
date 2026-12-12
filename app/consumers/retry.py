import logging

from faststream.rabbit import RabbitMessage

from app.broker.rabbit import publish_to_retry_queue
from app.config import settings

logger = logging.getLogger(__name__)


async def retry_or_reject(message: RabbitMessage, attempt: int) -> None:
    """Send the message to the next waiting queue, or to the DLQ after the last attempt."""
    if attempt >= settings.max_attempts:
        logger.error("Message %s failed %s times, sending to DLQ", message.message_id, attempt)
        await message.reject(requeue=False)
        return

    logger.warning("Message %s failed on attempt %s, will retry", message.message_id, attempt)
    await publish_to_retry_queue(message.body, message_id=message.message_id, failed_attempt=attempt)
    await message.ack()
