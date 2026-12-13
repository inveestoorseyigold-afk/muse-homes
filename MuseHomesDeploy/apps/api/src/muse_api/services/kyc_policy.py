"""KYC input, attempt, and bank-name policy. Pure functions keep guards testable."""
from __future__ import annotations

import re
import unicodedata

MAX_AUTOMATED_ATTEMPTS = 2
# Paystack NG bank identifiers. Keep this allow-list explicit so malformed or
# non-Nigerian codes are rejected before the account number reaches a provider.
NIGERIAN_BANK_CODES = frozenset({
    "011", "014", "023", "030", "032", "033", "035", "039", "044", "050",
    "057", "058", "060", "063", "068", "070", "076", "082", "084", "085",
    "090", "100", "101", "102", "103", "104", "105", "107", "110", "111",
    "112", "214", "215", "221", "232", "301", "302", "999991", "999992",
})


def valid_nigerian_id(value: str) -> bool:
    return bool(re.fullmatch(r"\d{11}", value or ""))


def valid_nuban(account_number: str, bank_code: str) -> bool:
    return bool(re.fullmatch(r"\d{10}", account_number or "")) and bank_code in NIGERIAN_BANK_CODES


def normalize_person_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).casefold().split())


def bank_name_matches(bank_name: str, legal_name: str) -> bool:
    return bool(normalize_person_name(bank_name)) and normalize_person_name(bank_name) == normalize_person_name(legal_name)


def next_attempt(attempts: int) -> int:
    if attempts >= MAX_AUTOMATED_ATTEMPTS:
        raise ValueError("Automated attempts exhausted; manual review is required.")
    return attempts + 1

