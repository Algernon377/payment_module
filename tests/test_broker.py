from unittest.mock import AsyncMock

import pytest

from app.broker import rabbit


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(rabbit.broker, "publish", mock)
    return mock


def test_retry_queue_name() -> None:
    assert rabbit.retry_queue_name(1) == "payments.retry.1"


def test_retry_delay_grows_exponentially() -> None:
    assert rabbit.retry_delay_seconds(1) == 5
    assert rabbit.retry_delay_seconds(2) == 25


def test_retry_queues_hold_message_for_their_delay() -> None:
    first, second = rabbit.retry_queues

    assert first.arguments["x-message-ttl"] == 5000
    assert second.arguments["x-message-ttl"] == 25000


def test_retry_queues_return_message_to_main_queue() -> None:
    for queue in rabbit.retry_queues:
        assert queue.arguments["x-dead-letter-exchange"] == "payments"
        assert queue.arguments["x-dead-letter-routing-key"] == "payments.new"


def test_new_queue_dead_letters_to_dlq() -> None:
    arguments = rabbit.new_queue.arguments

    assert arguments["x-dead-letter-exchange"] == "payments.dlx"
    assert arguments["x-dead-letter-routing-key"] == "payments.dlq"


def test_retry_queue_exists_for_every_delay() -> None:
    assert [queue.name for queue in rabbit.retry_queues] == ["payments.retry.1", "payments.retry.2"]


async def test_publish_payment_event_sets_first_attempt(publish: AsyncMock) -> None:
    await rabbit.publish_payment_event({"payment_id": "1"}, message_id="event-1")

    call = publish.await_args
    assert call.args == ({"payment_id": "1"},)
    assert call.kwargs["exchange"] is rabbit.payments_exchange
    assert call.kwargs["routing_key"] == "payments.new"
    assert call.kwargs["headers"] == {"x-attempt": 1}
    assert call.kwargs["message_id"] == "event-1"
    assert call.kwargs["persist"] is True


async def test_publish_to_retry_queue_increments_attempt(publish: AsyncMock) -> None:
    await rabbit.publish_to_retry_queue(b'{"payment_id": "1"}', message_id="event-1", failed_attempt=1)

    call = publish.await_args
    assert call.args == (b'{"payment_id": "1"}',)
    assert call.kwargs["queue"] == "payments.retry.1"
    assert call.kwargs["headers"] == {"x-attempt": 2}
    assert call.kwargs["message_id"] == "event-1"
    assert call.kwargs["persist"] is True
