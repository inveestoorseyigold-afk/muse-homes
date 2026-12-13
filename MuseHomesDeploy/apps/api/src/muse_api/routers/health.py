import socket

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session
from redis import Redis

from muse_api.config import get_settings
from muse_api.database import get_db
from muse_api.services.otp_delivery import local_dev_inbox_enabled, otp_delivery_configured

router = APIRouter(tags=["health"])


@router.get("/health/live", include_in_schema=False)
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready", include_in_schema=False)
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable") from exc
    settings = get_settings()
    if not (settings.app_env == "development" and settings.dev_otp_memory_rate_limit_enabled):
        redis = Redis.from_url(settings.celery_broker_url, socket_connect_timeout=1, socket_timeout=1)
        try:
            redis.ping()
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="OTP rate-limit service unavailable") from exc
        finally:
            redis.close()
    if not settings.otp_pepper:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OTP security key unavailable",
        )
    if not (otp_delivery_configured("email") or otp_delivery_configured("phone")):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No OTP delivery channel is configured",
        )
    if local_dev_inbox_enabled() and settings.dev_otp_email_transport == "mailpit":
        try:
            with socket.create_connection(
                (settings.dev_otp_email_host, settings.dev_otp_email_port), timeout=1
            ):
                pass
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Local email inbox unavailable",
            ) from exc
    return {"status": "ready"}

