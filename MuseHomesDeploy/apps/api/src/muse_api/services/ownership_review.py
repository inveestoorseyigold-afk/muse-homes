"""OCR cross-check helpers that return review evidence, never legal verification."""

from __future__ import annotations

import re
from difflib import SequenceMatcher


def normalize_match_text(value: str) -> str:
    value = value.casefold().replace("&", " and ")
    return " ".join(re.findall(r"[a-z0-9]+", value))


def compare_ocr_evidence(*, document_owner_text: str, verified_account_name: str, document_address_text: str, listing_address: str) -> dict[str, float | str]:
    """Compare extracted text with user/listing claims and route mismatches to people."""
    owner_score = SequenceMatcher(
        None, normalize_match_text(document_owner_text), normalize_match_text(verified_account_name)
    ).ratio()
    address_score = SequenceMatcher(
        None, normalize_match_text(document_address_text), normalize_match_text(listing_address)
    ).ratio()
    if min(owner_score, address_score) >= 0.82:
        recommendation = "HUMAN_REVIEW_MATCH_CANDIDATE"
    elif min(owner_score, address_score) >= 0.55:
        recommendation = "HUMAN_REVIEW_PARTIAL_MATCH"
    else:
        recommendation = "HUMAN_REVIEW_MISMATCH"
    return {
        "owner_text_similarity": round(owner_score, 3),
        "address_text_similarity": round(address_score, 3),
        "recommendation": recommendation,
    }

