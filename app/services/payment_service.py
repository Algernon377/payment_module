import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models.payment_model import PaymentModel
from app.db.repositories.outbox_repository import OutboxRepository
from app.db.repositories.payment_repository import PaymentRepository
from app.schemas.payment_schemas import PaymentCreatedEvent, PaymentCreateRequest

PAYMENT_CREATED_EVENT = "payment.created"


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused for a payment with different data."""


class PaymentService:
    """Creates and reads payments. Each method runs in its own transaction."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def create(self, data: PaymentCreateRequest, idempotency_key: str) -> PaymentModel:
        """Save a payment and its outbox event together, or return the payment already created with this key.

        Raise IdempotencyConflictError if the key was already used for a payment with different data.
        """
        values = {
            "amount": data.amount,
            "currency": data.currency.value,
            "description": data.description,
            "metadata_": data.metadata,
            "idempotency_key": idempotency_key,
            "webhook_url": str(data.webhook_url),
        }
        async with self.session_factory.begin() as session:
            payments = PaymentRepository(session)
            outbox = OutboxRepository(session)

            payment = await payments.create_if_new(values)
            if payment is None:
                existing = await payments.get_by_idempotency_key(idempotency_key)
                if any(getattr(existing, field) != value for field, value in values.items()):
                    raise IdempotencyConflictError(
                        f"Idempotency key {idempotency_key!r} was already used for a payment with different data"
                    )
                return existing

            event = PaymentCreatedEvent(payment_id=payment.id)
            outbox.add(PAYMENT_CREATED_EVENT, event.model_dump(mode="json"))
            return payment

    async def get(self, payment_id: uuid.UUID) -> PaymentModel | None:
        """Return a payment by id, or None if it does not exist."""
        async with self.session_factory.begin() as session:
            return await PaymentRepository(session).get(payment_id)
