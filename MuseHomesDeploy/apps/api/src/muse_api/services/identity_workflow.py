"""Combine verified contact, explicit consent, provider checks and AI signals.

This is a policy decision helper, not an identity provider. Call it only with a
result verified by the configured NIMC/approved KYC provider adapter. It never
accepts raw NIN/BVN values and AI signals can only request extra review.
"""

from dataclasses import dataclass
from enum import StrEnum


class IdentityDecision(StrEnum):
    CONTACT_UNVERIFIED = "CONTACT_UNVERIFIED"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"
    PROVIDER_PENDING = "PROVIDER_PENDING"
    AGE_RESTRICTED = "AGE_RESTRICTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    VERIFIED = "VERIFIED"


@dataclass(frozen=True)
class IdentityAssessment:
    decision: IdentityDecision
    reason_code: str
    human_review_required: bool


def assess_identity_workflow(
    *,
    contact_verified: bool,
    consent_recorded: bool,
    adult_eligible: bool | None,
    provider_status: str,
    identity_match: bool | None,
    liveness_passed: bool | None,
    ai_risk_flags: tuple[str, ...] = (),
) -> IdentityAssessment:
    """Auto-verify clean, provider-confirmed checks; route ambiguity to review."""
    if not contact_verified:
        return IdentityAssessment(IdentityDecision.CONTACT_UNVERIFIED, "CONTACT_OTP_REQUIRED", False)
    if not consent_recorded:
        return IdentityAssessment(IdentityDecision.CONSENT_REQUIRED, "IDENTITY_CONSENT_REQUIRED", False)
    if adult_eligible is False:
        return IdentityAssessment(IdentityDecision.AGE_RESTRICTED, "ADULT_ELIGIBILITY_NOT_MET", False)
    if adult_eligible is None:
        return IdentityAssessment(IdentityDecision.NEEDS_REVIEW, "AGE_ELIGIBILITY_UNCONFIRMED", True)
    if provider_status not in {"VERIFIED", "REJECTED", "MANUAL_REVIEW", "FAILED"}:
        return IdentityAssessment(IdentityDecision.PROVIDER_PENDING, "PROVIDER_RESULT_PENDING", False)
    if provider_status != "VERIFIED":
        return IdentityAssessment(IdentityDecision.NEEDS_REVIEW, "PROVIDER_DID_NOT_CONFIRM", True)
    if identity_match is not True:
        return IdentityAssessment(IdentityDecision.NEEDS_REVIEW, "IDENTITY_DETAILS_UNCLEAR", True)
    if liveness_passed is not True:
        return IdentityAssessment(IdentityDecision.NEEDS_REVIEW, "LIVENESS_CHECK_UNCLEAR", True)
    if ai_risk_flags:
        return IdentityAssessment(IdentityDecision.NEEDS_REVIEW, "AI_SIGNAL_REQUIRES_REVIEW", True)
    return IdentityAssessment(IdentityDecision.VERIFIED, "PROVIDER_AND_LIVENESS_CONFIRMED", False)
