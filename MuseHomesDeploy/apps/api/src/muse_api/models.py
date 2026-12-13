from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    JSON,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.types import UserDefinedType
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Mapped, mapped_column, relationship

from muse_api.database import Base


class GeographyPoint(UserDefinedType):
    """PostGIS point in WGS84; SQLite stores a development-only text placeholder."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "geography(POINT,4326)"


@compiles(GeographyPoint, "sqlite")
def _sqlite_geography_point(type_, compiler, **kw):
    return "TEXT"


class Vector(UserDefinedType):
    """pgvector column with model-specific dimensions recorded beside the value."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "vector"


@compiles(Vector, "sqlite")
def _sqlite_vector(type_, compiler, **kw):
    return "TEXT"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    full_name: Mapped[str | None] = mapped_column(String(160))
    email_normalized: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone_e164: Mapped[str | None] = mapped_column(String(16), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    kyc_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNVERIFIED")
    bvn_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owner_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    roles: Mapped[list[AccountRole]] = relationship(back_populates="account", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("email_normalized IS NOT NULL OR phone_e164 IS NOT NULL", name="ck_account_contact_required"),
        CheckConstraint("status IN ('PENDING_VERIFICATION', 'ACTIVE', 'SUSPENDED', 'CLOSED')", name="ck_account_status"),
        CheckConstraint("kyc_status IN ('UNVERIFIED', 'PENDING', 'VERIFIED', 'REJECTED')", name="ck_account_kyc_status"),
    )


class AccountRole(Base):
    __tablename__ = "account_roles"

    account_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(24), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    account: Mapped[Account] = relationship(back_populates="roles")

    __table_args__ = (
        CheckConstraint("role IN ('TENANT', 'LANDLORD', 'ADMIN', 'LEGAL_OFFICER', 'FIELD_AGENT')", name="ck_account_role"),
    )


class AuthChallenge(Base):
    __tablename__ = "auth_challenges"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    contact_normalized: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    account_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    signup_full_name: Mapped[str | None] = mapped_column(String(160))
    signup_role: Mapped[str | None] = mapped_column(String(24))
    delivery_reference: Mapped[str | None] = mapped_column(String(160))
    delivery_channel: Mapped[str | None] = mapped_column(String(24))
    delivery_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING", server_default="PENDING")
    delivery_error_code: Mapped[str | None] = mapped_column(String(48))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resend_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("purpose IN ('SIGN_IN', 'SIGN_UP', 'HANDOVER', 'OWNER_APPROVAL', 'EMAIL_VERIFY')", name="ck_auth_challenge_purpose"),
        CheckConstraint("delivery_status IN ('PENDING', 'SENT', 'FAILED')", name="ck_auth_challenge_delivery_status"),
        CheckConstraint("delivery_channel IS NULL OR delivery_channel IN ('sms_dnd', 'whatsapp_otp', 'email', 'mock')", name="ck_auth_challenge_delivery_channel"),
        CheckConstraint("resend_count >= 0", name="ck_auth_challenge_resend_count"),
        CheckConstraint("signup_role IS NULL OR signup_role IN ('TENANT', 'LANDLORD')", name="ck_auth_challenge_signup_role"),
        CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_auth_challenge_attempts"),
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class MessageThread(Base):
    __tablename__ = "message_threads"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False, index=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    landlord_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'CLOSED', 'FLAGGED')", name="ck_message_thread_status"),
        Index("uq_message_thread_participants", "property_id", "tenant_id", "landlord_id", unique=True),
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    thread_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("message_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    moderation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    moderation_signals: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("moderation_status IN ('PENDING', 'ALLOWED', 'REDACTED', 'HELD_FOR_REVIEW')", name="ck_message_moderation_status"),
        CheckConstraint("length(body_text) <= 5000", name="ck_message_body_length"),
    )


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    property_type: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    neighbourhood: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # Exact street address is private and is intentionally excluded from public response schemas.
    street_address_private: Mapped[str | None] = mapped_column(Text)
    ownership_document_object_key: Mapped[str | None] = mapped_column(String(512))
    ownership_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    # Kept in sync from latitude/longitude by the PostgreSQL migration trigger.
    location: Mapped[Any | None] = mapped_column(GeographyPoint())
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rent_amount_ngn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rent_period: Mapped[str] = mapped_column(String(16), nullable=False, default="YEARLY")
    deposit_ngn: Mapped[int | None] = mapped_column(BigInteger)
    service_charge_ngn: Mapped[int | None] = mapped_column(BigInteger)
    agreement_fee_ngn: Mapped[int | None] = mapped_column(BigInteger)
    other_charges_text: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT", index=True)
    listing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="AVAILABLE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    media: Mapped[list[PropertyMedia]] = relationship(back_populates="property", cascade="all, delete-orphan")
    reviews: Mapped[list[ListingReview]] = relationship(back_populates="property", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("bedrooms >= 0 AND bathrooms >= 0", name="ck_property_room_counts"),
        CheckConstraint("rent_amount_ngn > 0", name="ck_property_rent_positive"),
        CheckConstraint("deposit_ngn IS NULL OR deposit_ngn >= 0", name="ck_property_deposit_nonnegative"),
        CheckConstraint("service_charge_ngn IS NULL OR service_charge_ngn >= 0", name="ck_property_service_charge_nonnegative"),
        CheckConstraint("agreement_fee_ngn IS NULL OR agreement_fee_ngn >= 0", name="ck_property_agreement_fee_nonnegative"),
        CheckConstraint("rent_period IN ('YEARLY', 'SIX_MONTHLY', 'QUARTERLY', 'MONTHLY')", name="ck_property_rent_period"),
        CheckConstraint("review_status IN ('DRAFT', 'SUBMITTED', 'IN_REVIEW', 'CHANGES_REQUESTED', 'APPROVED', 'REJECTED')", name="ck_property_review_status"),
        CheckConstraint("listing_status IN ('AVAILABLE', 'RESERVED', 'RENTED', 'WITHDRAWN')", name="ck_property_listing_status"),
        Index("ix_public_property_search", "review_status", "listing_status", "city", "rent_amount_ngn"),
    )


