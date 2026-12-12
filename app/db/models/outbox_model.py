import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base_model import Base


class OutboxModel(Base):
    """Event waiting to be published to the broker."""

    __tablename__ = "outbox"
    __table_args__ = (
        Index("ix_outbox_unpublished", "created_at", postgresql_where=text("published_at IS NULL")),
        {"comment": "Events waiting to be published to the broker"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, comment="Event identifier, also used as the message id"
    )
    event_type: Mapped[str] = mapped_column(String(64), comment="Event name, e.g. payment.created")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, comment="Event body published to the broker")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), comment="When the event was written"
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="When the event was published, NULL while it is pending"
    )
