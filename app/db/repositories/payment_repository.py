import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.payment_model import PaymentModel


class PaymentRepository:
    """Database access for payments."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_if_new(self, values: dict[str, Any]) -> PaymentModel | None:
        """Insert a payment; return None if the idempotency key already exists."""
        stmt = (
            insert(PaymentModel)
            .values(**values)
            .on_conflict_do_nothing(index_elements=[PaymentModel.idempotency_key])
            .returning(PaymentModel)
        )
        return await self.session.scalar(stmt)

    async def get(self, payment_id: uuid.UUID) -> PaymentModel | None:
        """Return a payment by id."""
        stmt = select(PaymentModel).where(PaymentModel.id == payment_id)
        return await self.session.scalar(stmt)

    async def get_by_idempotency_key(self, idempotency_key: str) -> PaymentModel | None:
        """Return a payment by its idempotency key."""
        stmt = select(PaymentModel).where(PaymentModel.idempotency_key == idempotency_key)
        return await self.session.scalar(stmt)

    async def get_for_update(self, payment_id: uuid.UUID) -> PaymentModel | None:
        """Return a payment by id and lock its row until the transaction ends."""
        stmt = select(PaymentModel).where(PaymentModel.id == payment_id).with_for_update()
        return await self.session.scalar(stmt)