class PropertyMedia(Base):
    __tablename__ = "property_media"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    object_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(16), unique=True)
    watermark_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_extracted_tags: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_cover: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    property: Mapped[Property] = relationship(back_populates="media")


class ListingReview(Base):
    __tablename__ = "listing_reviews"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL")
    )
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    property: Mapped[Property] = relationship(back_populates="reviews")


class IdentityVerification(Base):
    __tablename__ = "identity_verifications"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    verification_type: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(160))
    identity_hmac: Mapped[str | None] = mapped_column(String(128))
    private_document_object_key: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_version: Mapped[str | None] = mapped_column(String(40))
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    verification_purpose: Mapped[str] = mapped_column(String(24), nullable=False, default="TENANT")
    automated_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    manual_review_locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_reference: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("verification_type IN ('NIN', 'BVN', 'SELFIE_LIVENESS', 'OWNER_AUTHORITY')", name="ck_identity_verification_type"),
        CheckConstraint("status IN ('PENDING', 'VERIFIED', 'REJECTED', 'EXPIRED', 'MANUAL_REVIEW')", name="ck_identity_verification_status"),
        CheckConstraint("verification_purpose IN ('TENANT', 'LANDLORD')", name="ck_identity_verification_purpose"),
        CheckConstraint("automated_attempts BETWEEN 0 AND 2", name="ck_identity_automated_attempts"),
    )


class LandlordPayoutProfile(Base):
    """Stores provider references and keyed account digest; never persists a NUBAN."""
    __tablename__ = "landlord_payout_profiles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True)
    bank_code: Mapped[str] = mapped_column(String(8), nullable=False)
    account_number_hmac: Mapped[str] = mapped_column(String(64), nullable=False)
    account_name_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provider_reference: Mapped[str | None] = mapped_column(String(160))
    subaccount_code: Mapped[str | None] = mapped_column(String(80), unique=True)
    settlement_schedule: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    verification_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    manual_review_locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("settlement_schedule = 'manual'", name="ck_landlord_payout_manual_settlement"),
        CheckConstraint("status IN ('PENDING', 'VERIFIED', 'MANUAL_REVIEW')", name="ck_landlord_payout_status"),
        CheckConstraint("verification_attempts BETWEEN 0 AND 2", name="ck_landlord_payout_attempts"),
    )


class AIAnalysisJob(Base):
    __tablename__ = "ai_analysis_jobs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    media_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("property_media.id", ondelete="SET NULL"), index=True)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED", index=True)
    provider: Mapped[str | None] = mapped_column(String(48))
    model_version: Mapped[str | None] = mapped_column(String(128))
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    safe_failure_code: Mapped[str | None] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("job_type IN ('MEDIA_GUARD', 'FEATURE_TAGGING', 'OWNERSHIP_OCR', 'VIDEO_CONDITION')", name="ck_ai_job_type"),
        CheckConstraint("status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'REVIEW_REQUIRED', 'FAILED')", name="ck_ai_job_status"),
    )


