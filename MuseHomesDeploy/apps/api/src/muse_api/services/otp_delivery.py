"""Server-side OTP delivery adapters for Termii SMS and Resend/Postmark email."""

from __future__ import annotations

import re
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from muse_api.config import get_settings


class OtpDeliveryError(RuntimeError):
    """Safe delivery failure; callers must not expose provider response bodies."""


_DEV_MAILBOX: list[dict[str, str | datetime]] = []
logger = logging.getLogger(__name__)


def local_dev_inbox_enabled() -> bool:
    settings = get_settings()
    return bool(
        settings.app_env == "development"
        and settings.dev_otp_email_enabled
        and settings.dev_otp_email_transport in {"memory", "mailpit"}
        and settings.otp_pepper
    )


def read_local_dev_inbox(contact: str) -> list[dict[str, str]]:
    now = datetime.now(timezone.utc)
    _DEV_MAILBOX[:] = [item for item in _DEV_MAILBOX if item["expires_at"] > now]
    messages = [item for item in _DEV_MAILBOX if item["contact"] == contact]
    return [
        {
            "code": str(item["code"]),
            "subject": str(item["subject"]),
            "created_at": str(item["created_at"].isoformat()),
            "expires_at": str(item["expires_at"].isoformat()),
        }
        for item in reversed(messages)
    ]


def _selected_email_provider_configured(settings) -> bool:
    if settings.email_otp_provider == "resend":
        return bool(settings.resend_api_key and settings.resend_sender)
    if settings.email_otp_provider == "postmark":
        return bool(settings.postmark_server_token and settings.postmark_sender)
    return False


def otp_delivery_configured(channel: str, *, route: str | None = None) -> bool:
    settings = get_settings()
    if channel == "phone":
        route = route or "sms_dnd"
        if route == "whatsapp_otp":
            if settings.app_env == "development" and not settings.termii_api_key and settings.dev_otp_mock_delivery_enabled:
                return True
            return bool(
                settings.otp_pepper
                and settings.termii_api_key
                and settings.termii_whatsapp_otp_enabled
                and settings.termii_whatsapp_device
                and urlsplit(settings.termii_base_url).scheme == "https"
                and urlsplit(settings.termii_base_url).netloc
            )
        parsed = urlsplit(settings.termii_base_url)
        real_provider = bool(
            settings.otp_pepper
            and settings.termii_api_key
            and parsed.scheme == "https"
            and parsed.netloc
            and re.fullmatch(r"[A-Za-z0-9]{3,11}", settings.termii_sender_id)
        )
        return real_provider or (settings.app_env == "development" and settings.dev_otp_mock_delivery_enabled)
    if channel == "email":
        if settings.email_otp_provider == "resend":
            return bool(settings.otp_pepper and settings.resend_api_key and settings.resend_sender)
        if settings.email_otp_provider == "postmark":
            return bool(settings.otp_pepper and settings.postmark_server_token and settings.postmark_sender)
        return False
    return False


def _post_json(url: str, payload: dict, headers: dict[str, str], timeout: float) -> dict:
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise OtpDeliveryError("OTP provider returned an invalid response.")
            return body
    except OtpDeliveryError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OtpDeliveryError("OTP delivery provider is unavailable.") from exc


def _safe_mock_delivery(channel: str, route: str) -> str:
    logger.info("OTP mock delivery accepted", extra={"channel": channel, "route": route})
    return "dev-mock:accepted"


