"""Manuscript-aligned rent-fee and handover state rules.

This module does not call a payment gateway or move funds. Provider events and
legal/operations decisions must be verified by their service layer before these
rules are used to persist a state change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

INVENTORY_LOCK = timedelta(hours=48)
HANDOVER_DISPUTE_WINDOW = timedelta(hours=48)
PLATFORM_FEE_RATE = Decimal("0.025")


class InvalidEscrowTransition(ValueError):
    pass


@dataclass(frozen=True)
class EscrowChange:
    state: str
    inventory_lock_expires_at: datetime | None = None
    funded_at: datetime | None = None
    handover_confirmed_at: datetime | None = None
    dispute_opened_at: datetime | None = None
    release_after: datetime | None = None
    released_at: datetime | None = None


def calculate_platform_fee(rent_amount_kobo: int, inspection_credit_kobo: int = 0) -> int:
    """Apply the manuscript's 2.5% fee, then credit eligible inspection passes."""
    if rent_amount_kobo <= 0 or inspection_credit_kobo < 0:
        raise ValueError("Rent must be positive and inspection credit cannot be negative.")
    gross_fee = int((Decimal(rent_amount_kobo) * PLATFORM_FEE_RATE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(0, gross_fee - min(gross_fee, inspection_credit_kobo))


def transition_escrow(
    current_state: str,
    action: str,
    *,
    now: datetime | None = None,
    provider_event_verified: bool = False,
    handover_otp_verified: bool = False,
    handover_evidence_recorded: bool = False,
    resolution_authorized: bool = False,
    inventory_lock_expires_at: datetime | None = None,
    release_after: datetime | None = None,
) -> EscrowChange:
    """Validate one legal flow transition and return only the state fields to persist."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Escrow timestamps must be timezone-aware.")

    if current_state == "CREATED" and action == "begin_payment":
        return EscrowChange("LOCKED_IN_ESCROW", inventory_lock_expires_at=now + INVENTORY_LOCK)
    if current_state == "LOCKED_IN_ESCROW" and action == "confirm_funding" and provider_event_verified:
        return EscrowChange("FUNDS_HELD_IN_ESCROW", funded_at=now)
    if current_state == "LOCKED_IN_ESCROW" and action == "expire_inventory_lock":
        if inventory_lock_expires_at is None or now < inventory_lock_expires_at:
            raise InvalidEscrowTransition("The 48-hour inventory lock has not expired.")
        if not provider_event_verified:
            raise InvalidEscrowTransition("Confirm the payment attempt is failed or cancelled before releasing the property lock.")
        return EscrowChange("CANCELLED")
    if current_state == "FUNDS_HELD_IN_ESCROW" and action == "begin_handover":
        return EscrowChange("HANDOVER_PENDING")
    if current_state == "HANDOVER_PENDING" and action == "confirm_handover" and handover_otp_verified and handover_evidence_recorded:
        return EscrowChange("RELEASE_PENDING", handover_confirmed_at=now, release_after=now + HANDOVER_DISPUTE_WINDOW)
    if current_state in {"HANDOVER_PENDING", "RELEASE_PENDING"} and action == "open_dispute":
        return EscrowChange("DISPUTED", dispute_opened_at=now)
    if current_state == "RELEASE_PENDING" and action == "release_after_window":
        if release_after is None or now < release_after:
            raise InvalidEscrowTransition("Release requires the configured dispute window to have elapsed.")
        return EscrowChange("RELEASED_TO_LANDLORD", released_at=now)
    if current_state == "DISPUTED" and action in {"resolve_to_landlord", "resolve_refund"}:
        if not resolution_authorized:
            raise InvalidEscrowTransition("A dispute resolution must be authorized and recorded.")
        if action == "resolve_to_landlord":
            return EscrowChange("RELEASED_TO_LANDLORD", released_at=now)
        return EscrowChange("REFUNDED")
    raise InvalidEscrowTransition(f"Action '{action}' is not allowed from state '{current_state}'.")

