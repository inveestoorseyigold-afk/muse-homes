"""Consent-based, eligibility-gated KYC and owner payout onboarding."""
from __future__ import annotations

import base64
import binascii
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.auth import get_current_account
from muse_api.config import get_settings
from muse_api.database import get_db
from muse_api.models import Account, EscrowTransaction, IdentityVerification, LandlordPayoutProfile
from muse_api.schemas import IdentityChallengeResponse, IdentityCheckRequest, IdentityStatusResponse, PayoutSetupRequest, PayoutSetupResponse
from muse_api.security import hash_identity_reference
from muse_api.services.identity_providers import (
    IdentityProviderError,
    ProviderUnavailable,
    dojah_nin_selfie,
    paystack_create_manual_subaccount,
    paystack_resolve_account,
)
from muse_api.services.kyc_policy import bank_name_matches, next_attempt, valid_nuban, valid_nigerian_id

router = APIRouter(prefix="/identity", tags=["identity verification"])
INSPECTION_PASS_AMOUNT_KOBO = 500_000


def _roles(account: Account) -> set[str]:
    return {role.role for role in account.roles}


def _identity_hmac(value: str) -> str:
    try:
        return hash_identity_reference(value, get_settings().identity_hmac_key)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Identity storage protection is not configured.") from exc


def _payment_gate(account: Account, purpose: str, source_id: UUID, db: Session) -> EscrowTransaction | None:
    if purpose == "LANDLORD":
        if "LANDLORD" not in _roles(account):
            raise HTTPException(status_code=403, detail="Only a property owner can start owner verification.")
        return None
    if "TENANT" not in _roles(account):
        raise HTTPException(status_code=403, detail="Only a home seeker can start tenant verification.")
    payment = db.scalar(
        select(EscrowTransaction).where(
            EscrowTransaction.id == source_id,
            EscrowTransaction.account_id == account.id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="The payment or escrow checkout was not found.")
    if payment.payment_kind == "INSPECTION_PASS":
        if payment.status != "VERIFIED" or payment.verified_at is None or payment.amount_kobo < INSPECTION_PASS_AMOUNT_KOBO or payment.inspection_id is None:
            raise HTTPException(status_code=403, detail="Tenant identity checks start after a confirmed ₦5,000 inspection pass.")
        return payment
    if payment.payment_kind == "RENT_ESCROW" and payment.escrow_case_id is not None and payment.status in {"INITIATED", "PENDING", "VERIFIED"}:
        return payment
    raise HTTPException(status_code=403, detail="Start tenant identity checks from a valid inspection payment or escrow checkout.")


@router.get("/status", response_model=IdentityStatusResponse)
def identity_status(account: Account = Depends(get_current_account), db: Session = Depends(get_db)) -> IdentityStatusResponse:
    latest = db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.account_id == account.id)
        .order_by(IdentityVerification.created_at.desc())
        .limit(1)
    )
    verification_status = latest.status if latest else "NOT_STARTED"
    consent_recorded = bool(latest and latest.consented_at and latest.consent_version)
    provider_ready = bool(get_settings().dojah_app_id and get_settings().dojah_secret_key)
    if account.kyc_status == "VERIFIED":
        next_step, message, verification_status = "DASHBOARD", "Your identity check is complete.", "VERIFIED"
    elif verification_status == "MANUAL_REVIEW":
        next_step, message = "REVIEW", "Your identity check needs additional review before account access can be completed."
    elif account.kyc_status == "REJECTED" or verification_status == "REJECTED":
        next_step, message = "CONTACT_SUPPORT", "We could not complete the identity check. Contact support for help with the next step."
    elif verification_status == "PENDING":
        next_step, message = "WAIT_FOR_PROVIDER", "Your identity check is waiting for a provider result."
    else:
        next_step, message = "CONNECT_PROVIDER", "Identity checks are available after the required account step is complete."
    return IdentityStatusResponse(
        account_status=account.status, kyc_status=account.kyc_status,
        verification_status=verification_status, consent_recorded=consent_recorded,
        provider_ready=provider_ready, next_step=next_step, message=message,
    )


