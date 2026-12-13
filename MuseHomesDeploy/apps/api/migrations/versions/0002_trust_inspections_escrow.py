"""Add verification, AI job, inspection, agreement, escrow and audit records.

Revision ID: 0002_trust_inspections_escrow
Revises: 0001_accounts_properties
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_trust_inspections_escrow"
down_revision = "0001_accounts_properties"
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "identity_verifications",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("verification_type", sa.String(24), nullable=False),
        sa.Column("provider", sa.String(48), nullable=False),
        sa.Column("provider_reference", sa.String(160)),
        sa.Column("identity_hmac", sa.String(128)),
        sa.Column("private_document_object_key", sa.String(512)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("verification_type IN ('NIN', 'BVN', 'SELFIE_LIVENESS', 'OWNER_AUTHORITY')", name="ck_identity_verification_type"),
        sa.CheckConstraint("status IN ('PENDING', 'VERIFIED', 'REJECTED', 'EXPIRED', 'MANUAL_REVIEW')", name="ck_identity_verification_status"),
    )
    op.create_index("ix_identity_verifications_account_id", "identity_verifications", ["account_id"])

    op.create_table(
        "ai_analysis_jobs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_id", UUID, sa.ForeignKey("property_media.id", ondelete="SET NULL")),
        sa.Column("job_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(48)),
        sa.Column("model_version", sa.String(128)),
        sa.Column("result_json", sa.JSON()),
        sa.Column("safe_failure_code", sa.String(64)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("job_type IN ('MEDIA_GUARD', 'FEATURE_TAGGING', 'OWNERSHIP_OCR', 'VIDEO_CONDITION')", name="ck_ai_job_type"),
        sa.CheckConstraint("status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'REVIEW_REQUIRED', 'FAILED')", name="ck_ai_job_status"),
    )
    op.create_index("ix_ai_analysis_jobs_property_id", "ai_analysis_jobs", ["property_id"])
    op.create_index("ix_ai_analysis_jobs_media_id", "ai_analysis_jobs", ["media_id"])
    op.create_index("ix_ai_analysis_jobs_status", "ai_analysis_jobs", ["status"])

    op.create_table(
        "inspection_bookings",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tenant_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True)),
        sa.Column("address_revealed_at", sa.DateTime(timezone=True)),
        sa.Column("attendance_code_hash", sa.String(128)),
        sa.Column("cancelled_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("mode IN ('IN_PERSON', 'VIDEO')", name="ck_inspection_mode"),
        sa.CheckConstraint("status IN ('REQUESTED', 'SCHEDULED', 'COMPLETED', 'CANCELLED', 'NO_SHOW', 'DISPUTED')", name="ck_inspection_status"),
    )
    op.create_index("ix_inspection_bookings_property_id", "inspection_bookings", ["property_id"])
    op.create_index("ix_inspection_bookings_tenant_id", "inspection_bookings", ["tenant_id"])
    op.create_index("ix_inspection_bookings_status", "inspection_bookings", ["status"])

    op.create_table(
        "inspection_pass_entries",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("inspection_id", UUID, sa.ForeignKey("inspection_bookings.id", ondelete="RESTRICT")),
        sa.Column("entry_type", sa.String(16), nullable=False),
        sa.Column("pass_units", sa.Integer(), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("provider_reference", sa.String(160), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("entry_type IN ('PURCHASE', 'USE', 'REFUND', 'LEASE_CREDIT', 'ADJUSTMENT')", name="ck_inspection_pass_entry_type"),
        sa.CheckConstraint("pass_units > 0 AND amount_kobo >= 0", name="ck_inspection_pass_positive"),
    )
    op.create_index("ix_inspection_pass_entries_account_id", "inspection_pass_entries", ["account_id"])

    op.create_table(
        "tenancy_agreements",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tenant_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("landlord_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("state_name", sa.String(40), nullable=False),
        sa.Column("template_version", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("terms_json", sa.JSON(), nullable=False),
        sa.Column("pdf_object_key", sa.String(512)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('DRAFT', 'AWAITING_SIGNATURES', 'SIGNED', 'AWAITING_FUNDING', 'ACTIVE', 'ENDED', 'VOID')", name="ck_agreement_status"),
    )
    op.create_index("ix_tenancy_agreements_property_id", "tenancy_agreements", ["property_id"])
    op.create_index("ix_tenancy_agreements_tenant_id", "tenancy_agreements", ["tenant_id"])
    op.create_index("ix_tenancy_agreements_landlord_id", "tenancy_agreements", ["landlord_id"])
    op.create_index("ix_tenancy_agreements_status", "tenancy_agreements", ["status"])

    op.create_table(
        "escrow_cases",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("agreement_id", UUID, sa.ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("rent_amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("platform_fee_kobo", sa.BigInteger(), nullable=False),
        sa.Column("inventory_lock_expires_at", sa.DateTime(timezone=True)),
        sa.Column("funded_at", sa.DateTime(timezone=True)),
        sa.Column("handover_otp_hash", sa.String(128)),
        sa.Column("handover_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("dispute_opened_at", sa.DateTime(timezone=True)),
        sa.Column("release_after", sa.DateTime(timezone=True)),
        sa.Column("released_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("state IN ('CREATED', 'LOCKED_IN_ESCROW', 'FUNDS_HELD_IN_ESCROW', 'HANDOVER_PENDING', 'DISPUTED', 'RELEASE_PENDING', 'RELEASED_TO_LANDLORD', 'REFUNDED', 'CANCELLED')", name="ck_escrow_state"),
        sa.CheckConstraint("rent_amount_kobo > 0 AND platform_fee_kobo >= 0", name="ck_escrow_amounts"),
    )
    op.create_index("ix_escrow_cases_state", "escrow_cases", ["state"])

    op.create_table(
        "ledger_batches",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("escrow_case_id", UUID, sa.ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("event_type IN ('FUNDING', 'PLATFORM_FEE', 'PAYOUT', 'REFUND', 'PASS_PURCHASE', 'PASS_CREDIT')", name="ck_ledger_batch_event_type"),
        sa.CheckConstraint("status IN ('DRAFT', 'POSTED', 'VOID')", name="ck_ledger_batch_status"),
    )
    op.create_index("ix_ledger_batches_escrow_case_id", "ledger_batches", ["escrow_case_id"])

    op.create_table(
        "financial_ledger_entries",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("batch_id", UUID, sa.ForeignKey("ledger_batches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("escrow_case_id", UUID, sa.ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("entry_type", sa.String(24), nullable=False),
        sa.Column("account_code", sa.String(40), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("provider_reference", sa.String(160), unique=True),
        sa.Column("provider_event_id", sa.String(160), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("entry_type IN ('RENT_COLLECTION', 'PLATFORM_FEE', 'PAYOUT', 'REFUND', 'INSPECTION_PASS', 'PASS_CREDIT')", name="ck_financial_ledger_entry_type"),
        sa.CheckConstraint("direction IN ('DEBIT', 'CREDIT')", name="ck_financial_ledger_direction"),
        sa.CheckConstraint("amount_kobo > 0", name="ck_financial_ledger_amount_positive"),
    )
    op.create_index("ix_financial_ledger_entries_batch_id", "financial_ledger_entries", ["batch_id"])
    op.create_index("ix_financial_ledger_entries_escrow_case_id", "financial_ledger_entries", ["escrow_case_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("actor_id", UUID, sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.String(80), nullable=False),
        sa.Column("detail_json", sa.JSON(), nullable=False),
        sa.Column("request_id", sa.String(80)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_actor_id", "audit_events", ["actor_id"])
    op.create_index("ix_audit_events_request_id", "audit_events", ["request_id"])
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_created_at", table_name="audit_events")
    op.drop_index("ix_audit_events_request_id", table_name="audit_events")
    op.drop_index("ix_audit_events_actor_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_financial_ledger_entries_batch_id", table_name="financial_ledger_entries")
    op.drop_index("ix_financial_ledger_entries_escrow_case_id", table_name="financial_ledger_entries")
    op.drop_table("financial_ledger_entries")
    op.drop_index("ix_ledger_batches_escrow_case_id", table_name="ledger_batches")
    op.drop_table("ledger_batches")
    op.drop_index("ix_escrow_cases_state", table_name="escrow_cases")
    op.drop_table("escrow_cases")
    op.drop_index("ix_tenancy_agreements_status", table_name="tenancy_agreements")
    op.drop_index("ix_tenancy_agreements_landlord_id", table_name="tenancy_agreements")
    op.drop_index("ix_tenancy_agreements_tenant_id", table_name="tenancy_agreements")
    op.drop_index("ix_tenancy_agreements_property_id", table_name="tenancy_agreements")
    op.drop_table("tenancy_agreements")
    op.drop_index("ix_inspection_pass_entries_account_id", table_name="inspection_pass_entries")
    op.drop_table("inspection_pass_entries")
    op.drop_index("ix_inspection_bookings_status", table_name="inspection_bookings")
    op.drop_index("ix_inspection_bookings_tenant_id", table_name="inspection_bookings")
    op.drop_index("ix_inspection_bookings_property_id", table_name="inspection_bookings")
    op.drop_table("inspection_bookings")
    op.drop_index("ix_ai_analysis_jobs_status", table_name="ai_analysis_jobs")
    op.drop_index("ix_ai_analysis_jobs_media_id", table_name="ai_analysis_jobs")
    op.drop_index("ix_ai_analysis_jobs_property_id", table_name="ai_analysis_jobs")
    op.drop_table("ai_analysis_jobs")
    op.drop_index("ix_identity_verifications_account_id", table_name="identity_verifications")
    op.drop_table("identity_verifications")

