"""Add OTP challenge/session records and moderated conversations.

Revision ID: 0003_auth_and_messaging
Revises: 0002_trust_inspections_escrow
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_auth_and_messaging"
down_revision = "0002_trust_inspections_escrow"
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "auth_challenges",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("contact_normalized", sa.String(254), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("purpose IN ('SIGN_IN', 'HANDOVER', 'OWNER_APPROVAL')", name="ck_auth_challenge_purpose"),
        sa.CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_auth_challenge_attempts"),
    )
    op.create_index("ix_auth_challenges_contact_normalized", "auth_challenges", ["contact_normalized"])
    op.create_index("ix_auth_challenges_expires_at", "auth_challenges", ["expires_at"])

    op.create_table(
        "user_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_account_id", "user_sessions", ["account_id"])
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])

    op.create_table(
        "message_threads",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tenant_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("landlord_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('OPEN', 'CLOSED', 'FLAGGED')", name="ck_message_thread_status"),
        sa.UniqueConstraint("property_id", "tenant_id", "landlord_id", name="uq_message_thread_participants"),
    )
    op.create_index("ix_message_threads_property_id", "message_threads", ["property_id"])
    op.create_index("ix_message_threads_tenant_id", "message_threads", ["tenant_id"])
    op.create_index("ix_message_threads_landlord_id", "message_threads", ["landlord_id"])

    op.create_table(
        "messages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("thread_id", UUID, sa.ForeignKey("message_threads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("moderation_status", sa.String(20), nullable=False),
        sa.Column("moderation_signals", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("moderation_status IN ('PENDING', 'ALLOWED', 'REDACTED', 'HELD_FOR_REVIEW')", name="ck_message_moderation_status"),
        sa.CheckConstraint("length(body_text) <= 5000", name="ck_message_body_length"),
    )
    op.create_index("ix_messages_thread_id", "messages", ["thread_id"])
    op.create_index("ix_messages_sender_id", "messages", ["sender_id"])


def downgrade() -> None:
    op.drop_index("ix_messages_sender_id", table_name="messages")
    op.drop_index("ix_messages_thread_id", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_message_threads_landlord_id", table_name="message_threads")
    op.drop_index("ix_message_threads_tenant_id", table_name="message_threads")
    op.drop_index("ix_message_threads_property_id", table_name="message_threads")
    op.drop_table("message_threads")
    op.drop_index("ix_user_sessions_expires_at", table_name="user_sessions")
    op.drop_index("ix_user_sessions_account_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_index("ix_auth_challenges_expires_at", table_name="auth_challenges")
    op.drop_index("ix_auth_challenges_contact_normalized", table_name="auth_challenges")
    op.drop_table("auth_challenges")

