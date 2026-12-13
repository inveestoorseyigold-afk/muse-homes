"""OTP signup/sign-in and pending-verification account access."""

from __future__ import annotations

import re
import ipaddress
import time
import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, status
from redis import Redis
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from muse_api.auth import bearer_scheme, get_current_account
from muse_api.config import get_settings
from muse_api.database import SessionLocal, get_db
from muse_api.models import Account, AccountRole, AuthChallenge, UserSession
from muse_api.schemas import (
    AuthAccountResponse,
    AuthOtpStartRequest,
    AuthOtpStartResponse,
    AuthOtpResendResponse,
    AuthOtpVerifyRequest,
    AuthOtpVerifyResponse,
    EmailVerificationStartRequest,
    EmailVerificationStartResponse,
    EmailVerificationConfirmRequest,
    EmailVerificationConfirmResponse,
    SessionRefreshResponse,
)
from muse_api.security import (
    OTP_MAX_ATTEMPTS,
    OTP_RESEND_COOLDOWN,
    OTP_TTL,
    SESSION_TTL,
    challenge_is_usable,
    create_session_token,
    generate_one_time_code,
    hash_identity_reference,
    hash_one_time_code,
    hash_session_token,
    utc_now,
    verify_one_time_code,
)
from muse_api.services.otp_delivery import (
    OtpDeliveryError,
    local_dev_inbox_enabled,
    otp_delivery_configured,
    read_local_dev_inbox,
    send_otp,
)
from muse_api.services.auth_flow import account_flow_error
from muse_api.services.otp_policy import (
    CONTACT_REQUEST_LIMIT,
    CONTACT_REQUEST_WINDOW_SECONDS,
    RESEND_COOLDOWN_SECONDS,
    DEV_RATE_LIMITS,
    consume_memory_rate_limit,
    resend_route,
    seconds_since,
)
from muse_api.worker import celery_app

router = APIRouter(prefix="/auth", tags=["account access"])

_RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""
_DEV_RATE_LIMITS = DEV_RATE_LIMITS
logger = logging.getLogger(__name__)


def _dev_rate_limit(bucket: str, limit: int, window_seconds: int) -> None:
    if not consume_memory_rate_limit(bucket, limit, window_seconds, now=time.monotonic()):
        raise HTTPException(status_code=429, detail="Too many code requests. Wait a little and try again.")


def _normalize_contact(value: str) -> tuple[str, str]:
    value = value.strip()
    if "@" in value:
        normalized = value.lower()
        if len(normalized) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise HTTPException(status_code=422, detail="Enter a valid email address or Nigerian phone number.")
        return "email", normalized

    digits = re.sub(r"[\s()\-]", "", value)
    if re.fullmatch(r"0\d{10}", digits):
        digits = "+234" + digits[1:]
    elif re.fullmatch(r"234\d{10}", digits):
        digits = "+" + digits
    elif re.fullmatch(r"\+234\d{10}", digits):
        pass
    else:
        raise HTTPException(status_code=422, detail="Enter a valid email address or Nigerian phone number.")
    return "phone", digits


def _rate_limit(request: Request, contact: str, settings) -> None:
    if not settings.otp_pepper:
        raise HTTPException(status_code=503, detail="Secure sign-in is not configured yet.")
    if settings.app_env == "development" and settings.dev_otp_memory_rate_limit_enabled:
        contact_key = hash_identity_reference(contact, settings.otp_pepper)
        source_ip = request.client.host if request.client else "unknown"
        ip_key = hash_identity_reference(source_ip, settings.otp_pepper)
        _dev_rate_limit(f"start:contact:{contact_key}", CONTACT_REQUEST_LIMIT, CONTACT_REQUEST_WINDOW_SECONDS)
        _dev_rate_limit(f"start:ip:{ip_key}", 12, 3600)
        return
    try:
        client = Redis.from_url(settings.celery_broker_url, socket_connect_timeout=1, socket_timeout=1)
        contact_key = hash_identity_reference(contact, settings.otp_pepper)
        source_ip = request.client.host if request.client else "unknown"
        ip_key = hash_identity_reference(source_ip, settings.otp_pepper)
        contact_count = int(client.eval(_RATE_LIMIT_SCRIPT, 1, f"muse:otp:start:contact:{contact_key}", CONTACT_REQUEST_WINDOW_SECONDS))
        ip_count = int(client.eval(_RATE_LIMIT_SCRIPT, 1, f"muse:otp:start:ip:{ip_key}", 3600))
        if contact_count > 3 or ip_count > 12:
            raise HTTPException(status_code=429, detail="Too many code requests. Wait a little and try again.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Secure sign-in is temporarily unavailable.") from exc
    finally:
        if "client" in locals():
            client.close()


