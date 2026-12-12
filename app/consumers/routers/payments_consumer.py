import logging
from typing import Annotated

from faststream import AckPolicy, Depends
from faststream.rabbit import RabbitRouter
from faststream.rabbit.annotations import RabbitMessage
from pydantic import ValidationError

from app.broker.rabbit import ATTEMPT_HEADER, new_queue, payments_exchange
from app.consumers.retry import retry_or_reject
from app.db.session import session_factory
from app.schemas.payment_schemas import PaymentCreatedEvent
from app.services.processing_service import PaymentNotFoundError, ProcessingService

logger = logging.getLogger(__name__)

payments_consumer_router = RabbitRouter()


def get_processing_service() -> ProcessingService:
    """Provide the processing service to message handlers."""
    return ProcessingService(session_factory)


ProcessingServiceDep = Annotated[ProcessingService, Depends(get_processing_service)]


@payments_consumer_router.subscriber(new_queue, payments_exchange, ack_policy=AckPolicy.REJECT_ON_ERROR)
async def handle_new_payment(message: RabbitMessage, service: ProcessingServiceDep) -> None:
    """Process a new payment event: charge the payment, save its status and notify the client.

    Every branch acknowledges or rejects the message itself. If an unexpected error still escapes,
    the REJECT_ON_ERROR policy sends the message to the DLQ instead of leaving it unacknowledged.
    """
    try:
        event = PaymentCreatedEvent.model_validate_json(message.body)
        attempt = int(message.headers.get(ATTEMPT_HEADER, 1))
    except (ValidationError, ValueError):
        logger.error("Message %s is malformed, sending to DLQ", message.message_id)
        await message.reject(requeue=False)
        return

    try:
        await service.process(event.payment_id)
        await service.notify(event.payment_id)
    except PaymentNotFoundError:
        logger.error("Payment %s not found, sending to DLQ", event.payment_id)
        await message.reject(requeue=False)
    except Exception:
        logger.exception("Payment %s failed on attempt %s", event.payment_id, attempt)
        await retry_or_reject(message, attempt=attempt)
    else:
        await message.ack()
