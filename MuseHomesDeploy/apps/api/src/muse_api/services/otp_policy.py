"""Deterministic OTP resend policy shared by the API and unit tests."""

from __future__ import annotations

from datetime import datetime, timezone

RESEND_COOLDOWN_SECONDS = 45
CONTACT_REQUEST_LIMIT = 3
CONTACT_REQUEST_WINDOW_SECONDS = 60 * 60
DEV_RATE_LIMITS: dict[str, list[float]] = {}


def consume_memory_rate_limit(bucket: str, limit: int, window_seconds: int, *, now: float) -> bool:
    """Record one request in the development-only in-memory limiter."""
    events = [stamp for stamp in DEV_RATE_LIMITS.get(bucket, []) if now - stamp < window_seconds]
    if len(events) >= limit:
        DEV_RATE_LIMITS[bucket] = events
        return False
    events.append(now)
    DEV_RATE_LIMITS[bucket] = events
    if len(DEV_RATE_LIMITS) > 2000:
        expired = [key for key, stamps in DEV_RATE_LIMITS.items() if not stamps or now - stamps[-1] >= 3600]
        for key in expired:
            DEV_RATE_LIMITS.pop(key, None)
    return True


def resend_route(contact_channel: str, *, elapsed_seconds: float) -> str:
    """After the cooldown, route phone resends to WhatsApp OTP; keep email on email."""
    if elapsed_seconds < RESEND_COOLDOWN_SECONDS:
        raise ValueError("Resend cooldown has not elapsed.")
    if contact_channel == "phone":
        return "whatsapp_otp"
    if contact_channel == "email":
        return "email"
    raise ValueError("Unsupported OTP contact channel.")


def seconds_since(timestamp: datetime, *, now: datetime) -> float:
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return max(0.0, (now - timestamp).total_seconds())