def _account_response(account: Account) -> AuthAccountResponse:
    return AuthAccountResponse(
        id=account.id,
        full_name=account.full_name,
        status=account.status,
        kyc_status=account.kyc_status,
        owner_verified=bool(account.owner_verified_at),
        roles=sorted(role.role for role in account.roles),
    )


def _account_for_contact(db: Session, contact: str) -> Account | None:
    """Return the account bound to this exact normalized email or phone."""
    contact_filter = (
        Account.email_normalized == contact
        if "@" in contact
        else Account.phone_e164 == contact
    )
    return db.scalar(select(Account).where(contact_filter))


def _enforce_account_flow(db: Session, contact: str, flow: str) -> None:
    """Keep account creation and returning-user authentication separate."""
    existing = _account_for_contact(db, contact)
    error = account_flow_error(flow, existing.status if existing is not None else None)
    if error is not None:
        code, detail = error
        raise HTTPException(status_code=code, detail=detail)


def _optional_current_account(
    request: Request,
    credentials=Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Account | None:
    """Authenticate only when a session is supplied; login OTP resends remain public."""
    if credentials is None and not request.cookies.get("muse_session"):
        return None
    return get_current_account(request, credentials, db)


def _deliver_email_challenge(challenge_id: UUID, contact: str, code: str, purpose: str) -> None:
    """FastAPI background job: send email without making browsing wait on Resend."""
    db = SessionLocal()
    try:
        challenge = db.get(AuthChallenge, challenge_id)
        if challenge is None or not challenge_is_usable(
            expires_at=challenge.expires_at,
            attempts=challenge.attempts,
            consumed_at=challenge.consumed_at,
        ):
            return
        if not otp_delivery_configured("email"):
            challenge.delivery_status = "FAILED"
            challenge.delivery_error_code = "PROVIDER_NOT_CONFIGURED"
            db.commit()
            return
        reference = send_otp(
            contact,
            "email",
            code,
            purpose,
            delivery_route="email",
            idempotency_key=f"muse-email-otp-{challenge_id}-{challenge.code_hash[:12]}",
        )
        challenge.delivery_reference = reference[:160]
        challenge.delivery_channel = "mock" if reference.startswith("dev-mock:") else "email"
        challenge.delivery_status = "SENT"
        challenge.delivery_error_code = None
        db.commit()
        logger.info("OTP email delivery accepted", extra={"challenge_id": str(challenge_id), "delivery_channel": challenge.delivery_channel})
    except OtpDeliveryError:
        db.rollback()
        challenge = db.get(AuthChallenge, challenge_id)
        if challenge is not None:
            challenge.delivery_status = "FAILED"
            challenge.delivery_error_code = "DELIVERY_FAILED"
            db.commit()
        logger.warning("OTP email delivery failed", extra={"challenge_id": str(challenge_id)})
    finally:
        db.close()


def _set_session_cookie(response: Response, token: str, settings) -> None:
    response.set_cookie(
        key="muse_session",
        value=token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=settings.app_env != "development",
        samesite="lax",
        path="/",
    )


def _prepare_email_verification(challenge: AuthChallenge, settings) -> str | None:
    """Prepare a code for local delivery, or a non-code placeholder for queued production delivery."""
    if settings.app_env == "development":
        code = generate_one_time_code()
        challenge.code_hash = hash_one_time_code(code, settings.otp_pepper, str(challenge.id))
        return code

    # The durable queue receives only a UUID. The worker creates the code after
    # dequeue, persists only its HMAC, and sends it from process memory.
    challenge.code_hash = hash_one_time_code(f"unissued:{challenge.id}", settings.otp_pepper, str(challenge.id))
    return None


def _enqueue_email_verification(
    challenge_id: UUID,
    contact: str,
    purpose: str,
    code: str | None,
    background_tasks: BackgroundTasks,
    settings,
    db: Session,
) -> None:
    # Persist challenge before publishing so the worker can safely load it.
    db.commit()
    if settings.app_env == "development":
        if not code:
            raise HTTPException(status_code=500, detail="Could not prepare the local email code.")
        background_tasks.add_task(_deliver_email_challenge, challenge_id, contact, code, purpose)
        return
    try:
        celery_app.send_task("muse_api.deliver_email_otp", args=[str(challenge_id)])
    except Exception as exc:
        challenge = db.get(AuthChallenge, challenge_id)
        if challenge is not None:
            challenge.delivery_status = "FAILED"
            challenge.delivery_error_code = "QUEUE_UNAVAILABLE"
            db.commit()
        raise HTTPException(status_code=503, detail="Email delivery is temporarily unavailable. Try again shortly.") from exc


@router.post("/otp/start", response_model=AuthOtpStartResponse, status_code=status.HTTP_202_ACCEPTED)
def start_otp(
    payload: AuthOtpStartRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthOtpStartResponse:
    channel, contact = _normalize_contact(payload.contact)
    _enforce_account_flow(db, contact, payload.flow)
    if payload.flow == "SIGN_UP" and (not payload.full_name or not payload.role):
        raise HTTPException(status_code=422, detail="Add your name and choose whether you are finding a home or listing one.")
    settings = get_settings()
    if not otp_delivery_configured(channel):
        if channel == "email":
            raise HTTPException(
                status_code=503,
                detail="Email code delivery is not configured. Set RESEND_API_KEY and RESEND_SENDER (or EMAIL_FROM), then restart the API.",
            )
        raise HTTPException(status_code=503, detail="Code delivery is not configured for this contact method yet.")
    _rate_limit(request, contact, settings)

    challenge_id = uuid4()
    code = generate_one_time_code()
    now = utc_now()
    db.execute(
        update(AuthChallenge)
        .where(
            AuthChallenge.contact_normalized == contact,
            AuthChallenge.purpose == payload.flow,
            AuthChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    challenge = AuthChallenge(
        id=challenge_id,
        contact_normalized=contact,
        purpose=payload.flow,
        code_hash=hash_one_time_code(code, settings.otp_pepper, str(challenge_id)),
        signup_full_name=payload.full_name if payload.flow == "SIGN_UP" else None,
        signup_role=payload.role if payload.flow == "SIGN_UP" else None,
        expires_at=now + OTP_TTL,
        attempts=0,
        delivery_channel="email" if channel == "email" else "sms_dnd",
        delivery_status="PENDING",
        last_sent_at=now,
        created_at=now,
    )
    db.add(challenge)
    db.commit()

    try:
        reference = send_otp(
            contact,
            channel,
            code,
            payload.flow,
            delivery_route="sms_dnd" if channel == "phone" else "email",
            idempotency_key=str(challenge_id),
        )
    except OtpDeliveryError as exc:
        challenge.consumed_at = utc_now()
        challenge.delivery_status = "FAILED"
        challenge.delivery_error_code = "DELIVERY_FAILED"
        db.commit()
        raise HTTPException(status_code=503, detail="We could not send your code. Check the contact details or try again shortly.") from exc

    challenge.delivery_reference = reference[:160]
    challenge.delivery_channel = "mock" if reference.startswith("dev-mock:") else ("email" if channel == "email" else "sms_dnd")
    challenge.delivery_status = "SENT"
    db.commit()
    memory_inbox = reference.startswith("dev-inbox:") or (
        reference.startswith("dev-mock:") and settings.app_env == "development" and settings.dev_otp_email_enabled
    )
    mailpit_inbox = reference.startswith("dev-mailpit:")
    message = (
        "Your local test code is ready. Open the development inbox to view it."
        if memory_inbox
        else "Your local test email was captured. Open Mailpit at http://localhost:8025."
        if mailpit_inbox
        else "A development mock accepted this code request. No message was sent externally."
        if reference.startswith("dev-mock:")
        else "If this contact can receive a code, we have sent one. Check your messages."
    )
    return AuthOtpStartResponse(
        challenge_id=challenge_id,
        message=message,
        expires_in_seconds=int(OTP_TTL.total_seconds()),
        dev_inbox_available=memory_inbox,
        resend_available_in_seconds=int(OTP_RESEND_COOLDOWN.total_seconds()),
    )


@router.post("/otp/{challenge_id}/resend", response_model=AuthOtpResendResponse, status_code=status.HTTP_202_ACCEPTED)
def resend_otp(
    challenge_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    account: Account | None = Depends(_optional_current_account),
    db: Session = Depends(get_db),
) -> AuthOtpResendResponse:
    settings = get_settings()
    if not settings.otp_pepper:
        raise HTTPException(status_code=503, detail="Secure sign-in is not configured yet.")
    challenge = db.scalar(select(AuthChallenge).where(AuthChallenge.id == challenge_id).with_for_update())
    if challenge is None or challenge.purpose not in {"SIGN_IN", "SIGN_UP", "EMAIL_VERIFY"} or challenge.consumed_at is not None:
        raise HTTPException(status_code=404, detail="This code request is no longer available. Start again.")
    if challenge.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=410, detail="This code request has reached its attempt limit. Start again.")
    if challenge.purpose == "EMAIL_VERIFY" and (account is None or challenge.account_id != account.id):
        raise HTTPException(status_code=404, detail="This code request is no longer available. Start again.")

    now = utc_now()
    last_sent = challenge.last_sent_at or challenge.created_at
    elapsed_seconds = seconds_since(last_sent, now=now)
    wait_seconds = max(0, int(RESEND_COOLDOWN_SECONDS - elapsed_seconds + 0.999))
    if wait_seconds > 0:
        raise HTTPException(status_code=429, detail=f"You can request another code in {wait_seconds} seconds.", headers={"Retry-After": str(wait_seconds)})

    channel = "email" if "@" in challenge.contact_normalized else "phone"
    delivery_route = resend_route(channel, elapsed_seconds=elapsed_seconds)
    if not otp_delivery_configured(channel, route=delivery_route):
        raise HTTPException(status_code=503, detail="The secure resend route is not enabled for this contact yet.")
    _rate_limit(request, challenge.contact_normalized, settings)
    if challenge.purpose == "EMAIL_VERIFY":
        challenge.expires_at = now + OTP_TTL
        challenge.delivery_status = "PENDING"
        challenge.delivery_error_code = None
        challenge.last_sent_at = now
        challenge.resend_count += 1
        challenge.code_hash = hash_one_time_code(f"unissued:{challenge.id}", settings.otp_pepper, str(challenge.id))
        code = _prepare_email_verification(challenge, settings)
        _enqueue_email_verification(
            challenge.id,
            challenge.contact_normalized,
            challenge.purpose,
            code,
            background_tasks,
            settings,
            db,
        )
        return AuthOtpResendResponse(
            challenge_id=challenge.id,
            message="A new email code is being sent. You can continue browsing while it arrives.",
            expires_in_seconds=int(OTP_TTL.total_seconds()),
            delivery_channel="email",
        )

    code = generate_one_time_code()
    code_hash = hash_one_time_code(code, settings.otp_pepper, str(challenge.id))
    try:
        reference = send_otp(
            challenge.contact_normalized,
            channel,
            code,
            challenge.purpose,
            delivery_route=delivery_route,
            idempotency_key=f"muse-otp-resend-{challenge.id}-{challenge.resend_count + 1}",
        )
    except OtpDeliveryError as exc:
        raise HTTPException(status_code=503, detail="We could not resend your code. Try again shortly.") from exc
    challenge.code_hash = code_hash
    challenge.expires_at = now + OTP_TTL
    challenge.delivery_reference = reference[:160]
    challenge.delivery_channel = "mock" if reference.startswith("dev-mock:") else delivery_route
    challenge.delivery_status = "SENT"
    challenge.delivery_error_code = None
    challenge.last_sent_at = now
    challenge.resend_count += 1
    db.commit()
    return AuthOtpResendResponse(
        challenge_id=challenge.id,
        message="A new code has been sent. Check your WhatsApp messages.",
        expires_in_seconds=int(OTP_TTL.total_seconds()),
        delivery_channel="whatsapp_otp",
    )


@router.get("/dev/inbox", include_in_schema=False)
def local_dev_inbox(
    request: Request,
    response: Response,
    contact: str = Query(min_length=5, max_length=254),
) -> dict[str, list[dict[str, str]]]:
    """Read only the local test inbox; unavailable outside development/loopback."""
    client_host = request.client.host if request.client else ""
    try:
        is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_loopback = False
    if not is_loopback or not local_dev_inbox_enabled():
        raise HTTPException(status_code=404, detail="Not found.")
    channel, normalized_contact = _normalize_contact(contact)
    inbox_settings = get_settings()
    if channel != "email" and not (inbox_settings.app_env == "development" and inbox_settings.dev_otp_mock_delivery_enabled):
        raise HTTPException(status_code=404, detail="Not found.")
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return {"messages": read_local_dev_inbox(normalized_contact)}


@router.post("/email/otp/start", response_model=EmailVerificationStartResponse, status_code=status.HTTP_202_ACCEPTED)
def start_email_verification(
    payload: EmailVerificationStartRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> EmailVerificationStartResponse:
    channel, email = _normalize_contact(payload.email)
    if channel != "email":
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    if account.email_normalized == email and account.email_verified_at is not None:
        raise HTTPException(status_code=409, detail="This email is already verified on your account.")
    claimed = db.scalar(select(Account.id).where(Account.email_normalized == email, Account.id != account.id))
    if claimed is not None:
        raise HTTPException(status_code=409, detail="This email is already linked to another account.")

    settings = get_settings()
    if not settings.otp_pepper:
        raise HTTPException(status_code=503, detail="Email verification is not configured securely yet.")
    if not otp_delivery_configured("email"):
        raise HTTPException(status_code=503, detail="Email verification delivery is not configured yet.")
    _rate_limit(request, email, settings)

    challenge_id = uuid4()
    now = utc_now()
    db.execute(
        update(AuthChallenge)
        .where(
            AuthChallenge.account_id == account.id,
            AuthChallenge.purpose == "EMAIL_VERIFY",
            AuthChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    challenge = AuthChallenge(
        id=challenge_id,
        account_id=account.id,
        contact_normalized=email,
        purpose="EMAIL_VERIFY",
        code_hash=hash_one_time_code(f"unissued:{challenge_id}", settings.otp_pepper, str(challenge_id)),
        expires_at=now + OTP_TTL,
        attempts=0,
        delivery_channel="email",
        delivery_status="PENDING",
        last_sent_at=now,
        created_at=now,
    )
    code = _prepare_email_verification(challenge, settings)
    db.add(challenge)
    _enqueue_email_verification(challenge_id, email, "EMAIL_VERIFY", code, background_tasks, settings, db)
    return EmailVerificationStartResponse(
        challenge_id=challenge_id,
        message="Email verification is underway. Browsing and phone sign-in remain available while you wait.",
        expires_in_seconds=int(OTP_TTL.total_seconds()),
    )


@router.post("/email/otp/verify", response_model=EmailVerificationConfirmResponse)
def verify_email_address(
    payload: EmailVerificationConfirmRequest,
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> EmailVerificationConfirmResponse:
    settings = get_settings()
    if not settings.otp_pepper:
        raise HTTPException(status_code=503, detail="Email verification is not configured securely yet.")
    challenge = db.scalar(
        select(AuthChallenge)
        .where(
            AuthChallenge.id == payload.challenge_id,
            AuthChallenge.account_id == account.id,
            AuthChallenge.purpose == "EMAIL_VERIFY",
        )
        .with_for_update()
    )
    now = utc_now()
    if challenge is None or challenge.delivery_status == "FAILED" or not challenge_is_usable(
        expires_at=challenge.expires_at if challenge else now,
        attempts=challenge.attempts if challenge else OTP_MAX_ATTEMPTS,
        consumed_at=challenge.consumed_at if challenge else now,
        now=now,
    ):
        raise HTTPException(status_code=410, detail="This email code has expired. Request a new one.")
    if challenge.delivery_status == "PENDING":
        raise HTTPException(status_code=409, detail="The email is still being sent. Check again shortly.")
    challenge.attempts += 1
    if not verify_one_time_code(payload.code, challenge.code_hash, settings.otp_pepper, str(challenge.id)):
        db.commit()
        raise HTTPException(status_code=400, detail="That code is not correct. Check it and try again.")

    other_account = db.scalar(
        select(Account.id).where(Account.email_normalized == challenge.contact_normalized, Account.id != account.id)
    )
    challenge.consumed_at = now
    if other_account is not None:
        db.commit()
        raise HTTPException(status_code=409, detail="This email is already linked to another account.")
    account.email_normalized = challenge.contact_normalized
    account.email_verified_at = now
    db.commit()
    return EmailVerificationConfirmResponse(email_verified=True, message="Your email address is verified.")


@router.post("/otp/verify", response_model=AuthOtpVerifyResponse)
def verify_otp(
    payload: AuthOtpVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthOtpVerifyResponse:
    settings = get_settings()
    if not settings.otp_pepper:
        raise HTTPException(status_code=503, detail="Secure sign-in is not configured yet.")
    source_ip = request.client.host if request.client else "unknown"
    ip_key = hash_identity_reference(source_ip, settings.otp_pepper)
    if settings.app_env == "development" and settings.dev_otp_memory_rate_limit_enabled:
        _dev_rate_limit(f"verify:ip:{ip_key}", 30, 3600)
    else:
        try:
            redis = Redis.from_url(settings.celery_broker_url, socket_connect_timeout=1, socket_timeout=1)
            attempts = int(redis.eval(_RATE_LIMIT_SCRIPT, 1, f"muse:otp:verify:ip:{ip_key}", 3600))
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Secure sign-in is temporarily unavailable.") from exc
        finally:
            if "redis" in locals():
                redis.close()
        if attempts > 30:
            raise HTTPException(status_code=429, detail="Too many code checks. Wait a little and try again.")

    challenge = db.scalar(select(AuthChallenge).where(AuthChallenge.id == payload.challenge_id).with_for_update())
    now = utc_now()
    if challenge is None or not challenge_is_usable(
        expires_at=challenge.expires_at,
        attempts=challenge.attempts,
        consumed_at=challenge.consumed_at,
        now=now,
    ):
        raise HTTPException(status_code=410, detail="This code has expired. Request a new one.")
    if challenge.purpose == "EMAIL_VERIFY":
        raise HTTPException(status_code=400, detail="Use the email verification endpoint for this code.")
    if challenge.delivery_status == "PENDING":
        raise HTTPException(status_code=409, detail="Your code is still being sent. Check again shortly.")
    if challenge.delivery_status == "FAILED":
        raise HTTPException(status_code=410, detail="This code could not be delivered. Request a new one.")
    challenge.attempts += 1
    if not verify_one_time_code(payload.code, challenge.code_hash, settings.otp_pepper, str(challenge.id)):
        db.commit()
        raise HTTPException(status_code=400, detail="That code is not correct. Check it and try again.")

    challenge.consumed_at = now
    is_email = "@" in challenge.contact_normalized
    contact_filter = (
        Account.email_normalized == challenge.contact_normalized
        if is_email
        else Account.phone_e164 == challenge.contact_normalized
    )
    account = db.scalar(select(Account).where(contact_filter).with_for_update())
    if challenge.purpose == "SIGN_UP" and account is not None:
        # A parallel signup may have claimed this unique contact after the
        # challenge was issued. Consume this challenge and never sign in to it.
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already uses this email or phone. Sign in to continue.",
        )
    if account is None and challenge.purpose == "SIGN_UP":
        account = Account(
            full_name=challenge.signup_full_name,
            email_normalized=challenge.contact_normalized if is_email else None,
            phone_e164=None if is_email else challenge.contact_normalized,
            status="PENDING_VERIFICATION",
            kyc_status="PENDING",
            bvn_verified=False,
            email_verified_at=now if is_email else None,
        )
        account.roles.append(AccountRole(role=challenge.signup_role or "TENANT"))
        db.add(account)
        try:
            db.flush()
        except IntegrityError as exc:
            # Two valid signup challenges can race for the same unique contact.
            # Roll back the losing insert and permanently consume its challenge.
            db.rollback()
            losing_challenge = db.get(AuthChallenge, payload.challenge_id)
            if losing_challenge is not None:
                losing_challenge.consumed_at = utc_now()
                db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account already uses this email or phone. Sign in to continue.",
            ) from exc
    elif account is None:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account is registered with this email or phone. Create an account first.",
        )

    if account.status in {"SUSPENDED", "CLOSED"}:
        db.commit()
        raise HTTPException(status_code=403, detail="This account cannot sign in. Contact support for help.")
    if is_email and account.email_verified_at is None:
        account.email_verified_at = now

    token = create_session_token()
    session = UserSession(
        account_id=account.id,
        token_hash=hash_session_token(token),
        expires_at=now + SESSION_TTL,
        created_at=now,
        last_seen_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(account)
    pending = account.status == "PENDING_VERIFICATION" or account.kyc_status != "VERIFIED"
    if payload.client == "WEB":
        response.set_cookie(
            key="muse_session",
            value=token,
            max_age=int(SESSION_TTL.total_seconds()),
            httponly=True,
            secure=settings.app_env != "development",
            samesite="lax",
            path="/",
        )
        returned_token = None
    else:
        returned_token = token
    return AuthOtpVerifyResponse(
        access_token=returned_token,
        token_type="bearer" if returned_token else None,
        account=_account_response(account),
        next_step="IDENTITY_VERIFICATION" if pending else "DASHBOARD",
        message="Your account is ready for identity verification." if pending else "You are signed in.",
    )


@router.get("/me", response_model=AuthAccountResponse)
def get_me(account: Account = Depends(get_current_account)) -> AuthAccountResponse:
    return _account_response(account)


@router.post("/session/refresh", response_model=SessionRefreshResponse)
def refresh_session(
    request: Request,
    response: Response,
    credentials=Depends(bearer_scheme),
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> SessionRefreshResponse:
    raw = credentials.credentials if credentials else request.cookies.get("muse_session")
    if not raw:
        raise HTTPException(status_code=401, detail="Sign in to refresh this session.")
    session = db.scalar(
        select(UserSession)
        .where(
            UserSession.account_id == account.id,
            UserSession.token_hash == hash_session_token(raw),
            UserSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    now = utc_now()
    session_expires = session.expires_at if session is not None else now
    if session_expires.tzinfo is None:
        session_expires = session_expires.replace(tzinfo=now.tzinfo)
    if session is None or session_expires <= now:
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")

    token = create_session_token()
    session.revoked_at = now
    db.add(
        UserSession(
            account_id=account.id,
            token_hash=hash_session_token(token),
            expires_at=now + SESSION_TTL,
            created_at=now,
            last_seen_at=now,
        )
    )
    db.commit()
    if credentials is None:
        _set_session_cookie(response, token, get_settings())
        return SessionRefreshResponse()
    return SessionRefreshResponse(access_token=token, token_type="bearer")


@router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(
    request: Request,
    response: Response,
    credentials=Depends(bearer_scheme),
    account: Account = Depends(get_current_account),
    db: Session = Depends(get_db),
) -> None:
    raw = credentials.credentials if credentials else request.cookies.get("muse_session")
    if not raw:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    session = db.scalar(
        select(UserSession).where(
            UserSession.account_id == account.id,
            UserSession.token_hash == hash_session_token(raw),
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None:
        raise HTTPException(status_code=401, detail="This session has already ended.")
    session.revoked_at = utc_now()
    db.commit()
    response.delete_cookie(
        key="muse_session",
        path="/",
        secure=get_settings().app_env != "development",
        httponly=True,
        samesite="lax",
    )
