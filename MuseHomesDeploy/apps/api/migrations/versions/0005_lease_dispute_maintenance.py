"""Add signature, dispute, condition, maintenance and renewal records.

Revision ID: 0005_lease_dispute_maintenance
Revises: 0004_payment_webhook_inbox
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_lease_dispute_maintenance"
down_revision = "0004_payment_webhook_inbox"
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "agreement_signatures",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("agreement_id", UUID, sa.ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("signer_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("signer_role", sa.String(20), nullable=False),
        sa.Column("document_sha256", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(48), nullable=False),
        sa.Column("provider_signature_reference", sa.String(160), unique=True),
        sa.Column("signed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("signer_role IN ('TENANT', 'LANDLORD')", name="ck_agreement_signer_role"),
        sa.UniqueConstraint("agreement_id", "signer_id", name="uq_agreement_signer_once"),
    )
    op.create_index("ix_agreement_signatures_agreement_id", "agreement_signatures", ["agreement_id"])
    op.create_index("ix_agreement_signatures_signer_id", "agreement_signatures", ["signer_id"])

    op.create_table(
        "dispute_cases",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("escrow_case_id", UUID, sa.ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("opened_by", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence_object_keys", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.Column("resolved_by", UUID, sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('OPEN', 'UNDER_REVIEW', 'WAITING_FOR_EVIDENCE', 'RESOLVED', 'CLOSED')", name="ck_dispute_status"),
    )
    op.create_index("ix_dispute_cases_escrow_case_id", "dispute_cases", ["escrow_case_id"])
    op.create_index("ix_dispute_cases_status", "dispute_cases", ["status"])

    op.create_table(
        "condition_reports",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("inspection_id", UUID, sa.ForeignKey("inspection_bookings.id", ondelete="RESTRICT")),
        sa.Column("created_by", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("video_object_key", sa.String(512)),
        sa.Column("video_sha256", sa.String(64)),
        sa.Column("report_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('PROCESSING', 'READY_FOR_REVIEW', 'CONFIRMED', 'DISPUTED', 'FAILED')", name="ck_condition_report_status"),
    )
    op.create_index("ix_condition_reports_property_id", "condition_reports", ["property_id"])
    op.create_index("ix_condition_reports_inspection_id", "condition_reports", ["inspection_id"])

    op.create_table(
        "maintenance_requests",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agreement_id", UUID, sa.ForeignKey("tenancy_agreements.id", ondelete="RESTRICT")),
        sa.Column("tenant_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("issue_category", sa.String(48), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("voice_note_object_key", sa.String(512)),
        sa.Column("triage_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("assigned_vendor_reference", sa.String(160)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('OPEN', 'TRIAGE', 'WAITING_FOR_OWNER', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')", name="ck_maintenance_status"),
    )
    op.create_index("ix_maintenance_requests_property_id", "maintenance_requests", ["property_id"])
    op.create_index("ix_maintenance_requests_agreement_id", "maintenance_requests", ["agreement_id"])
    op.create_index("ix_maintenance_requests_tenant_id", "maintenance_requests", ["tenant_id"])
    op.create_index("ix_maintenance_requests_status", "maintenance_requests", ["status"])

    op.create_table(
        "lease_renewals",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("agreement_id", UUID, sa.ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("offered_rent_ngn", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("tenant_responded_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("offered_rent_ngn > 0", name="ck_lease_renewal_rent_positive"),
        sa.CheckConstraint("status IN ('DRAFT', 'OFFERED', 'ACCEPTED', 'DECLINED', 'EXPIRED')", name="ck_lease_renewal_status"),
    )
    op.create_index("ix_lease_renewals_agreement_id", "lease_renewals", ["agreement_id"])
    op.create_index("ix_lease_renewals_status", "lease_renewals", ["status"])


def downgrade() -> None:
    op.drop_index("ix_lease_renewals_status", table_name="lease_renewals")
    op.drop_index("ix_lease_renewals_agreement_id", table_name="lease_renewals")
    op.drop_table("lease_renewals")
    op.drop_index("ix_maintenance_requests_status", table_name="maintenance_requests")
    op.drop_index("ix_maintenance_requests_tenant_id", table_name="maintenance_requests")
    op.drop_index("ix_maintenance_requests_agreement_id", table_name="maintenance_requests")
    op.drop_index("ix_maintenance_requests_property_id", table_name="maintenance_requests")
    op.drop_table("maintenance_requests")
    op.drop_index("ix_condition_reports_inspection_id", table_name="condition_reports")
    op.drop_index("ix_condition_reports_property_id", table_name="condition_reports")
    op.drop_table("condition_reports")
    op.drop_index("ix_dispute_cases_status", table_name="dispute_cases")
    op.drop_index("ix_dispute_cases_escrow_case_id", table_name="dispute_cases")
    op.drop_table("dispute_cases")
    op.drop_index("ix_agreement_signatures_signer_id", table_name="agreement_signatures")
    op.drop_index("ix_agreement_signatures_agreement_id", table_name="agreement_signatures")
    op.drop_table("agreement_signatures")

