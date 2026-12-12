import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.gateway import charge
from app.clients.webhook import send_webhook
from app.db.models.payment_model import PaymentModel
from app.db.repositories.payment_repository import PaymentRepository
from app.enums import PaymentStatus
from app.schemas.payment_schemas import WebhookPayload


class PaymentNotFoundError(Exception):
    """Raised when a message refers to a payment that does not exist."""


class ProcessingService:
    """Runs a payment through the gateway and notifies the client.

    `process` and `notify` run in separate transactions: the status is committed before the webhook is sent,
    so a failed webhook never repeats the charge.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process(self, payment_id: uuid.UUID) -> None:
        """Charge a pending payment and save the result; do nothing if it is already processed."""
        async with self.session_factory.begin() as session:
            payment = await self._get_locked(session, payment_id)
            if payment.status != PaymentStatus.PENDING:
                return

            status = await charge(payment)
            payment.status = status.value
            payment.processed_at = datetime.now(UTC)

    async def notify(self, payment_id: uuid.UUID) -> None:
        """Send the webhook unless it was already sent, then remember that it was sent."""
        async with self.session_factory.begin() as session:
            payment = await self._get_locked(session, payment_id)
            if payment.webhook_sent_at is not None:
                return

            await send_webhook(payment.webhook_url, WebhookPayload.model_validate(payment))
            payment.webhook_sent_at = datetime.now(UTC)

    async def _get_locked(self, session: AsyncSession, payment_id: uuid.UUID) -> PaymentModel:
        """Return the payment with its row locked until the transaction ends, or raise PaymentNotFoundError."""
        payment = await PaymentRepository(session).get_for_update(payment_id)
        if payment is None:
            raise PaymentNotFoundError(f"Payment {payment_id} not found")
        return payment
