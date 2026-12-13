from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated, Literal


class PropertyCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None
    property_type: str
    state: str
    city: str
    neighbourhood: str
    bedrooms: int
    bathrooms: int
    rent_amount_ngn: int
    rent_period: str
    deposit_ngn: int | None
    service_charge_ngn: int | None
    agreement_fee_ngn: int | None
    other_charges_text: str | None
    created_at: datetime


class PropertySearchPage(BaseModel):
    items: list[PropertyCard]
    total: int
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0)


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=140)]


class OwnerPropertyCreate(BaseModel):
    title: ShortText
    description: str | None = Field(default=None, max_length=4000)
    property_type: Literal["SELF_CON", "MINI_FLAT", "2_BEDROOM", "DUPLEX", "APARTMENT", "DETACHED_HOUSE", "TERRACE"]
    state: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    neighbourhood: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    street_address_private: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=500)]
    bedrooms: int = Field(ge=0, le=20)
    bathrooms: int = Field(ge=0, le=20)
    rent_amount_ngn: int = Field(gt=0, le=10_000_000_000)
    rent_period: Literal["YEARLY", "SIX_MONTHLY", "QUARTERLY", "MONTHLY"] = "YEARLY"
    deposit_ngn: int | None = Field(default=None, ge=0)
    service_charge_ngn: int | None = Field(default=None, ge=0)
    agreement_fee_ngn: int | None = Field(default=None, ge=0)
    other_charges_text: str | None = Field(default=None, max_length=2000)


class ListingReviewDecision(BaseModel):
    status: Literal["IN_REVIEW", "APPROVED", "CHANGES_REQUESTED", "REJECTED"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]


class AuthOtpStartRequest(BaseModel):
    contact: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=254)]
    flow: Literal["SIGN_UP", "SIGN_IN"]
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)] | None = None
    role: Literal["TENANT", "LANDLORD"] | None = None


class AuthOtpStartResponse(BaseModel):
    challenge_id: UUID
    message: str
    expires_in_seconds: int
    dev_inbox_available: bool = False
    resend_available_in_seconds: int = 45


class AuthOtpResendResponse(BaseModel):
    challenge_id: UUID
    message: str
    expires_in_seconds: int
    delivery_channel: Literal["sms_dnd", "whatsapp_otp", "email"]


class EmailVerificationStartRequest(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=254)]


class EmailVerificationStartResponse(BaseModel):
    challenge_id: UUID
    message: str
    expires_in_seconds: int


class EmailVerificationConfirmRequest(BaseModel):
    challenge_id: UUID
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]


class EmailVerificationConfirmResponse(BaseModel):
    email_verified: bool
    message: str


class SessionRefreshResponse(BaseModel):
    access_token: str | None = None
    token_type: Literal["bearer"] | None = None
    expires_in_seconds: int = 30 * 24 * 60 * 60


class AuthOtpVerifyRequest(BaseModel):
    challenge_id: UUID
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
    client: Literal["WEB", "NATIVE"] = "WEB"


class AuthAccountResponse(BaseModel):
    id: UUID
    full_name: str | None
    status: str
    kyc_status: str
    owner_verified: bool = False
    roles: list[str]


class IdentityStatusResponse(BaseModel):
    account_status: str
    kyc_status: str
    verification_status: Literal["NOT_STARTED", "PENDING", "VERIFIED", "REJECTED", "EXPIRED", "MANUAL_REVIEW"]
    consent_recorded: bool
    provider_ready: bool
    next_step: Literal["CONNECT_PROVIDER", "WAIT_FOR_PROVIDER", "REVIEW", "CONTACT_SUPPORT", "DASHBOARD"]
    message: str


class IdentityCheckRequest(BaseModel):
    verification_id: UUID
    consent_version: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    identity_type: Literal["NIN", "BVN"] = "NIN"
    nin: Annotated[str, StringConstraints(pattern=r"^\d{11}$")] | None = None
    bvn: Annotated[str, StringConstraints(pattern=r"^\d{11}$")] | None = None
    selfie_image: Annotated[str, StringConstraints(min_length=32, max_length=1_500_000)]
    payment_or_escrow_id: UUID | None = None


class IdentityChallengeResponse(BaseModel):
    verification_id: UUID
    purpose: Literal["TENANT", "LANDLORD"]
    status: str
    automated_attempts_remaining: int
    message: str


class PayoutSetupRequest(BaseModel):
    bank_code: Annotated[str, StringConstraints(pattern=r"^\d{3,6}$")]
    account_number: Annotated[str, StringConstraints(pattern=r"^\d{10}$")]


class PayoutSetupResponse(BaseModel):
    status: str
    owner_verified: bool
    settlement_schedule: Literal["manual"]
    message: str


class AuthOtpVerifyResponse(BaseModel):
    access_token: str | None
    token_type: Literal["bearer"] | None
    account: AuthAccountResponse | None
    next_step: Literal["IDENTITY_VERIFICATION", "DASHBOARD", "CREATE_ACCOUNT"]
    message: str

