import uuid
from unittest.mock import AsyncMock, Mock

import pytest
from faststream import TestApp
from faststream.rabbit import TestRabbitBroker

import app.consumers.main
from app.broker.rabbit import broker, publish_payment_event
from app.consumers.routers import payments_consumer
from app.services.processing_service import ProcessingService

PAYMENT_ID = uuid.UUID("0b0e3f0e-6c0e-4c7e-9a43-3a0f3e0d5b11")


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock(spec=ProcessingService)
    monkeypatch.setattr(payments_consumer, "ProcessingService", Mock(return_value=mock))
    return mock


async def test_published_event_reaches_handler(service: AsyncMock) -> None:
    async with TestRabbitBroker(broker):
        await publish_payment_event({"payment_id": str(PAYMENT_ID)}, message_id="event-1")

    service.process.assert_awaited_once_with(PAYMENT_ID)
    service.notify.assert_awaited_once_with(PAYMENT_ID)


async def test_failed_event_is_sent_to_retry_queue(service: AsyncMock, monkeypatch: pytest.MonkeyPatch) -> None:
    service.notify.side_effect = RuntimeError("webhook receiver is down")
    retry_publish = AsyncMock()
    monkeypatch.setattr("app.consumers.retry.publish_to_retry_queue", retry_publish)

    async with TestRabbitBroker(broker):
        await publish_payment_event({"payment_id": str(PAYMENT_ID)}, message_id="event-1")

    retry_publish.assert_awaited_once()
    assert retry_publish.await_args.kwargs["failed_attempt"] == 1
    assert retry_publish.await_args.args[0] == b'{"payment_id":"0b0e3f0e-6c0e-4c7e-9a43-3a0f3e0d5b11"}'


async def test_consumer_app_declares_queues_on_start(monkeypatch: pytest.MonkeyPatch) -> None:
    declare_topology = AsyncMock()
    monkeypatch.setattr(app.consumers.main, "declare_topology", declare_topology)

    async with TestRabbitBroker(broker), TestApp(app.consumers.main.app):
        declare_topology.assert_awaited_once()
