"""Add a minimal, idempotent provider event inbox.

Revision ID: 0004_payment_webhook_inbox
Revises: 0003_auth_and_messaging
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_payment_webhook_inbox"
down_revision = "0003_auth_and_messaging"
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "payment_webhook_events",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_event_id", sa.String(160), nullable=False, unique=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('RECEIVED', 'PROCESSED', 'IGNORED', 'FAILED')", name="ck_payment_webhook_status"),
    )
    op.create_index("ix_payment_webhook_events_status", "payment_webhook_events", ["status"])


def downgrade() -> None:
    op.drop_index("ix_payment_webhook_events_status", table_name="payment_webhook_events")
    op.drop_table("payment_webhook_events")

