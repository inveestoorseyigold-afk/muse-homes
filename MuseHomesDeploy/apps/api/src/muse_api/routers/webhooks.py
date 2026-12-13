from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from muse_api.config import get_settings
from muse_api.database import get_db
from muse_api.models import PaymentWebhookEvent
from muse_api.security import verify_paystack_webhook

router = APIRouter(prefix="/webhooks", tags=["provider callbacks"])


@router.post("/paystack", status_code=status.HTTP_202_ACCEPTED)
async def receive_paystack_event(
    request: Request,
    x_paystack_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Verify and durably record an idempotent event; financial state is not changed here."""
    secret = get_settings().paystack_webhook_secret
    if not secret:
        raise HTTPException(status_code=503, detail="Payment callback is not configured.")
    raw_body = await request.body()
    if not verify_paystack_webhook(raw_body, x_paystack_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid provider signature.")
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid callback body.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("event"), str):
        raise HTTPException(status_code=400, detail="Missing provider event type.")

    # Paystack's data.id is a provider event/transaction identifier. Persist a digest,
    # not the full payload, which may contain personal data. Provider API verification
    # still has to confirm the amount, currency, account and reference before processing.
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    transaction_id = str(data.get("id") or data.get("reference") or "").strip()
    if not transaction_id:
        raise HTTPException(status_code=400, detail="Missing provider event identifier.")
    event_id = f"{payload['event']}:{transaction_id}"[:160]
    event = PaymentWebhookEvent(
        provider="PAYSTACK",
        provider_event_id=event_id,
        event_type=payload["event"][:80],
        payload_sha256=hashlib.sha256(raw_body).hexdigest(),
    )
    try:
        db.add(event)
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"status": "accepted", "message": "Duplicate event already recorded."}
    return {"status": "accepted", "message": "Verified event recorded for reconciliation."}

