"""Provider boundaries named in the manuscript; no fake success implementations."""

from __future__ import annotations

from typing import Any, Protocol


class OtpDeliveryProvider(Protocol):
    def send_code(self, destination: str, code: str, purpose: str) -> str:
        """Send a code using a configured SMS/email provider and return its reference."""


class IdentityVerificationProvider(Protocol):
    def start_verification(self, *, account_reference: str, verification_type: str) -> dict[str, Any]: ...

    def verify_callback(self, *, raw_body: bytes, headers: dict[str, str]) -> dict[str, Any]: ...


class PaymentProvider(Protocol):
    def verify_webhook(self, *, raw_body: bytes, signature: str | None) -> bool: ...

    def create_collection(self, *, amount_kobo: int, reference: str, callback_url: str) -> dict[str, Any]: ...

    def create_transfer(self, *, amount_kobo: int, recipient_code: str, reference: str) -> dict[str, Any]: ...


class ESignatureProvider(Protocol):
    def request_signature(self, *, document_reference: str, signers: list[dict[str, str]]) -> dict[str, Any]: ...

