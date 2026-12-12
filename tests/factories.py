import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, Mock

from app.db.models.payment_model import PaymentModel
from app.schemas.payment_schemas import PaymentCreateRequest


def make_payment(**overrides: Any) -> PaymentModel:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "amount": Decimal("100.50"),
        "currency": "RUB",
        "description": "Test payment",
        "metadata_": {"order_id": "42"},
        "status": "pending",
        "idempotency_key": "key-1",
        "webhook_url": "https://example.com/webhook",
        "created_at": datetime.now(UTC),
        "processed_at": None,
        "webhook_sent_at": None,
    }
    values.update(overrides)
    return PaymentModel(**values)


def make_message(body: bytes, headers: dict[str, Any] | None = None) -> Mock:
    message = Mock()
    message.body = body
    message.headers = headers or {}
    message.message_id = "event-1"
    message.ack = AsyncMock()
    message.reject = AsyncMock()
    return message


def make_request_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "amount": "100.50",
        "currency": "RUB",
        "description": "Test payment",
        "metadata": {"order_id": "42"},
        "webhook_url": "https://example.com/webhook",
    }
    body.update(overrides)
    return body


def make_request(**overrides: Any) -> PaymentCreateRequest:
    return PaymentCreateRequest(**make_request_body(**overrides))


class FakeSessionFactory:
    """Stands in for async_sessionmaker and records when a transaction begins and commits."""

    def __init__(self) -> None:
        self.session = Mock()
        self.events: list[str] = []

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[Mock]:
        self.events.append("begin")
        yield self.session
        self.events.append("commit")
