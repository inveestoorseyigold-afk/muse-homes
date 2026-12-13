from __future__ import annotations

import logging

from muse_api.config import get_settings
from muse_api.database import SessionLocal
from muse_api.models import PropertyMedia
from muse_api.models import AuthChallenge
from muse_api.services.ai_jobs import analyze_property_media
from muse_api.services.otp_delivery import OtpDeliveryError, send_otp, otp_delivery_configured
from muse_api.services.vision_provider import RekognitionProvider
from muse_api.worker import celery_app
from muse_api.security import challenge_is_usable, generate_one_time_code, hash_one_time_code, utc_now
from sqlalchemy import select

logger = logging.getLogger(__name__)


@celery_app.task(name="muse_api.deliver_email_otp", acks_late=True, max_retries=0)
def deliver_email_otp_task(challenge_id: str) -> dict[str, str]:
    """Generate/send email OTP in the worker; broker payload contains only the challenge ID."""
    settings = get_settings()
    db = SessionLocal()
    try:
        challenge = db.scalar(select(AuthChallenge).where(AuthChallenge.id == challenge_id).with_for_update())
        now = utc_now()
        if (
            challenge is None
            or challenge.purpose != "EMAIL_VERIFY"
            or challenge.delivery_status != "PENDING"
            or not challenge_is_usable(
                expires_at=challenge.expires_at,
                attempts=challenge.attempts,
                consumed_at=challenge.consumed_at,
                now=now,
            )
        ):
            return {"status": "ignored"}
        if not otp_delivery_configured("email"):
            challenge.delivery_status = "FAILED"
            challenge.delivery_error_code = "PROVIDER_NOT_CONFIGURED"
            db.commit()
            return {"status": "failed"}

        code = generate_one_time_code()
        challenge.code_hash = hash_one_time_code(code, settings.otp_pepper, str(challenge.id))
        db.commit()
        for attempt in range(3):
            try:
                reference = send_otp(
                    challenge.contact_normalized,
                    "email",
                    code,
                    "EMAIL_VERIFY",
                    delivery_route="email",
                    idempotency_key=f"muse-email-otp-{challenge.id}-{challenge.code_hash[:12]}",
                )
                challenge.delivery_reference = reference[:160]
                challenge.delivery_channel = "mock" if reference.startswith("dev-mock:") else "email"
                challenge.delivery_status = "SENT"
                challenge.delivery_error_code = None
                db.commit()
                return {"status": "sent"}
            except OtpDeliveryError:
                logger.info("Email OTP delivery attempt failed", extra={"challenge_id": str(challenge.id), "attempt": attempt + 1})
                if attempt < 2:
                    import time

                    time.sleep(2 ** attempt)
        challenge.delivery_status = "FAILED"
        challenge.delivery_error_code = "DELIVERY_FAILED"
        db.commit()
        logger.warning("Email OTP delivery failed", extra={"challenge_id": str(challenge.id), "attempts": 3})
        return {"status": "failed"}
    except Exception:
        db.rollback()
        logger.exception("Email OTP task failed")
        raise
    finally:
        db.close()


@celery_app.task(name="muse_api.analyze_property_media", acks_late=True)
def analyze_property_media_task(property_id: str, media_id: str) -> dict[str, str]:
    import boto3

    settings = get_settings()
    if not settings.object_storage_access_key or not settings.object_storage_secret_key:
        raise RuntimeError("Private object storage credentials are not configured.")
    if not settings.rekognition_project_version_arn:
        raise RuntimeError("The property vision model is not configured.")

    s3 = boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint or None,
        aws_access_key_id=settings.object_storage_access_key,
        aws_secret_access_key=settings.object_storage_secret_key,
        region_name=settings.aws_region,
    )
    db = SessionLocal()
    try:
        media = db.get(PropertyMedia, media_id)
        if media is None or not media.object_key:
            raise ValueError("Stored media record is missing.")
        response = s3.get_object(Bucket=settings.object_storage_bucket, Key=media.object_key)
        contents = response["Body"].read(15 * 1024 * 1024 + 1)
        if len(contents) > 15 * 1024 * 1024:
            raise ValueError("Stored image exceeds the analysis size limit.")
        mime_type = response.get("ContentType", "")
        provider = RekognitionProvider(
            project_version_arn=settings.rekognition_project_version_arn,
            region_name=settings.aws_region,
        )
        job = analyze_property_media(
            db,
            property_id=media.property_id,
            media_id=media.id,
            contents=contents,
            claimed_mime_type=mime_type,
            provider=provider,
            model_version=settings.rekognition_project_version_arn.rsplit("/", 1)[-1],
        )
        return {"job_id": str(job.id), "status": job.status}
    except Exception:
        db.rollback()
        logger.exception("Property media analysis failed")
        raise
    finally:
        db.close()

