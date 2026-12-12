from typing import Any

from faststream.rabbit import Channel, ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from app.config import settings

PAYMENTS_EXCHANGE = "payments"
DLX_EXCHANGE = "payments.dlx"
NEW_QUEUE = "payments.new"
DLQ_QUEUE = "payments.dlq"
ATTEMPT_HEADER = "x-attempt"
RETRY_DELAY_MULTIPLIER = 5


def retry_queue_name(failed_attempt: int) -> str:
    """Return the name of the waiting queue used after the given failed attempt."""
    return f"payments.retry.{failed_attempt}"


def retry_delay_seconds(failed_attempt: int) -> int:
    """Return the exponential delay before the next attempt; by default 5 s after the first failure, then 25 s."""
    return settings.retry_base_delay_seconds * RETRY_DELAY_MULTIPLIER ** (failed_attempt - 1)


broker = RabbitBroker(
    settings.rabbit_url,
    default_channel=Channel(prefetch_count=settings.consumer_prefetch, on_return_raises=True),
)

payments_exchange = RabbitExchange(PAYMENTS_EXCHANGE, type=ExchangeType.DIRECT, durable=True)
dlx_exchange = RabbitExchange(DLX_EXCHANGE, type=ExchangeType.DIRECT, durable=True)

new_queue = RabbitQueue(
    NEW_QUEUE,
    durable=True,
    arguments={
        "x-dead-letter-exchange": DLX_EXCHANGE,
        "x-dead-letter-routing-key": DLQ_QUEUE,
    },
)
dlq_queue = RabbitQueue(DLQ_QUEUE, durable=True)
retry_queues = [
    RabbitQueue(
        retry_queue_name(failed_attempt),
        durable=True,
        arguments={
            "x-message-ttl": retry_delay_seconds(failed_attempt) * 1000,
            "x-dead-letter-exchange": PAYMENTS_EXCHANGE,
            "x-dead-letter-routing-key": NEW_QUEUE,
        },
    )
    for failed_attempt in range(1, settings.max_attempts)
]


async def declare_topology() -> None:
    """Declare exchanges, queues and bindings used by the service."""
    exchange = await broker.declare_exchange(payments_exchange)
    dlx = await broker.declare_exchange(dlx_exchange)

    queue = await broker.declare_queue(new_queue)
    await queue.bind(exchange, routing_key=NEW_QUEUE)

    dlq = await broker.declare_queue(dlq_queue)
    await dlq.bind(dlx, routing_key=DLQ_QUEUE)

    for retry_queue in retry_queues:
        await broker.declare_queue(retry_queue)


async def publish_payment_event(payload: dict[str, Any], message_id: str) -> None:
    """Publish a new payment event to the main queue as the first attempt."""
    await broker.publish(
        payload,
        exchange=payments_exchange,
        routing_key=NEW_QUEUE,
        message_id=message_id,
        persist=True,
        headers={ATTEMPT_HEADER: 1},
    )


async def publish_to_retry_queue(body: bytes, message_id: str | None, failed_attempt: int) -> None:
    """Put a failed message into the waiting queue; it returns to the main queue as the next attempt."""
    await broker.publish(
        body,
        queue=retry_queue_name(failed_attempt),
        message_id=message_id,
        persist=True,
        headers={ATTEMPT_HEADER: failed_attempt + 1},
    )
