"""Orchestration functions used by an async worker when queue infrastructure is chosen."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.models import AIAnalysisJob, PropertyMedia
from muse_api.services.media_analysis import assess_property_photo
from muse_api.services.provider_ports import PropertyVisionProvider


def analyze_property_media(
    db: Session,
    *,
    property_id: UUID,
    media_id: UUID,
    contents: bytes,
    claimed_mime_type: str,
    provider: PropertyVisionProvider,
    model_version: str,
) -> AIAnalysisJob:
    media = db.get(PropertyMedia, media_id)
    if media is None or media.property_id != property_id:
        raise ValueError("Media record does not belong to this property.")
    prior_hashes = db.scalars(
        select(PropertyMedia.perceptual_hash).where(
            PropertyMedia.property_id != property_id,
            PropertyMedia.perceptual_hash.is_not(None),
        )
    ).all()
    preflight = assess_property_photo(contents, claimed_mime_type, list(prior_hashes))

    # Use a configured custom model. If unavailable/failing, persist an inconclusive
    # job result; never substitute the old brightness heuristics as a model prediction.
    try:
        labels = provider.classify_property_image(contents)
    except Exception as exc:
        job = AIAnalysisJob(
            property_id=property_id,
            media_id=media_id,
            job_type="FEATURE_TAGGING",
            status="REVIEW_REQUIRED",
            provider=type(provider).__name__,
            model_version=model_version,
            safe_failure_code=type(exc).__name__[:64],
            result_json={
                "perceptual_hash": preflight.perceptual_hash,
                "sha256": preflight.sha256,
                "duplicate_match": preflight.duplicate_match is not None,
                "watermark_candidate": preflight.watermark_candidate,
                "watermark_evidence": list(preflight.watermark_evidence),
                "extracted_features": {},
                "decision": "HUMAN_REVIEW_REQUIRED",
            },
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    result = assess_property_photo(
        contents,
        claimed_mime_type,
        list(prior_hashes),
        custom_model_labels=labels,
    )
    media.perceptual_hash = result.perceptual_hash
    media.watermark_detected = result.watermark_candidate
    media.ai_extracted_tags = result.extracted_features
    job = AIAnalysisJob(
        property_id=property_id,
        media_id=media_id,
        job_type="FEATURE_TAGGING",
        status="REVIEW_REQUIRED" if result.review_required else "SUCCEEDED",
        provider=type(provider).__name__,
        model_version=model_version,
        result_json={
            "perceptual_hash": result.perceptual_hash,
            "sha256": result.sha256,
            "duplicate_match": result.duplicate_match is not None,
            "watermark_candidate": result.watermark_candidate,
            "watermark_evidence": list(result.watermark_evidence),
            "extracted_features": result.extracted_features,
            "decision": "HUMAN_REVIEW_REQUIRED" if result.review_required else "AI_CHECKS_COMPLETE_REVIEW_STILL_REQUIRED",
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job

