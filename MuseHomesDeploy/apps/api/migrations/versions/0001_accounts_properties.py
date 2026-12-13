"""Create the first account, property and review tables.

Revision ID: 0001_accounts_properties
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_accounts_properties"
down_revision = None
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", UUID, primary_key=True, nullable=False),
        sa.Column("full_name", sa.String(160), nullable=True),
        sa.Column("email_normalized", sa.String(254), nullable=True),
        sa.Column("phone_e164", sa.String(16), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("kyc_status", sa.String(24), nullable=False),
        sa.Column("bvn_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("email_normalized IS NOT NULL OR phone_e164 IS NOT NULL", name="ck_account_contact_required"),
        sa.CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'CLOSED')", name="ck_account_status"),
        sa.CheckConstraint("kyc_status IN ('UNVERIFIED', 'PENDING', 'VERIFIED', 'REJECTED')", name="ck_account_kyc_status"),
    )
    op.create_index("ix_accounts_email_normalized", "accounts", ["email_normalized"], unique=True)
    op.create_index("ix_accounts_phone_e164", "accounts", ["phone_e164"], unique=True)

    op.create_table(
        "account_roles",
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(24), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('TENANT', 'LANDLORD', 'ADMIN', 'LEGAL_OFFICER', 'FIELD_AGENT')", name="ck_account_role"),
    )

    op.create_table(
        "properties",
        sa.Column("id", UUID, primary_key=True, nullable=False),
        sa.Column("owner_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(140), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("property_type", sa.String(32), nullable=False),
        sa.Column("state", sa.String(80), nullable=False),
        sa.Column("city", sa.String(80), nullable=False),
        sa.Column("neighbourhood", sa.String(100), nullable=False),
        sa.Column("street_address_private", sa.Text(), nullable=True),
        sa.Column("ownership_document_object_key", sa.String(512), nullable=True),
        sa.Column("ownership_verified", sa.Boolean(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("bedrooms", sa.Integer(), nullable=False),
        sa.Column("bathrooms", sa.Integer(), nullable=False),
        sa.Column("rent_amount_ngn", sa.BigInteger(), nullable=False),
        sa.Column("rent_period", sa.String(16), nullable=False),
        sa.Column("deposit_ngn", sa.BigInteger(), nullable=True),
        sa.Column("service_charge_ngn", sa.BigInteger(), nullable=True),
        sa.Column("agreement_fee_ngn", sa.BigInteger(), nullable=True),
        sa.Column("other_charges_text", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(24), nullable=False),
        sa.Column("listing_status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("bedrooms >= 0 AND bathrooms >= 0", name="ck_property_room_counts"),
        sa.CheckConstraint("rent_amount_ngn > 0", name="ck_property_rent_positive"),
        sa.CheckConstraint("deposit_ngn IS NULL OR deposit_ngn >= 0", name="ck_property_deposit_nonnegative"),
        sa.CheckConstraint("service_charge_ngn IS NULL OR service_charge_ngn >= 0", name="ck_property_service_charge_nonnegative"),
        sa.CheckConstraint("agreement_fee_ngn IS NULL OR agreement_fee_ngn >= 0", name="ck_property_agreement_fee_nonnegative"),
        sa.CheckConstraint("rent_period IN ('YEARLY', 'SIX_MONTHLY', 'QUARTERLY', 'MONTHLY')", name="ck_property_rent_period"),
        sa.CheckConstraint("review_status IN ('DRAFT', 'SUBMITTED', 'IN_REVIEW', 'CHANGES_REQUESTED', 'APPROVED', 'REJECTED')", name="ck_property_review_status"),
        sa.CheckConstraint("listing_status IN ('AVAILABLE', 'RESERVED', 'RENTED', 'WITHDRAWN')", name="ck_property_listing_status"),
    )
    op.create_index("ix_properties_owner_id", "properties", ["owner_id"])
    op.create_index("ix_properties_city", "properties", ["city"])
    op.create_index("ix_properties_neighbourhood", "properties", ["neighbourhood"])
    op.create_index("ix_properties_review_status", "properties", ["review_status"])
    op.create_index("ix_properties_listing_status", "properties", ["listing_status"])
    op.create_index("ix_public_property_search", "properties", ["review_status", "listing_status", "city", "rent_amount_ngn"])

    op.create_table(
        "property_media",
        sa.Column("id", UUID, primary_key=True, nullable=False),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("perceptual_hash", sa.String(16), nullable=True, unique=True),
        sa.Column("watermark_detected", sa.Boolean(), nullable=False),
        sa.Column("ai_extracted_tags", sa.JSON(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_cover", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("object_key", name="uq_property_media_object_key"),
    )
    op.create_index("ix_property_media_property_id", "property_media", ["property_id"])

    op.create_table(
        "listing_reviews",
        sa.Column("id", UUID, primary_key=True, nullable=False),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", UUID, sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_status", sa.String(24), nullable=True),
        sa.Column("to_status", sa.String(24), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_listing_reviews_property_id", "listing_reviews", ["property_id"])


def downgrade() -> None:
    op.drop_index("ix_listing_reviews_property_id", table_name="listing_reviews")
    op.drop_table("listing_reviews")
    op.drop_index("ix_property_media_property_id", table_name="property_media")
    op.drop_table("property_media")
    op.drop_index("ix_public_property_search", table_name="properties")
    op.drop_index("ix_properties_listing_status", table_name="properties")
    op.drop_index("ix_properties_review_status", table_name="properties")
    op.drop_index("ix_properties_neighbourhood", table_name="properties")
    op.drop_index("ix_properties_city", table_name="properties")
    op.drop_index("ix_properties_owner_id", table_name="properties")
    op.drop_table("properties")
    op.drop_table("account_roles")
    op.drop_index("ix_accounts_phone_e164", table_name="accounts")
    op.drop_index("ix_accounts_email_normalized", table_name="accounts")
    op.drop_table("accounts")