def send_otp(
    contact: str,
    channel: str,
    code: str,
    purpose: str,
    *,
    delivery_route: str | None = None,
    idempotency_key: str | None = None,
) -> str:
    """Send a short-lived code using a real provider or an isolated local inbox."""
    settings = get_settings()
    timeout = float(settings.otp_delivery_timeout_seconds)
    if channel == "phone":
        base = settings.termii_base_url.rstrip("/")
        parsed = urlsplit(base)
        route = delivery_route or "sms_dnd"
        if settings.app_env == "development" and not settings.termii_api_key and settings.dev_otp_mock_delivery_enabled:
            if settings.dev_otp_email_enabled and settings.otp_pepper:
                now = datetime.now(timezone.utc)
                _DEV_MAILBOX[:] = [item for item in _DEV_MAILBOX if item["expires_at"] > now]
                _DEV_MAILBOX.append({"contact": contact, "code": code, "subject": "Your Muse Homes sign-in code", "created_at": now, "expires_at": now + timedelta(minutes=10)})
                del _DEV_MAILBOX[:-100]
            return _safe_mock_delivery(channel, route)
        sender = settings.termii_sender_id if route == "sms_dnd" else settings.termii_whatsapp_device
        if not settings.termii_api_key or not parsed.scheme == "https" or not parsed.netloc:
            raise OtpDeliveryError("Phone OTP delivery is not configured.")
        if route not in {"sms_dnd", "whatsapp_otp"}:
            raise OtpDeliveryError("Phone OTP route is not supported.")
        if route == "whatsapp_otp" and not settings.termii_whatsapp_otp_enabled:
            raise OtpDeliveryError("WhatsApp OTP delivery is not enabled for this Termii account.")
        if not sender or (route == "sms_dnd" and not re.fullmatch(r"[A-Za-z0-9]{3,11}", sender)):
            raise OtpDeliveryError("Phone OTP sender ID is not configured.")
        phone = contact.removeprefix("+")
        body = _post_json(
            f"{base}/api/sms/send",
            {
                "api_key": settings.termii_api_key,
                "to": phone,
                "from": sender,
                "sms": f"Muse Homes verification code: {code}. It expires in 10 minutes. Do not share it.",
                "type": "plain",
                "channel": "dnd" if route == "sms_dnd" else "whatsapp_otp",
            },
            {"Content-Type": "application/json"},
            timeout,
        )
        if not (body.get("message_id") or body.get("message_id_str") or str(body.get("code", "")).lower() == "ok" or str(body.get("status", "")) == "200"):
            raise OtpDeliveryError("Phone OTP delivery failed.")
        return str(body.get("message_id_str") or body.get("message_id") or "termii-accepted")

    if channel == "email":
        if settings.email_otp_provider == "resend":
            if not settings.resend_api_key or not settings.resend_sender:
                raise OtpDeliveryError("Email OTP delivery is not configured.")
            body = _post_json(
                "https://api.resend.com/emails",
                {
                    "from": settings.resend_sender,
                    "to": [contact],
                    "subject": "Your Muse Homes sign-in code",
                    "text": f"Your Muse Homes code is {code}. It expires in 10 minutes. Do not share it.",
                },
                {
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                    **({"Idempotency-Key": idempotency_key} if idempotency_key else {}),
                },
                timeout,
            )
            if not body.get("id"):
                raise OtpDeliveryError("Email OTP delivery failed.")
            return str(body["id"])

        if settings.email_otp_provider != "postmark":
            raise OtpDeliveryError("Selected email OTP provider is not supported.")
        if not settings.postmark_server_token or not settings.postmark_sender:
            raise OtpDeliveryError("Email OTP delivery is not configured.")
        body = _post_json(
            "https://api.postmarkapp.com/email",
            {
                "From": settings.postmark_sender,
                "To": contact,
                "Subject": "Your Muse Homes sign-in code",
                "TextBody": f"Your Muse Homes code is {code}. It expires in 10 minutes. Do not share it.",
                "MessageStream": "outbound",
            },
            {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-Postmark-Server-Token": settings.postmark_server_token,
            },
            timeout,
        )
        try:
            error_code = int(body.get("ErrorCode", -1))
        except (TypeError, ValueError):
            error_code = -1
        if error_code != 0:
            raise OtpDeliveryError("Email OTP delivery failed.")
        return str(body.get("MessageID") or "postmark-accepted")

    raise OtpDeliveryError("Unsupported OTP delivery channel.")
