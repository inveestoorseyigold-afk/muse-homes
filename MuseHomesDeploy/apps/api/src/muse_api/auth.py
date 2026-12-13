from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.database import get_db
from muse_api.config import get_settings
from muse_api.models import Account, UserSession
from muse_api.security import hash_session_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_account(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Account:
    token = credentials.credentials if credentials and credentials.scheme.lower() == "bearer" else None
    cookie_auth = False
    if token is None:
        token = request.cookies.get("muse_session")
        cookie_auth = token is not None
        if cookie_auth and request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin not in get_settings().cors_origins:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This request could not be verified.")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to continue.")
    token_hash = hash_session_token(token)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has expired. Sign in again.")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has expired. Sign in again.")
    account = db.get(Account, session.account_id)
    if account is None or account.status not in {"ACTIVE", "PENDING_VERIFICATION"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account cannot access the service.")
    session.last_seen_at = now
    return account


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(account: Account = Depends(get_current_account)) -> Account:
        current_roles = {role.role for role in account.roles}
        if current_roles.isdisjoint(allowed_roles):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this action.")
        if account.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finish identity verification to use this feature.")
        if current_roles.intersection({"TENANT", "LANDLORD"}) and account.kyc_status != "VERIFIED":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finish identity verification to use this feature.")
        return account

    return dependency

