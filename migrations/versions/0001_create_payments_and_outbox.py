"""create payments and outbox

Revision ID: 0001
Revises:
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the payments and outbox tables."""
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False, comment="Payment identifier"),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False, comment="Payment amount"),
        sa.Column("currency", sa.String(3), nullable=False, comment="Currency code: RUB, USD or EUR"),
        sa.Column("description", sa.Text(), nullable=False, comment="Free-form payment description"),
        sa.Column(
            "metadata",
            postgresql.JSONB(),
            nullable=False,
            comment="Arbitrary client data attached to the payment",
        ),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            comment="Processing status: pending, succeeded or failed",
        ),
        sa.Column(
            "idempotency_key",
            sa.String(255),
            nullable=False,
            comment="Client key that protects from duplicate payments",
        ),
        sa.Column("webhook_url", sa.Text(), nullable=False, comment="URL notified about the processing result"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When the payment was accepted",
        ),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the gateway returned the result",
        ),
        sa.Column(
            "webhook_sent_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the webhook was delivered",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        comment="Payments accepted for processing",
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.Uuid(), nullable=False, comment="Event identifier, also used as the message id"),
        sa.Column("event_type", sa.String(64), nullable=False, comment="Event name, e.g. payment.created"),
        sa.Column("payload", postgresql.JSONB(), nullable=False, comment="Event body published to the broker"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When the event was written",
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the event was published, NULL while it is pending",
        ),
        sa.PrimaryKeyConstraint("id"),
        comment="Events waiting to be published to the broker",
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox",
        ["created_at"],
        postgresql_where=sa.text("published_at IS NULL"),
    )


def downgrade() -> None:
    """Drop the payments and outbox tables."""
    op.drop_index("ix_outbox_unpublished", table_name="outbox")
    op.drop_table("outbox")
    op.drop_table("payments")
