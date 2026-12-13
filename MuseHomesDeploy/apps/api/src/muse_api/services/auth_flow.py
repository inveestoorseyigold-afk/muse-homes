"""Small account-flow rules kept independent of the web framework."""


def account_flow_error(flow: str, account_status: str | None) -> tuple[int, str] | None:
    """Return an HTTP status/message when signup or sign-in is not allowed."""
    if flow == "SIGN_UP" and account_status is not None:
        return 409, "An account already uses this email or phone. Sign in to continue."
    if flow == "SIGN_IN" and account_status is None:
        return 404, "No account is registered with this email or phone. Create an account first."
    if flow == "SIGN_IN" and account_status in {"SUSPENDED", "CLOSED"}:
        return 403, "This account cannot sign in. Contact support for help."
    return None
