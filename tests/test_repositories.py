import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.dialects import postgresql

from app.db.repositories.outbox_repository import OutboxRepository
from app.db.repositories.payment_repository import PaymentRepository


def sent_sql(session_method: AsyncMock) -> str:
    statement = session_method.call_args.args[0]
    return str(statement.compile(dialect=postgresql.dialect()))


async def test_create_if_new_ignores_duplicate_idempotency_key() -> None:
    session = AsyncMock()
    values = {
        "amount": Decimal("10.00"),
        "currency": "RUB",
        "description": "Test",
        "metadata_": {},
        "idempotency_key": "key-1",
        "webhook_url": "https://example.com/webhook",
    }

    await PaymentRepository(session).create_if_new(values)

    sql = sent_sql(session.scalar)
    assert "ON CONFLICT (idempotency_key) DO NOTHING" in sql
    assert sql.startswith("INSERT INTO payments (id, amount, currency, description, metadata,")


async def test_get_for_update_locks_payment_row() -> None:
    session = AsyncMock()

    await PaymentRepository(session).get_for_update(uuid.uuid4())

    assert sent_sql(session.scalar).endswith("FOR UPDATE")


async def test_get_does_not_lock_payment_row() -> None:
    session = AsyncMock()

    await PaymentRepository(session).get(uuid.uuid4())

    assert "FOR UPDATE" not in sent_sql(session.scalar)


async def test_unpublished_events_are_taken_with_skip_locked() -> None:
    session = AsyncMock()
    session.scalars.return_value = MagicMock()

    await OutboxRepository(session).get_unpublished_for_update(limit=50)

    sql = sent_sql(session.scalars)
    assert "published_at IS NULL" in sql
    assert sql.endswith("FOR UPDATE SKIP LOCKED")


def test_add_puts_event_into_session() -> None:
    session = MagicMock()

    event = OutboxRepository(session).add("payment.created", {"payment_id": "1"})

    session.add.assert_called_once_with(event)
    assert event.event_type == "payment.created"
    assert event.payload == {"payment_id": "1"}
