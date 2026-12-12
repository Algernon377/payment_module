import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models.outbox_model import OutboxModel
from app.db.repositories.outbox_repository import OutboxRepository
from app.outbox import publisher
from tests.factories import FakeSessionFactory


def make_event(payment_id: str) -> OutboxModel:
    return OutboxModel(id=payment_id, event_type="payment.created", payload={"payment_id": payment_id})


@pytest.fixture
def session_factory(monkeypatch: pytest.MonkeyPatch) -> FakeSessionFactory:
    factory = FakeSessionFactory()
    monkeypatch.setattr(publisher, "session_factory", factory)
    return factory


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    repository = AsyncMock(spec=OutboxRepository)
    monkeypatch.setattr(publisher, "OutboxRepository", Mock(return_value=repository))
    return repository


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(publisher, "publish_payment_event", mock)
    return mock


async def test_publishes_events_and_marks_them(
    session_factory: FakeSessionFactory, outbox: AsyncMock, publish: AsyncMock
) -> None:
    events = [make_event("1"), make_event("2")]
    outbox.get_unpublished_for_update.return_value = events

    published = await publisher.publish_pending_events()

    assert published == 2
    assert publish.await_count == 2
    publish.assert_any_await({"payment_id": "1"}, message_id="1")
    assert all(event.published_at is not None for event in events)
    outbox.get_unpublished_for_update.assert_awaited_once_with(50)


async def test_batch_is_published_and_marked_in_one_transaction(
    session_factory: FakeSessionFactory, outbox: AsyncMock, publish: AsyncMock
) -> None:
    outbox.get_unpublished_for_update.return_value = [make_event("1")]

    await publisher.publish_pending_events()

    assert session_factory.events == ["begin", "commit"]
    publisher.OutboxRepository.assert_called_once_with(session_factory.session)


async def test_failed_publish_leaves_event_unmarked(
    session_factory: FakeSessionFactory, outbox: AsyncMock, publish: AsyncMock
) -> None:
    event = make_event("1")
    outbox.get_unpublished_for_update.return_value = [event]
    publish.side_effect = ConnectionError("broker is down")

    with pytest.raises(ConnectionError):
        await publisher.publish_pending_events()

    assert event.published_at is None
    assert session_factory.events == ["begin"]


async def test_nothing_to_publish(session_factory: FakeSessionFactory, outbox: AsyncMock, publish: AsyncMock) -> None:
    outbox.get_unpublished_for_update.return_value = []

    published = await publisher.publish_pending_events()

    assert published == 0
    publish.assert_not_awaited()


async def test_loop_survives_failed_iteration(monkeypatch: pytest.MonkeyPatch) -> None:
    publish_pending_events = AsyncMock(side_effect=[ConnectionError("broker is down"), 0, asyncio.CancelledError])
    monkeypatch.setattr(publisher, "publish_pending_events", publish_pending_events)
    monkeypatch.setattr(publisher.asyncio, "sleep", AsyncMock())

    with pytest.raises(asyncio.CancelledError):
        await publisher.run_outbox_publisher()

    assert publish_pending_events.await_count == 3


async def test_loop_does_not_pause_after_a_full_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    publish_pending_events = AsyncMock(side_effect=[50, 0, asyncio.CancelledError])
    sleep = AsyncMock()
    monkeypatch.setattr(publisher, "publish_pending_events", publish_pending_events)
    monkeypatch.setattr(publisher.asyncio, "sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await publisher.run_outbox_publisher()

    assert sleep.await_count == 1
