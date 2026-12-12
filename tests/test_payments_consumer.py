import uuid
from unittest.mock import AsyncMock, call

import pytest

from app.consumers.routers import payments_consumer
from app.consumers.routers.payments_consumer import handle_new_payment
from app.services.processing_service import PaymentNotFoundError, ProcessingService
from tests.factories import make_message

PAYMENT_ID = uuid.UUID("0b0e3f0e-6c0e-4c7e-9a43-3a0f3e0d5b11")
BODY = b'{"payment_id": "0b0e3f0e-6c0e-4c7e-9a43-3a0f3e0d5b11"}'


@pytest.fixture
def service() -> AsyncMock:
    return AsyncMock(spec=ProcessingService)


@pytest.fixture
def retry_or_reject(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(payments_consumer, "retry_or_reject", mock)
    return mock


async def test_payment_is_processed_then_client_is_notified(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    message = make_message(BODY)

    await handle_new_payment(message, service)

    assert service.mock_calls == [call.process(PAYMENT_ID), call.notify(PAYMENT_ID)]
    message.ack.assert_awaited_once()
    retry_or_reject.assert_not_awaited()


async def test_bad_body_is_rejected_without_retry(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    message = make_message(b"not json")

    await handle_new_payment(message, service)

    message.reject.assert_awaited_once_with(requeue=False)
    service.process.assert_not_awaited()
    retry_or_reject.assert_not_awaited()


async def test_bad_attempt_header_is_rejected_without_retry(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    message = make_message(BODY, headers={"x-attempt": "not a number"})

    await handle_new_payment(message, service)

    message.reject.assert_awaited_once_with(requeue=False)
    service.process.assert_not_awaited()
    retry_or_reject.assert_not_awaited()


async def test_unknown_payment_is_rejected(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    service.process.side_effect = PaymentNotFoundError(PAYMENT_ID)
    message = make_message(BODY)

    await handle_new_payment(message, service)

    message.reject.assert_awaited_once_with(requeue=False)
    retry_or_reject.assert_not_awaited()


async def test_failed_webhook_is_retried_with_attempt_from_header(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    service.notify.side_effect = RuntimeError("webhook receiver is down")
    message = make_message(BODY, headers={"x-attempt": 2})

    await handle_new_payment(message, service)

    retry_or_reject.assert_awaited_once_with(message, attempt=2)
    message.ack.assert_not_awaited()


async def test_missing_attempt_header_means_first_attempt(service: AsyncMock, retry_or_reject: AsyncMock) -> None:
    service.process.side_effect = RuntimeError("database is down")
    message = make_message(BODY)

    await handle_new_payment(message, service)

    retry_or_reject.assert_awaited_once_with(message, attempt=1)
    service.notify.assert_not_awaited()