@router.post("/tenant/challenges", response_model=IdentityChallengeResponse, status_code=201)
def create_tenant_challenge(
    payment_or_escrow_id: UUID,
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> IdentityChallengeResponse:
    payment = _payment_gate(account, "TENANT", payment_or_escrow_id, db)
    assert payment is not None
    return _create_challenge(account, "TENANT", payment.id, db)


@router.post("/landlord/challenges", response_model=IdentityChallengeResponse, status_code=201)
def create_landlord_challenge(
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> IdentityChallengeResponse:
    if "LANDLORD" not in _roles(account):
        raise HTTPException(status_code=403, detail="Only a property owner can start owner verification.")
    return _create_challenge(account, "LANDLORD", None, db)


def _create_challenge(account: Account, purpose: str, source_reference: UUID | None, db: Session) -> IdentityChallengeResponse:
    latest = db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.account_id == account.id, IdentityVerification.verification_purpose == purpose)
        .order_by(IdentityVerification.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if latest and latest.status == "VERIFIED":
        return IdentityChallengeResponse(
            verification_id=latest.id, purpose=purpose, status=latest.status,
            automated_attempts_remaining=0, message="Identity verification is already complete.",
        )
    if latest and (latest.status == "MANUAL_REVIEW" or latest.manual_review_locked_at):
        raise HTTPException(status_code=409, detail="Automated checks are locked. Contact support for manual review.")
    if latest and latest.automated_attempts > 0:
        if latest.source_reference != (str(source_reference) if source_reference else None):
            raise HTTPException(status_code=409, detail="Continue the existing identity challenge; its payment context cannot be changed.")
        challenge = latest
    else:
        challenge = IdentityVerification(
            id=uuid4(), account_id=account.id, verification_type="NIN", provider="DOJAH",
            status="PENDING", verification_purpose=purpose,
            consented_at=None, consent_version=None,
            source_reference=str(source_reference) if source_reference else None,
            automated_attempts=0, result_summary={},
        )
        db.add(challenge)
        db.flush()
    db.commit()
    return IdentityChallengeResponse(
        verification_id=challenge.id, purpose=purpose, status=challenge.status,
        automated_attempts_remaining=max(0, 2 - challenge.automated_attempts),
        message="Challenge created. Identity data will only be sent after you submit explicit consent.",
    )


@router.post("/verify", response_model=IdentityChallengeResponse)
def verify_identity(
    payload: IdentityCheckRequest,
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> IdentityChallengeResponse:
    identity_number = payload.nin if payload.identity_type == "NIN" else payload.bvn
    other_number = payload.bvn if payload.identity_type == "NIN" else payload.nin
    # Pydantic rejects malformed NIN/BVN before route/provider invocation; repeat check for
    # callers constructing this function directly and fail before counting a provider try.
    if not valid_nigerian_id(identity_number or "") or other_number:
        label = "NIN" if payload.identity_type == "NIN" else "BVN"
        raise HTTPException(status_code=422, detail=f"Enter one 11-digit Nigerian {label} only.")
    if not re.fullmatch(r"data:image/(jpeg|png);base64,[A-Za-z0-9+/]+={0,2}|[A-Za-z0-9+/]+={0,2}", payload.selfie_image):
        raise HTTPException(status_code=422, detail="Upload a JPEG or PNG selfie as base64 image data.")
    encoded = payload.selfie_image.split(",", 1)[-1]
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="The selfie image encoding is invalid.") from exc
    if len(decoded) > 1_000_000:
        raise HTTPException(status_code=413, detail="Selfie images must be 1 MB or smaller.")
    if not (decoded.startswith(b"\xff\xd8\xff") or decoded.startswith(b"\x89PNG\r\n\x1a\n")):
        raise HTTPException(status_code=422, detail="Selfie must be a valid JPEG or PNG image.")

    challenge = db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.id == payload.verification_id, IdentityVerification.account_id == account.id)
        .with_for_update()
    )
    if challenge is None:
        raise HTTPException(status_code=404, detail="Identity challenge not found.")
    if challenge.status == "VERIFIED":
        return IdentityChallengeResponse(verification_id=challenge.id, purpose=challenge.verification_purpose, status="VERIFIED", automated_attempts_remaining=0, message="Identity verification is already complete.")
    if challenge.manual_review_locked_at or challenge.status == "MANUAL_REVIEW" or challenge.automated_attempts >= 2:
        raise HTTPException(status_code=409, detail="Automated checks are locked. Contact support for manual review.")
    if challenge.verification_purpose == "TENANT":
        if not challenge.source_reference or not payload.payment_or_escrow_id or challenge.source_reference != str(payload.payment_or_escrow_id):
            raise HTTPException(status_code=403, detail="This challenge must use its original verified payment or escrow checkout.")
        _payment_gate(account, "TENANT", payload.payment_or_escrow_id, db)
    elif "LANDLORD" not in _roles(account):
        raise HTTPException(status_code=403, detail="Only a property owner can submit this identity challenge.")
    if not payload.consent_version.strip():
        raise HTTPException(status_code=422, detail="Consent is required before identity verification.")

    settings = get_settings()
    if not settings.dojah_app_id or not settings.dojah_secret_key:
        challenge.result_summary = {"provider_state": "NOT_CONFIGURED", "raw_identity_persisted": False}
        db.commit()
        if settings.app_env == "development" and settings.kyc_mock_mode:
            return IdentityChallengeResponse(
                verification_id=challenge.id, purpose=challenge.verification_purpose,
                status="PENDING", automated_attempts_remaining=2 - challenge.automated_attempts,
                message="Local mock mode: no identity was sent and no verification was granted.",
            )
        raise HTTPException(status_code=503, detail="Identity verification is not configured yet; no data was sent and no attempt was used.")

    challenge.automated_attempts = next_attempt(challenge.automated_attempts)
    challenge.consented_at = datetime.now(timezone.utc)
    challenge.consent_version = payload.consent_version
    challenge.verification_type = payload.identity_type
    challenge.identity_hmac = _identity_hmac(identity_number)
    challenge.status = "PENDING"
    db.flush()
    try:
        # The raw NIN/selfie exist only in request memory and this provider call.
        result = dojah_nin_selfie(identity_type=payload.identity_type, identity_number=identity_number, selfie_image=encoded)
    except (ProviderUnavailable, IdentityProviderError) as exc:
        challenge.status = "MANUAL_REVIEW" if challenge.automated_attempts >= 2 else "REJECTED"
        if challenge.status == "MANUAL_REVIEW":
            challenge.manual_review_locked_at = datetime.now(timezone.utc)
        challenge.result_summary = {"provider_state": "UNAVAILABLE" if isinstance(exc, ProviderUnavailable) else "NO_MATCH", "raw_identity_persisted": False}
        db.commit()
        code = 503 if isinstance(exc, ProviderUnavailable) else 422
        raise HTTPException(status_code=code, detail="Identity check could not be completed. You may retry once or contact support.") from exc

    legal_name = result.get("legal_name", "")
    matched = bool(result.get("verified") and legal_name)
    challenge.provider_reference = result.get("reference")
    challenge.status = "VERIFIED" if matched else ("MANUAL_REVIEW" if challenge.automated_attempts >= 2 else "REJECTED")
    if challenge.status == "MANUAL_REVIEW":
        challenge.manual_review_locked_at = datetime.now(timezone.utc)
    challenge.result_summary = {
        "provider_state": "VERIFIED" if matched else "NO_MATCH",
        "selfie_liveness_verified": matched,
        "liveness_provider_reference": result.get("liveness_reference"),
        "legal_name_hmac": _identity_hmac(legal_name) if matched else None,
        "raw_identity_persisted": False,
    }
    if matched:
        account.kyc_status = "VERIFIED"
        account.bvn_verified = False
    db.commit()
    return IdentityChallengeResponse(
        verification_id=challenge.id, purpose=challenge.verification_purpose, status=challenge.status,
        automated_attempts_remaining=max(0, 2 - challenge.automated_attempts),
        message="Identity and selfie checks are complete." if matched else "The details could not be matched. You may retry once before manual review.",
    )


