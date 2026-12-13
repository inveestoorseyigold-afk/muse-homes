"""Cryptographic helpers. Secrets must come from deployment secret storage."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

OTP_TTL = timedelta(minutes=10)
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN = timedelta(seconds=45)
SESSION_TTL = timedelta(days=30)


def generate_one_time_code() -> str:
    """Generate a six-digit code. Send it only through a configured delivery provider."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_one_time_code(code: str, pepper: str, challenge_id: str) -> str:
    if not pepper:
        raise ValueError("OTP pepper must be configured in secret storage.")
    return hmac.new(pepper.encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def verify_one_time_code(code: str, stored_hash: str, pepper: str, challenge_id: str) -> bool:
    candidate = hash_one_time_code(code, pepper, challenge_id)
    return hmac.compare_digest(candidate, stored_hash)


def challenge_is_usable(*, expires_at: datetime, attempts: int, consumed_at: datetime | None, now: datetime | None = None) -> bool:
    now = now or utc_now()
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return consumed_at is None and attempts < OTP_MAX_ATTEMPTS and now < expires_at


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session_token() -> str:
    return secrets.token_urlsafe(48)


def hash_identity_reference(value: str, pepper: str) -> str:
    """Create a keyed identifier; never store NIN/BVN values as ordinary hashes."""
    if not pepper:
        raise ValueError("Identity HMAC key must be configured in secret storage.")
    normalized = "".join(value.split()).upper()
    return hmac.new(pepper.encode(), normalized.encode(), hashlib.sha256).hexdigest()


def verify_paystack_webhook(raw_body: bytes, signature: str | None, secret: str) -> bool:
    """Verify the provider signature over exact request bytes before processing events."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)