class PropertySearchEmbedding(Base):
    __tablename__ = "property_search_embeddings"

    property_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True
    )
    embedding: Mapped[Any] = mapped_column(Vector(), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (CheckConstraint("dimensions > 0", name="ck_property_embedding_dimensions"),)


class InspectionBooking(Base):
    __tablename__ = "inspection_bookings"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False, index=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="REQUESTED", index=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    address_revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attendance_code_hash: Mapped[str | None] = mapped_column(String(128))
    cancelled_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("mode IN ('IN_PERSON', 'VIDEO')", name="ck_inspection_mode"),
        CheckConstraint("status IN ('REQUESTED', 'SCHEDULED', 'COMPLETED', 'CANCELLED', 'NO_SHOW', 'DISPUTED')", name="ck_inspection_status"),
    )


class InspectionPassEntry(Base):
    __tablename__ = "inspection_pass_entries"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    inspection_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("inspection_bookings.id", ondelete="RESTRICT"))
    entry_type: Mapped[str] = mapped_column(String(16), nullable=False)
    pass_units: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    amount_kobo: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    provider_reference: Mapped[str | None] = mapped_column(String(160), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("entry_type IN ('PURCHASE', 'USE', 'REFUND', 'LEASE_CREDIT', 'ADJUSTMENT')", name="ck_inspection_pass_entry_type"),
        CheckConstraint("pass_units > 0 AND amount_kobo >= 0", name="ck_inspection_pass_positive"),
    )


class TenancyAgreement(Base):
    __tablename__ = "tenancy_agreements"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False, index=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    landlord_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    state_name: Mapped[str] = mapped_column(String(40), nullable=False)
    template_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT", index=True)
    terms_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    pdf_object_key: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("status IN ('DRAFT', 'AWAITING_SIGNATURES', 'SIGNED', 'AWAITING_FUNDING', 'ACTIVE', 'ENDED', 'VOID')", name="ck_agreement_status"),
    )


class AgreementSignature(Base):
    __tablename__ = "agreement_signatures"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    agreement_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False, index=True)
    signer_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    signer_role: Mapped[str] = mapped_column(String(20), nullable=False)
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    provider_signature_reference: Mapped[str | None] = mapped_column(String(160), unique=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("signer_role IN ('TENANT', 'LANDLORD')", name="ck_agreement_signer_role"),
        Index("uq_agreement_signer_once", "agreement_id", "signer_id", unique=True),
    )


class EscrowCase(Base):
    __tablename__ = "escrow_cases"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    agreement_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False, unique=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="CREATED", index=True)
    rent_amount_kobo: Mapped[int] = mapped_column(BigInteger, nullable=False)
    platform_fee_kobo: Mapped[int] = mapped_column(BigInteger, nullable=False)
    inventory_lock_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    funded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handover_otp_hash: Mapped[str | None] = mapped_column(String(128))
    handover_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispute_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("state IN ('CREATED', 'LOCKED_IN_ESCROW', 'FUNDS_HELD_IN_ESCROW', 'HANDOVER_PENDING', 'DISPUTED', 'RELEASE_PENDING', 'RELEASED_TO_LANDLORD', 'REFUNDED', 'CANCELLED')", name="ck_escrow_state"),
        CheckConstraint("rent_amount_kobo > 0 AND platform_fee_kobo >= 0", name="ck_escrow_amounts"),
    )


class EscrowTransaction(Base):
    """Provider attempt/receipt; posted balances remain in the double-entry ledger."""

    __tablename__ = "escrow_transactions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    escrow_case_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("escrow_cases.id", ondelete="RESTRICT"), index=True)
    inspection_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("inspection_bookings.id", ondelete="RESTRICT"), index=True)
    payment_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="PAYSTACK")
    provider_reference: Mapped[str | None] = mapped_column(String(160), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    amount_kobo: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NGN")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="INITIATED", index=True)
    provider_event_id: Mapped[str | None] = mapped_column(String(160), unique=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("payment_kind IN ('INSPECTION_PASS', 'RENT_ESCROW', 'REFUND')", name="ck_escrow_transaction_kind"),
        CheckConstraint("status IN ('INITIATED', 'PENDING', 'VERIFIED', 'FAILED', 'REVERSED')", name="ck_escrow_transaction_status"),
        CheckConstraint("amount_kobo > 0 AND currency = 'NGN'", name="ck_escrow_transaction_amount"),
        CheckConstraint("(escrow_case_id IS NOT NULL) OR (inspection_id IS NOT NULL)", name="ck_escrow_transaction_target"),
    )


class HandoverOTP(Base):
    __tablename__ = "handover_otps"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    escrow_case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False, index=True)
    recipient_account_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("attempts >= 0 AND attempts <= 5", name="ck_handover_otp_attempts"),
        Index("ix_handover_otp_active", "escrow_case_id", "recipient_account_id", "consumed_at"),
    )


