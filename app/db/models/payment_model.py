import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base_model import Base
from app.enums import PaymentStatus


class PaymentModel(Base):
    """Payment accepted for processing.

    The `metadata` column is mapped to the `metadata_` attribute because SQLAlchemy reserves the name `metadata`.
    """

    __tablename__ = "payments"
    __table_args__ = {"comment": "Payments accepted for processing"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, comment="Payment identifier")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), comment="Payment amount")
    currency: Mapped[str] = mapped_column(String(3), comment="Currency code: RUB, USD or EUR")
    description: Mapped[str] = mapped_column(Text, comment="Free-form payment description")
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, default=dict, comment="Arbitrary client data attached to the payment"
    )
    status: Mapped[str] = mapped_column(
        String(16), default=PaymentStatus.PENDING.value, comment="Processing status: pending, succeeded or failed"
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(255), unique=True, comment="Client key that protects from duplicate payments"
    )
    webhook_url: Mapped[str] = mapped_column(Text, comment="URL notified about the processing result")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), comment="When the payment was accepted"
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="When the gateway returned the result"
    )
    webhook_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="When the webhook was delivered"
    )
