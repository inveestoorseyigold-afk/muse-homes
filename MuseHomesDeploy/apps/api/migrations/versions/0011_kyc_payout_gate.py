"""Add post-payment identity attempts and landlord manual-settlement payout state."""
from alembic import op
import sqlalchemy as sa

revision = "0011_kyc_payout_gate"
down_revision = "0010_dual_otp_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("owner_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("identity_verifications", sa.Column("verification_purpose", sa.String(24), nullable=False, server_default="TENANT"))
    op.add_column("identity_verifications", sa.Column("automated_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("identity_verifications", sa.Column("manual_review_locked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("identity_verifications", sa.Column("source_reference", sa.String(80), nullable=True))
    op.create_check_constraint("ck_identity_verification_purpose", "identity_verifications", "verification_purpose IN ('TENANT', 'LANDLORD')")
    op.create_check_constraint("ck_identity_automated_attempts", "identity_verifications", "automated_attempts BETWEEN 0 AND 2")
    op.alter_column("identity_verifications", "verification_purpose", server_default=None)
    op.alter_column("identity_verifications", "automated_attempts", server_default=None)

    op.create_table(
        "landlord_payout_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("account_id", sa.Uuid(as_uuid=True), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("bank_code", sa.String(8), nullable=False),
        sa.Column("account_number_hmac", sa.String(64), nullable=False),
        sa.Column("account_name_match", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("provider_reference", sa.String(160)),
        sa.Column("subaccount_code", sa.String(80), unique=True),
        sa.Column("settlement_schedule", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("verification_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("manual_review_locked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("settlement_schedule = 'manual'", name="ck_landlord_payout_manual_settlement"),
        sa.CheckConstraint("status IN ('PENDING', 'VERIFIED', 'MANUAL_REVIEW')", name="ck_landlord_payout_status"),
        sa.CheckConstraint("verification_attempts BETWEEN 0 AND 2", name="ck_landlord_payout_attempts"),
    )
    op.create_index("ix_landlord_payout_profiles_account_id", "landlord_payout_profiles", ["account_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_landlord_payout_profiles_account_id", table_name="landlord_payout_profiles")
    op.drop_table("landlord_payout_profiles")
    op.drop_constraint("ck_identity_automated_attempts", "identity_verifications", type_="check")
    op.drop_constraint("ck_identity_verification_purpose", "identity_verifications", type_="check")
    op.drop_column("identity_verifications", "source_reference")
    op.drop_column("identity_verifications", "manual_review_locked_at")
    op.drop_column("identity_verifications", "automated_attempts")
    op.drop_column("identity_verifications", "verification_purpose")
    op.drop_column("accounts", "owner_verified_at")