class MediaAudit(Base):
    __tablename__ = "media_audits"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    media_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("property_media.id", ondelete="SET NULL"), index=True)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(128), index=True)
    provider: Mapped[str | None] = mapped_column(String(48))
    model_version: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING", index=True)
    flags: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REVIEW_REQUIRED', 'REJECTED', 'FAILED')", name="ck_media_audit_status"),
    )


class FinancialLedgerEntry(Base):
    __tablename__ = "financial_ledger_entries"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledger_batches.id", ondelete="RESTRICT"), nullable=False, index=True)
    escrow_case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(24), nullable=False)
    account_code: Mapped[str] = mapped_column(String(40), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    amount_kobo: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="NGN")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    provider_reference: Mapped[str | None] = mapped_column(String(160), unique=True)
    provider_event_id: Mapped[str | None] = mapped_column(String(160), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("entry_type IN ('RENT_COLLECTION', 'PLATFORM_FEE', 'PAYOUT', 'REFUND', 'INSPECTION_PASS', 'PASS_CREDIT')", name="ck_financial_ledger_entry_type"),
        CheckConstraint("direction IN ('DEBIT', 'CREDIT')", name="ck_financial_ledger_direction"),
        CheckConstraint("amount_kobo > 0", name="ck_financial_ledger_amount_positive"),
    )


class LedgerBatch(Base):
    __tablename__ = "ledger_batches"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    escrow_case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="DRAFT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("event_type IN ('FUNDING', 'PLATFORM_FEE', 'PAYOUT', 'REFUND', 'PASS_PURCHASE', 'PASS_CREDIT')", name="ck_ledger_batch_event_type"),
        CheckConstraint("status IN ('DRAFT', 'POSTED', 'VOID')", name="ck_ledger_batch_status"),
    )


class PaymentWebhookEvent(Base):
    __tablename__ = "payment_webhook_events"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="RECEIVED", index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('RECEIVED', 'PROCESSED', 'IGNORED', 'FAILED')", name="ck_payment_webhook_status"),
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), nullable=False)
    detail_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    request_id: Mapped[str | None] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)


class DisputeCase(Base):
    __tablename__ = "dispute_cases"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    escrow_case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("escrow_cases.id", ondelete="RESTRICT"), nullable=False, index=True)
    opened_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_object_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'UNDER_REVIEW', 'WAITING_FOR_EVIDENCE', 'RESOLVED', 'CLOSED')", name="ck_dispute_status"),
    )


class ConditionReport(Base):
    __tablename__ = "condition_reports"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False, index=True)
    inspection_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("inspection_bookings.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False)
    video_object_key: Mapped[str | None] = mapped_column(String(512))
    video_sha256: Mapped[str | None] = mapped_column(String(64))
    report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PROCESSING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("status IN ('PROCESSING', 'READY_FOR_REVIEW', 'CONFIRMED', 'DISPUTED', 'FAILED')", name="ck_condition_report_status"),
    )


class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("properties.id", ondelete="RESTRICT"), nullable=False, index=True)
    agreement_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), index=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False, index=True)
    issue_category: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    voice_note_object_key: Mapped[str | None] = mapped_column(String(512))
    triage_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    assigned_vendor_reference: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'TRIAGE', 'WAITING_FOR_OWNER', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')", name="ck_maintenance_status"),
    )


class LeaseRenewal(Base):
    __tablename__ = "lease_renewals"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    agreement_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenancy_agreements.id", ondelete="RESTRICT"), nullable=False, index=True)
    offered_rent_ngn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tenant_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        CheckConstraint("offered_rent_ngn > 0", name="ck_lease_renewal_rent_positive"),
        CheckConstraint("status IN ('DRAFT', 'OFFERED', 'ACCEPTED', 'DECLINED', 'EXPIRED')", name="ck_lease_renewal_status"),
    )


