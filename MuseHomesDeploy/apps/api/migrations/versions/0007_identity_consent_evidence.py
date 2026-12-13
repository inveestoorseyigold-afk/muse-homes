"""Record specific identity-check consent and minimal provider evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0007_identity_consent_evidence"
down_revision = "0006_immutable_balanced_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("identity_verifications", sa.Column("consented_at", sa.DateTime(timezone=True)))
    op.add_column("identity_verifications", sa.Column("consent_version", sa.String(40)))
    op.add_column("identity_verifications", sa.Column("result_summary", sa.JSON(), nullable=False, server_default="{}"))
    op.alter_column("identity_verifications", "result_summary", server_default=None)


def downgrade() -> None:
    op.drop_column("identity_verifications", "result_summary")
    op.drop_column("identity_verifications", "consent_version")
    op.drop_column("identity_verifications", "consented_at")
