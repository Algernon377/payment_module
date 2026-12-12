from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.repositories.outbox_repository import OutboxRepository
from app.db.repositories.payment_repository import PaymentRepository
from app.services import payment_service
from app.services.payment_service import IdempotencyConflictError, PaymentService
from tests.factories import FakeSessionFactory, make_payment, make_request


@pytest.fixture
def session_factory() -> FakeSessionFactory:
    return FakeSessionFactory()


@pytest.fixture
def payments(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    repository = AsyncMock(spec=PaymentRepository)
    monkeypatch.setattr(payment_service, "PaymentRepository", Mock(return_value=repository))
    return repository


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    repository = AsyncMock(spec=OutboxRepository)
    monkeypatch.setattr(payment_service, "OutboxRepository", Mock(return_value=repository))
    return repository


async def test_create_saves_payment_and_outbox_event(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    payment = make_payment()
    payments.create_if_new.return_value = payment

    result = await PaymentService(session_factory).create(make_request(), "key-1")

    assert result is payment
    outbox.add.assert_called_once_with("payment.created", {"payment_id": str(payment.id)})


async def test_payment_and_event_are_saved_in_one_transaction(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    payments.create_if_new.return_value = make_payment()

    await PaymentService(session_factory).create(make_request(), "key-1")

    assert session_factory.events == ["begin", "commit"]
    payment_service.PaymentRepository.assert_called_once_with(session_factory.session)
    payment_service.OutboxRepository.assert_called_once_with(session_factory.session)


async def test_nothing_is_committed_when_event_cannot_be_saved(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    payments.create_if_new.return_value = make_payment()
    outbox.add.side_effect = RuntimeError("database is down")

    with pytest.raises(RuntimeError):
        await PaymentService(session_factory).create(make_request(), "key-1")

    assert session_factory.events == ["begin"]


async def test_create_passes_request_fields_to_repository(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    payments.create_if_new.return_value = make_payment()

    await PaymentService(session_factory).create(make_request(), "key-1")

    payments.create_if_new.assert_awaited_once_with(
        {
            "amount": Decimal("100.50"),
            "currency": "RUB",
            "description": "Test payment",
            "metadata_": {"order_id": "42"},
            "idempotency_key": "key-1",
            "webhook_url": "https://example.com/webhook",
        }
    )


async def test_create_with_same_key_returns_existing_payment(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    existing = make_payment()
    payments.create_if_new.return_value = None
    payments.get_by_idempotency_key.return_value = existing

    result = await PaymentService(session_factory).create(make_request(), "key-1")

    assert result is existing
    payments.get_by_idempotency_key.assert_awaited_once_with("key-1")
    outbox.add.assert_not_called()


async def test_get_returns_payment_from_repository(session_factory: FakeSessionFactory, payments: AsyncMock) -> None:
    payment = make_payment()
    payments.get.return_value = payment

    result = await PaymentService(session_factory).get(payment.id)

    assert result is payment


async def test_same_key_with_same_amount_in_other_notation_returns_existing_payment(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock
) -> None:
    existing = make_payment()
    payments.create_if_new.return_value = None
    payments.get_by_idempotency_key.return_value = existing

    result = await PaymentService(session_factory).create(make_request(amount="100.5"), "key-1")

    assert result is existing


@pytest.mark.parametrize(
    "changed_field",
    [
        {"amount": "999.00"},
        {"currency": "USD"},
        {"description": "Another payment"},
        {"metadata": {"order_id": "43"}},
        {"webhook_url": "https://example.com/another"},
    ],
)
async def test_same_key_with_different_data_is_a_conflict(
    session_factory: FakeSessionFactory, payments: AsyncMock, outbox: AsyncMock, changed_field: dict[str, Any]
) -> None:
    payments.create_if_new.return_value = None
    payments.get_by_idempotency_key.return_value = make_payment()

    with pytest.raises(IdempotencyConflictError):
        await PaymentService(session_factory).create(make_request(**changed_field), "key-1")

    outbox.add.assert_not_called()
