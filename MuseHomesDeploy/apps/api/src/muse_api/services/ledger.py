"""Balanced, idempotent kobo ledger posting for future verified payment handlers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.models import FinancialLedgerEntry, LedgerBatch


class UnbalancedLedgerPosting(ValueError):
    pass


@dataclass(frozen=True)
class LedgerPostingLine:
    account_code: str
    direction: str
    amount_kobo: int
    entry_type: str


def validate_posting(lines: list[LedgerPostingLine]) -> None:
    if len(lines) < 2:
        raise UnbalancedLedgerPosting("A ledger posting requires at least two lines.")
    if any(line.direction not in {"DEBIT", "CREDIT"} for line in lines):
        raise UnbalancedLedgerPosting("Each line must be a debit or credit.")
    if any(line.amount_kobo <= 0 or not line.account_code for line in lines):
        raise UnbalancedLedgerPosting("Each line requires an account code and a positive kobo amount.")
    debits = sum(line.amount_kobo for line in lines if line.direction == "DEBIT")
    credits = sum(line.amount_kobo for line in lines if line.direction == "CREDIT")
    if debits != credits:
        raise UnbalancedLedgerPosting("Total debits and credits must match exactly.")


def post_ledger_batch(
    db: Session,
    *,
    escrow_case_id: UUID,
    event_type: str,
    idempotency_key: str,
    lines: list[LedgerPostingLine],
    provider_reference: str | None = None,
    provider_event_id: str | None = None,
) -> LedgerBatch:
    """Persist a balanced immutable journal in one database transaction.

    Call only after a payment provider event and transaction details are verified.
    This helper does not contact any provider or transfer money.
    """
    validate_posting(lines)
    existing = db.scalar(select(LedgerBatch).where(LedgerBatch.idempotency_key == idempotency_key))
    if existing is not None:
        return existing

    batch = LedgerBatch(
        escrow_case_id=escrow_case_id,
        event_type=event_type,
        idempotency_key=idempotency_key,
        status="DRAFT",
    )
    db.add(batch)
    db.flush()
    for index, line in enumerate(lines):
        db.add(
            FinancialLedgerEntry(
                batch_id=batch.id,
                escrow_case_id=escrow_case_id,
                entry_type=line.entry_type,
                account_code=line.account_code,
                direction=line.direction,
                amount_kobo=line.amount_kobo,
                currency="NGN",
                idempotency_key=f"{idempotency_key}:{index}",
                provider_reference=provider_reference if index == 0 else None,
                provider_event_id=provider_event_id if index == 0 else None,
            )
        )
    batch.status = "POSTED"
    batch.posted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(batch)
    return batch

