from unittest.mock import AsyncMock

import pytest

from app.consumers import retry
from tests.factories import make_message

BODY = b'{"payment_id": "0b0e3f0e-6c0e-4c7e-9a43-3a0f3e0d5b11"}'


@pytest.fixture
def publish_to_retry_queue(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(retry, "publish_to_retry_queue", mock)
    return mock


async def test_first_failure_goes_to_first_retry_queue(publish_to_retry_queue: AsyncMock) -> None:
    message = make_message(BODY)

    await retry.retry_or_reject(message, attempt=1)

    publish_to_retry_queue.assert_awaited_once_with(BODY, message_id="event-1", failed_attempt=1)
    message.ack.assert_awaited_once()
    message.reject.assert_not_awaited()


async def test_second_failure_goes_to_second_retry_queue(publish_to_retry_queue: AsyncMock) -> None:
    message = make_message(BODY)

    await retry.retry_or_reject(message, attempt=2)

    publish_to_retry_queue.assert_awaited_once_with(BODY, message_id="event-1", failed_attempt=2)
    message.ack.assert_awaited_once()


async def test_third_failure_is_rejected_to_dlq(publish_to_retry_queue: AsyncMock) -> None:
    message = make_message(BODY)

    await retry.retry_or_reject(message, attempt=3)

    message.reject.assert_awaited_once_with(requeue=False)
    publish_to_retry_queue.assert_not_awaited()
    message.ack.assert_not_awaited()
