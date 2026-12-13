"""Add spatial and semantic search, payment attempts, handover OTPs and media audits."""

from alembic import op
import sqlalchemy as sa


revision = "0009_spatial_vector_core"
down_revision = "0008_otp_auth_lifecycle"
branch_labels = None
depends_on = None

UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    # Installed in the project database image; enabling extensions is idempotent.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column("properties", sa.Column("location", sa.Text(), nullable=True))
    op.execute("ALTER TABLE properties ALTER COLUMN location TYPE geography(POINT,4326) USING NULL")
    op.execute("""
        UPDATE properties
        SET location = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
        WHERE latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180
    """)
    op.execute("CREATE INDEX ix_properties_location_gist ON properties USING GIST (location)")
    op.execute("""
        CREATE FUNCTION sync_property_geography() RETURNS trigger AS $$
        BEGIN
            IF NEW.latitude IS NOT NULL AND NEW.longitude IS NOT NULL
               AND NEW.latitude BETWEEN -90 AND 90 AND NEW.longitude BETWEEN -180 AND 180 THEN
                NEW.location := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
            ELSE
                NEW.location := NULL;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trg_properties_sync_geography
        BEFORE INSERT OR UPDATE OF latitude, longitude ON properties
        FOR EACH ROW EXECUTE FUNCTION sync_property_geography()
    """)

    op.create_table(
        "property_search_embeddings",
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("embedding", sa.Text(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("dimensions > 0", name="ck_property_embedding_dimensions"),
    )
    op.execute("ALTER TABLE property_search_embeddings ALTER COLUMN embedding TYPE vector USING embedding::vector")
    op.execute("""
        ALTER TABLE property_search_embeddings
        ADD CONSTRAINT ck_property_embedding_vector_dimensions
        CHECK (vector_dims(embedding) = dimensions)
    """)

    op.create_table(
        "escrow_transactions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("escrow_case_id", UUID, sa.ForeignKey("escrow_cases.id", ondelete="RESTRICT")),
        sa.Column("inspection_id", UUID, sa.ForeignKey("inspection_bookings.id", ondelete="RESTRICT")),
        sa.Column("payment_kind", sa.String(24), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_reference", sa.String(160), unique=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("provider_event_id", sa.String(160), unique=True),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("payment_kind IN ('INSPECTION_PASS', 'RENT_ESCROW', 'REFUND')", name="ck_escrow_transaction_kind"),
        sa.CheckConstraint("status IN ('INITIATED', 'PENDING', 'VERIFIED', 'FAILED', 'REVERSED')", name="ck_escrow_transaction_status"),
        sa.CheckConstraint("amount_kobo > 0 AND currency = 'NGN'", name="ck_escrow_transaction_amount"),
        sa.CheckConstraint("(escrow_case_id IS NOT NULL) OR (inspection_id IS NOT NULL)", name="ck_escrow_transaction_target"),
    )
    op.create_index("ix_escrow_transactions_account_id", "escrow_transactions", ["account_id"])
    op.create_index("ix_escrow_transactions_escrow_case_id", "escrow_transactions", ["escrow_case_id"])
    op.create_index("ix_escrow_transactions_inspection_id", "escrow_transactions", ["inspection_id"])
    op.create_index("ix_escrow_transactions_status", "escrow_transactions", ["status"])

    op.create_table(
        "handover_otps",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("escrow_case_id", UUID, sa.ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("recipient_account_id", UUID, sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_handover_otp_attempts"),
    )
    op.create_index("ix_handover_otps_escrow_case_id", "handover_otps", ["escrow_case_id"])
    op.create_index("ix_handover_otps_recipient_account_id", "handover_otps", ["recipient_account_id"])
    op.create_index("ix_handover_otps_expires_at", "handover_otps", ["expires_at"])
    op.create_index("ix_handover_otp_active", "handover_otps", ["escrow_case_id", "recipient_account_id", "consumed_at"])
    op.create_index(
        "uq_handover_otp_one_active",
        "handover_otps",
        ["escrow_case_id", "recipient_account_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    op.create_table(
        "media_audits",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("property_id", UUID, sa.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_id", UUID, sa.ForeignKey("property_media.id", ondelete="SET NULL")),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("perceptual_hash", sa.String(128)),
        sa.Column("provider", sa.String(48)),
        sa.Column("model_version", sa.String(128)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("result_summary", sa.JSON(), nullable=False),
        sa.Column("reviewed_by", UUID, sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REVIEW_REQUIRED', 'REJECTED', 'FAILED')", name="ck_media_audit_status"),
    )
    op.create_index("ix_media_audits_property_id", "media_audits", ["property_id"])
    op.create_index("ix_media_audits_media_id", "media_audits", ["media_id"])
    op.create_index("ix_media_audits_file_sha256", "media_audits", ["file_sha256"])
    op.create_index("ix_media_audits_perceptual_hash", "media_audits", ["perceptual_hash"])
    op.create_index("ix_media_audits_status", "media_audits", ["status"])


def downgrade() -> None:
    op.drop_table("media_audits")
    op.drop_table("handover_otps")
    op.drop_table("escrow_transactions")
    op.drop_table("property_search_embeddings")
    op.execute("DROP TRIGGER IF EXISTS trg_properties_sync_geography ON properties")
    op.execute("DROP FUNCTION IF EXISTS sync_property_geography()")
    op.drop_index("ix_properties_location_gist", table_name="properties")
    op.drop_column("properties", "location")
    # Extensions intentionally remain installed; other app schemas may use them.
