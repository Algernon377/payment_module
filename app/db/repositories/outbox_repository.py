from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.outbox_model import OutboxModel


class OutboxRepository:
    """Database access for outbox events."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, event_type: str, payload: dict[str, Any]) -> OutboxModel:
        """Add a new event to the current transaction."""
        event = OutboxModel(event_type=event_type, payload=payload)
        self.session.add(event)
        return event

    async def get_unpublished_for_update(self, limit: int) -> list[OutboxModel]:
        """Return and lock unpublished events, skipping those locked by another publisher."""
        stmt = (
            select(OutboxModel)
            .where(OutboxModel.published_at.is_(None))
            .order_by(OutboxModel.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self.session.scalars(stmt)
        return list(result.all())
