"""Add dual-channel OTP lifecycle state, optional email verification and 30-day sessions."""

from alembic import op
import sqlalchemy as sa


revision = "0010_dual_otp_sessions"
down_revision = "0009_spatial_vector_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    # Existing email accounts were created only after a successful email OTP.
    op.execute("UPDATE accounts SET email_verified_at = created_at WHERE email_normalized IS NOT NULL")

    op.add_column("auth_challenges", sa.Column("account_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_auth_challenges_account_id_accounts",
        "auth_challenges",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_auth_challenges_account_id", "auth_challenges", ["account_id"])
    op.add_column("auth_challenges", sa.Column("delivery_channel", sa.String(24), nullable=True))
    op.add_column("auth_challenges", sa.Column("delivery_status", sa.String(16), nullable=False, server_default="SENT"))
    op.add_column("auth_challenges", sa.Column("delivery_error_code", sa.String(48), nullable=True))
    op.add_column("auth_challenges", sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("auth_challenges", sa.Column("resend_count", sa.Integer(), nullable=False, server_default="0"))
    op.alter_column("auth_challenges", "delivery_status", server_default="PENDING")
    op.execute("""
        UPDATE auth_challenges
        SET last_sent_at = created_at,
            delivery_channel = CASE WHEN position('@' in contact_normalized) > 0 THEN 'email' ELSE 'sms_dnd' END
    """)
    op.drop_constraint("ck_auth_challenge_purpose", "auth_challenges", type_="check")
    op.create_check_constraint(
        "ck_auth_challenge_purpose",
        "auth_challenges",
        "purpose IN ('SIGN_IN', 'SIGN_UP', 'HANDOVER', 'OWNER_APPROVAL', 'EMAIL_VERIFY')",
    )
    op.create_check_constraint(
        "ck_auth_challenge_delivery_status",
        "auth_challenges",
        "delivery_status IN ('PENDING', 'SENT', 'FAILED')",
    )
    op.create_check_constraint(
        "ck_auth_challenge_delivery_channel",
        "auth_challenges",
        "delivery_channel IS NULL OR delivery_channel IN ('sms_dnd', 'whatsapp_otp', 'email', 'mock')",
    )
    op.create_check_constraint("ck_auth_challenge_resend_count", "auth_challenges", "resend_count >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_auth_challenge_resend_count", "auth_challenges", type_="check")
    op.drop_constraint("ck_auth_challenge_delivery_channel", "auth_challenges", type_="check")
    op.drop_constraint("ck_auth_challenge_delivery_status", "auth_challenges", type_="check")
    op.drop_constraint("ck_auth_challenge_purpose", "auth_challenges", type_="check")
    op.create_check_constraint(
        "ck_auth_challenge_purpose",
        "auth_challenges",
        "purpose IN ('SIGN_IN', 'SIGN_UP', 'HANDOVER', 'OWNER_APPROVAL')",
    )
    op.drop_column("auth_challenges", "resend_count")
    op.drop_column("auth_challenges", "last_sent_at")
    op.drop_column("auth_challenges", "delivery_error_code")
    op.drop_column("auth_challenges", "delivery_status")
    op.drop_column("auth_challenges", "delivery_channel")
    op.drop_index("ix_auth_challenges_account_id", table_name="auth_challenges")
    op.drop_constraint("fk_auth_challenges_account_id_accounts", "auth_challenges", type_="foreignkey")
    op.drop_column("auth_challenges", "account_id")
    op.drop_column("accounts", "email_verified_at")
