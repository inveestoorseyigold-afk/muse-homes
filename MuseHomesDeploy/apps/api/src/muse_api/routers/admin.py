from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.auth import require_roles
from muse_api.database import get_db
from muse_api.models import (
    AIAnalysisJob,
    Account,
    AuditEvent,
    ListingReview,
    Property,
    PropertyMedia,
)
from muse_api.schemas import ListingReviewDecision, PropertyCard

router = APIRouter(prefix="/admin", tags=["moderation"])


@router.get("/properties/review-queue", response_model=list[PropertyCard])
def get_review_queue(
    _admin: Account = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[Property]:
    return list(
        db.scalars(
            select(Property)
            .where(Property.review_status.in_(["SUBMITTED", "IN_REVIEW"]))
            .order_by(Property.created_at)
            .limit(100)
        ).all()
    )


@router.patch("/properties/{property_id}/review", response_model=PropertyCard)
def review_property(
    property_id: UUID,
    decision: ListingReviewDecision,
    admin: Account = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Property:
    listing = db.scalar(select(Property).where(Property.id == property_id).with_for_update())
    if listing is None:
        raise HTTPException(status_code=404, detail="Property not found.")
    if decision.status == "IN_REVIEW" and listing.review_status != "SUBMITTED":
        raise HTTPException(status_code=409, detail="Only a submitted property can enter review.")
    if decision.status in {"APPROVED", "REJECTED", "CHANGES_REQUESTED"} and listing.review_status != "IN_REVIEW":
        raise HTTPException(status_code=409, detail="Move this submission into review before recording a decision.")

    if decision.status == "APPROVED":
        owner = db.get(Account, listing.owner_id)
        media = db.scalars(select(PropertyMedia).where(PropertyMedia.property_id == listing.id)).all()
        if owner is None or owner.kyc_status != "VERIFIED" or not listing.ownership_verified or not media:
            raise HTTPException(status_code=422, detail="Owner, authority and property evidence checks must be complete before approval.")
        jobs = db.scalars(
            select(AIAnalysisJob).where(
                AIAnalysisJob.property_id == listing.id,
                AIAnalysisJob.media_id.in_([item.id for item in media]),
            )
        ).all()
        completed_media_ids = {job.media_id for job in jobs if job.status in {"SUCCEEDED", "REVIEW_REQUIRED"}}
        if any(item.id not in completed_media_ids for item in media):
            raise HTTPException(status_code=422, detail="Complete the media review for every photo before approval.")

    previous = listing.review_status
    listing.review_status = decision.status
    db.add(
        ListingReview(
            property_id=listing.id,
            reviewer_id=admin.id,
            from_status=previous,
            to_status=decision.status,
            note=decision.note,
        )
    )
    db.add(
        AuditEvent(
            actor_id=admin.id,
            action=f"PROPERTY_REVIEW_{decision.status}",
            resource_type="property",
            resource_id=str(listing.id),
            detail_json={"from_status": previous, "to_status": decision.status, "note": decision.note},
        )
    )
    db.commit()
    db.refresh(listing)
    return listing

