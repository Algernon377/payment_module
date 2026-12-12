from app.db.models.outbox_model import OutboxModel
from app.db.models.payment_model import PaymentModel


def test_payments_columns() -> None:
    columns = {column.name for column in PaymentModel.__table__.columns}

    assert columns == {
        "id",
        "amount",
        "currency",
        "description",
        "metadata",
        "status",
        "idempotency_key",
        "webhook_url",
        "created_at",
        "processed_at",
        "webhook_sent_at",
    }


def test_idempotency_key_is_unique() -> None:
    assert PaymentModel.__table__.c.idempotency_key.unique is True


def test_outbox_columns() -> None:
    columns = {column.name for column in OutboxModel.__table__.columns}

    assert columns == {"id", "event_type", "payload", "created_at", "published_at"}


def test_outbox_has_index_for_unpublished_events() -> None:
    index_names = {index.name for index in OutboxModel.__table__.indexes}

    assert "ix_outbox_unpublished" in index_names
