"""Server-side Dojah and Paystack adapters; never log request or response bodies."""
from __future__ import annotations

from typing import Any
import httpx

from muse_api.config import get_settings


class ProviderUnavailable(RuntimeError):
    pass


class IdentityProviderError(RuntimeError):
    pass


def _settings():
    return get_settings()


def _post_dojah(path: str, payload: dict[str, str]) -> dict[str, Any]:
    settings = _settings()
    try:
        response = httpx.post(
            f"{settings.dojah_base_url.rstrip('/')}{path}",
            headers={"Authorization": settings.dojah_secret_key, "AppId": settings.dojah_app_id},
            json=payload,
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise ProviderUnavailable("Dojah could not be reached.") from exc
    if response.status_code >= 500 or response.status_code == 429:
        raise ProviderUnavailable("Dojah is temporarily unavailable.")
    try:
        body = response.json()
    except ValueError as exc:
        raise IdentityProviderError("Dojah returned an invalid response.") from exc
    if response.status_code >= 400 or not isinstance(body, dict):
        raise IdentityProviderError("Dojah could not verify this identity.")
    return body


def _entity(body: dict[str, Any]) -> dict[str, Any]:
    entity = body.get("entity") or body.get("data") or {}
    return entity if isinstance(entity, dict) else {}


def _provider_success(body: dict[str, Any]) -> bool:
    return body.get("status") is True or str(body.get("status", "")).casefold() in {"success", "successful"}


def _explicit_true(value: Any) -> bool:
    return value is True or str(value).casefold() in {"true", "passed", "pass", "real", "matched", "success", "successful"}


def dojah_nin_selfie(*, identity_type: str, identity_number: str, selfie_image: str) -> dict[str, Any]:
    settings = _settings()
    if not settings.dojah_app_id or not settings.dojah_secret_key:
        raise ProviderUnavailable("Dojah is not configured.")
    endpoint = "/api/v1/kyc/nin/verify" if identity_type == "NIN" else "/v1/kyc/bvn/verify"
    body = _post_dojah(endpoint, {identity_type.casefold(): identity_number, "selfie_image": selfie_image})
    entity = _entity(body)
    selfie_verification = entity.get("selfie_verification")
    selfie_verification = selfie_verification if isinstance(selfie_verification, dict) else {}
    match = selfie_verification.get("match", entity.get("selfie_match", entity.get("match")))
    selfie_match = _explicit_true(match)
    live_body = _post_dojah("/api/v1/ml/liveness", {"image": selfie_image})
    live_entity = _entity(live_body)
    live_value = live_entity.get("liveness", live_entity.get("is_live", live_entity.get("result")))
    if isinstance(live_value, dict):
        live_value = live_value.get("status", live_value.get("passed", live_value.get("result")))
    score = live_entity.get("liveness_score", live_entity.get("score"))
    score_passed = False
    if isinstance(score, (int, float)) and not isinstance(score, bool):
        score_passed = score >= 65
    live = _provider_success(live_body) and (_explicit_true(live_value) or score_passed)
    successful = _provider_success(body)
    full_name = " ".join(str(entity.get(key) or "").strip() for key in ("first_name", "middle_name", "last_name")).strip()
    if not full_name:
        full_name = str(entity.get("full_name") or entity.get("name") or "").strip()
    return {
        "verified": bool(successful and selfie_match and live and full_name),
        "legal_name": full_name,
        "reference": str(body.get("reference_id") or body.get("request_id") or body.get("id") or "")[:160] or None,
        "liveness_reference": str(live_body.get("reference_id") or live_body.get("request_id") or live_body.get("id") or "")[:160] or None,
    }


def paystack_resolve_account(*, account_number: str, bank_code: str) -> dict[str, str]:
    settings = _settings()
    if not settings.paystack_secret_key:
        raise ProviderUnavailable("Paystack is not configured.")
    try:
        response = httpx.get(
            "https://api.paystack.co/bank/resolve",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            params={"account_number": account_number, "bank_code": bank_code},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise ProviderUnavailable("Paystack could not be reached.") from exc
    if response.status_code >= 500 or response.status_code == 429:
        raise ProviderUnavailable("Paystack is temporarily unavailable.")
    try:
        body = response.json()
    except ValueError as exc:
        raise IdentityProviderError("Paystack returned an invalid response.") from exc
    data = body.get("data") if isinstance(body, dict) else None
    if response.status_code >= 400 or body.get("status") is not True or not isinstance(data, dict):
        raise IdentityProviderError("The bank account could not be resolved.")
    name = str(data.get("account_name") or "").strip()
    if not name:
        raise IdentityProviderError("The bank did not return an account name.")
    return {"account_name": name, "reference": str(data.get("account_number") or "")[-4:]}


def paystack_create_manual_subaccount(*, account_number: str, bank_code: str, business_name: str, email: str | None) -> str:
    settings = _settings()
    if not settings.paystack_secret_key:
        raise ProviderUnavailable("Paystack is not configured.")
    payload = {
        "business_name": business_name[:100],
        "settlement_bank": bank_code,
        "account_number": account_number,
        "percentage_charge": 0,
        "settlement_schedule": "manual",
    }
    if email:
        payload["primary_contact_email"] = email
    try:
        response = httpx.post(
            "https://api.paystack.co/subaccount",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            json=payload,
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise ProviderUnavailable("Paystack could not be reached.") from exc
    if response.status_code >= 500 or response.status_code == 429:
        raise ProviderUnavailable("Paystack is temporarily unavailable.")
    try:
        body = response.json()
    except ValueError as exc:
        raise IdentityProviderError("Paystack returned an invalid response.") from exc
    data = body.get("data") if isinstance(body, dict) else None
    code = data.get("subaccount_code") if isinstance(data, dict) else None
    if response.status_code >= 400 or body.get("status") is not True or not code:
        raise IdentityProviderError("The manual-settlement subaccount could not be created.")
    if str(data.get("settlement_schedule", "")).casefold() != "manual":
        raise IdentityProviderError("Paystack did not confirm manual settlement.")
    return str(code)[:80]
