import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from app.db.repositories.payment_repository import PaymentRepository
from app.enums import PaymentStatus
from app.services import processing_service
from app.services.processing_service import PaymentNotFoundError, ProcessingService
from tests.factories import FakeSessionFactory, make_payment


@pytest.fixture
def session_factory() -> FakeSessionFactory:
    return FakeSessionFactory()


@pytest.fixture
def payments(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    repository = AsyncMock(spec=PaymentRepository)
    monkeypatch.setattr(processing_service, "PaymentRepository", Mock(return_value=repository))
    return repository


@pytest.fixture
def charge(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock(return_value=PaymentStatus.SUCCEEDED)
    monkeypatch.setattr(processing_service, "charge", mock)
    return mock


@pytest.fixture
def send_webhook(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(processing_service, "send_webhook", mock)
    return mock


async def test_pending_payment_is_charged(
    session_factory: FakeSessionFactory, payments: AsyncMock, charge: AsyncMock
) -> None:
    payment = make_payment()
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).process(payment.id)

    charge.assert_awaited_once_with(payment)
    assert payment.status == "succeeded"
    assert payment.processed_at is not None


async def test_payment_row_is_locked_while_processing(
    session_factory: FakeSessionFactory, payments: AsyncMock, charge: AsyncMock
) -> None:
    payment = make_payment()
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).process(payment.id)

    payments.get_for_update.assert_awaited_once_with(payment.id)


async def test_declined_payment_becomes_failed(
    session_factory: FakeSessionFactory, payments: AsyncMock, charge: AsyncMock
) -> None:
    payment = make_payment()
    payments.get_for_update.return_value = payment
    charge.return_value = PaymentStatus.FAILED

    await ProcessingService(session_factory).process(payment.id)

    assert payment.status == "failed"
    assert payment.processed_at is not None


async def test_processed_payment_is_not_charged_again(
    session_factory: FakeSessionFactory, payments: AsyncMock, charge: AsyncMock
) -> None:
    processed_at = datetime(2026, 1, 1, tzinfo=UTC)
    payment = make_payment(status="failed", processed_at=processed_at)
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).process(payment.id)

    charge.assert_not_awaited()
    assert payment.status == "failed"
    assert payment.processed_at == processed_at


async def test_unknown_payment_raises(session_factory: FakeSessionFactory, payments: AsyncMock) -> None:
    payments.get_for_update.return_value = None

    with pytest.raises(PaymentNotFoundError):
        await ProcessingService(session_factory).process(uuid.uuid4())


async def test_status_is_committed_before_webhook_is_sent(
    session_factory: FakeSessionFactory, payments: AsyncMock, charge: AsyncMock, send_webhook: AsyncMock
) -> None:
    payment = make_payment()
    payments.get_for_update.return_value = payment
    charge.side_effect = lambda payment: session_factory.events.append("charge") or PaymentStatus.SUCCEEDED
    send_webhook.side_effect = lambda url, payload: session_factory.events.append("webhook")
    service = ProcessingService(session_factory)

    await service.process(payment.id)
    await service.notify(payment.id)

    assert session_factory.events == ["begin", "charge", "commit", "begin", "webhook", "commit"]


async def test_notify_sends_webhook_and_marks_it(
    session_factory: FakeSessionFactory, payments: AsyncMock, send_webhook: AsyncMock
) -> None:
    payment = make_payment(status="succeeded")
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).notify(payment.id)

    url, payload = send_webhook.await_args.args
    assert url == payment.webhook_url
    assert payload.payment_id == payment.id
    assert payload.status == PaymentStatus.SUCCEEDED
    assert payment.webhook_sent_at is not None


async def test_failed_payment_is_notified_too(
    session_factory: FakeSessionFactory, payments: AsyncMock, send_webhook: AsyncMock
) -> None:
    payment = make_payment(status="failed")
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).notify(payment.id)

    assert send_webhook.await_args.args[1].status == PaymentStatus.FAILED


async def test_notify_skips_sent_webhook(
    session_factory: FakeSessionFactory, payments: AsyncMock, send_webhook: AsyncMock
) -> None:
    payment = make_payment(status="succeeded", webhook_sent_at=datetime(2026, 1, 1, tzinfo=UTC))
    payments.get_for_update.return_value = payment

    await ProcessingService(session_factory).notify(payment.id)

    send_webhook.assert_not_awaited()


async def test_notify_keeps_webhook_unsent_on_error(
    session_factory: FakeSessionFactory, payments: AsyncMock, send_webhook: AsyncMock
) -> None:
    payment = make_payment(status="succeeded")
    payments.get_for_update.return_value = payment
    send_webhook.side_effect = httpx.ConnectError("receiver is down")

    with pytest.raises(httpx.ConnectError):
        await ProcessingService(session_factory).notify(payment.id)

    assert payment.webhook_sent_at is None
    assert session_factory.events == ["begin"]