@router.post("/payout-account", response_model=PayoutSetupResponse)
def setup_landlord_payout(
    payload: PayoutSetupRequest,
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> PayoutSetupResponse:
    if "LANDLORD" not in _roles(account):
        raise HTTPException(status_code=403, detail="Only a property owner can add a settlement account.")
    if not valid_nuban(payload.account_number, payload.bank_code):
        raise HTTPException(status_code=422, detail="Enter a 10-digit account number and select a supported Nigerian bank.")
    identity = db.scalar(
        select(IdentityVerification)
        .where(
            IdentityVerification.account_id == account.id,
            IdentityVerification.verification_purpose == "LANDLORD",
            IdentityVerification.status == "VERIFIED",
        )
        .order_by(IdentityVerification.created_at.desc())
        .limit(1)
    )
    if identity is None or not identity.result_summary.get("legal_name_hmac"):
        raise HTTPException(status_code=403, detail="Complete owner NIN and selfie verification before adding a settlement account.")
    settings = get_settings()
    if not settings.paystack_secret_key:
        if settings.app_env == "development" and settings.kyc_mock_mode:
            return PayoutSetupResponse(status="PENDING", owner_verified=False, settlement_schedule="manual", message="Local mock mode: no bank details were sent and no owner badge was granted.")
        raise HTTPException(status_code=503, detail="Paystack payout verification is not configured yet; no data was sent.")
    profile = db.scalar(select(LandlordPayoutProfile).where(LandlordPayoutProfile.account_id == account.id).with_for_update())
    if profile and (profile.status == "VERIFIED" or profile.manual_review_locked_at):
        if profile.status == "VERIFIED":
            return PayoutSetupResponse(status="VERIFIED", owner_verified=bool(account.owner_verified_at), settlement_schedule="manual", message="The settlement account is already verified.")
        raise HTTPException(status_code=409, detail="Automated account checks are locked. Contact support for manual review.")
    if profile and profile.verification_attempts >= 2:
        raise HTTPException(status_code=409, detail="Automated account checks are locked. Contact support for manual review.")
    if profile is None:
        profile = LandlordPayoutProfile(
            id=uuid4(), account_id=account.id, bank_code=payload.bank_code,
            account_number_hmac=_identity_hmac(payload.account_number), status="PENDING",
            settlement_schedule="manual", verification_attempts=0,
        )
        db.add(profile)
        db.flush()
    elif profile.account_number_hmac != _identity_hmac(payload.account_number) or profile.bank_code != payload.bank_code:
        raise HTTPException(status_code=409, detail="Continue with the same settlement account or contact support to change it.")

    profile.verification_attempts = next_attempt(profile.verification_attempts)
    try:
        resolved = paystack_resolve_account(account_number=payload.account_number, bank_code=payload.bank_code)
    except (ProviderUnavailable, IdentityProviderError) as exc:
        profile.status = "MANUAL_REVIEW" if profile.verification_attempts >= 2 else "PENDING"
        if profile.status == "MANUAL_REVIEW":
            profile.manual_review_locked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=503 if isinstance(exc, ProviderUnavailable) else 422, detail="Bank account resolution failed. Contact support if it continues.") from exc

    bank_name_hmac = _identity_hmac(resolved["account_name"])
    name_match = bank_name_hmac == identity.result_summary["legal_name_hmac"]
    profile.provider_reference = resolved.get("reference")
    profile.account_name_match = name_match
    if not name_match:
        profile.status = "MANUAL_REVIEW" if profile.verification_attempts >= 2 else "PENDING"
        if profile.status == "MANUAL_REVIEW":
            profile.manual_review_locked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=422, detail="The bank account name does not match your verified legal name. Check your details or contact support.")

    try:
        code = paystack_create_manual_subaccount(
            account_number=payload.account_number,
            bank_code=payload.bank_code,
            business_name=account.full_name or "Muse Homes Landlord",
            email=account.email_normalized,
        )
    except (ProviderUnavailable, IdentityProviderError) as exc:
        # Subaccount creation has an uncertain outcome after a transport failure. Lock
        # for reconciliation instead of risking duplicate Paystack subaccounts.
        profile.status = "MANUAL_REVIEW"
        profile.manual_review_locked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=503, detail="The bank matched, but subaccount setup needs support review.") from exc
    profile.status = "VERIFIED"
    profile.subaccount_code = code
    profile.settlement_schedule = "manual"
    account.owner_verified_at = datetime.now(timezone.utc)
    db.commit()
    return PayoutSetupResponse(status="VERIFIED", owner_verified=True, settlement_schedule="manual", message="Your identity and bank account match. Owner verification is complete.")
