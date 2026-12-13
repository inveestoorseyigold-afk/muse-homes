"""Support OTP signup and accounts awaiting identity verification."""
from alembic import op
import sqlalchemy as sa

revision = "0008_otp_auth_lifecycle"
down_revision = "0007_identity_consent_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_account_status", "accounts", type_="check")
    op.create_check_constraint(
        "ck_account_status",
        "accounts",
        "status IN ('PENDING_VERIFICATION', 'ACTIVE', 'SUSPENDED', 'CLOSED')",
    )
    op.drop_constraint("ck_auth_challenge_purpose", "auth_challenges", type_="check")
    op.create_check_constraint(
        "ck_auth_challenge_purpose",
        "auth_challenges",
        "purpose IN ('SIGN_IN', 'SIGN_UP', 'HANDOVER', 'OWNER_APPROVAL')",
    )
    op.add_column("auth_challenges", sa.Column("signup_full_name", sa.String(160)))
    op.add_column("auth_challenges", sa.Column("signup_role", sa.String(24)))
    op.add_column("auth_challenges", sa.Column("delivery_reference", sa.String(160)))
    op.create_check_constraint(
        "ck_auth_challenge_signup_role",
        "auth_challenges",
        "signup_role IS NULL OR signup_role IN ('TENANT', 'LANDLORD')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_auth_challenge_signup_role", "auth_challenges", type_="check")
    op.drop_column("auth_challenges", "delivery_reference")
    op.drop_column("auth_challenges", "signup_role")
    op.drop_column("auth_challenges", "signup_full_name")
    op.drop_constraint("ck_auth_challenge_purpose", "auth_challenges", type_="check")
    op.create_check_constraint(
        "ck_auth_challenge_purpose",
        "auth_challenges",
        "purpose IN ('SIGN_IN', 'HANDOVER', 'OWNER_APPROVAL')",
    )
    op.drop_constraint("ck_account_status", "accounts", type_="check")
    op.create_check_constraint(
        "ck_account_status",
        "accounts",
        "status IN ('ACTIVE', 'SUSPENDED', 'CLOSED')",
    )
