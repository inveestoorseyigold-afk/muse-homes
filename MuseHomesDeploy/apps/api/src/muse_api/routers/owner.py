from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from muse_api.auth import require_roles
from muse_api.database import get_db
from muse_api.models import Account, Property
from muse_api.schemas import OwnerPropertyCreate, PropertyCard

router = APIRouter(prefix="/owner", tags=["owner listings"])


@router.post("/properties", response_model=PropertyCard, status_code=status.HTTP_201_CREATED)
def create_property_draft(
    payload: OwnerPropertyCreate,
    account: Account = Depends(require_roles("LANDLORD", "ADMIN")),
    db: Session = Depends(get_db),
) -> Property:
    """Create a private draft; it cannot appear in renter search until reviewed."""
    listing = Property(
        owner_id=account.id,
        title=payload.title,
        description=payload.description,
        property_type=payload.property_type,
        state=payload.state,
        city=payload.city,
        neighbourhood=payload.neighbourhood,
        street_address_private=payload.street_address_private,
        bedrooms=payload.bedrooms,
        bathrooms=payload.bathrooms,
        rent_amount_ngn=payload.rent_amount_ngn,
        rent_period=payload.rent_period,
        deposit_ngn=payload.deposit_ngn,
        service_charge_ngn=payload.service_charge_ngn,
        agreement_fee_ngn=payload.agreement_fee_ngn,
        other_charges_text=payload.other_charges_text,
        review_status="DRAFT",
    )
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


@router.get("/properties", response_model=list[PropertyCard])
def list_my_properties(
    account: Account = Depends(require_roles("LANDLORD", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[Property]:
    return list(
        db.scalars(
            select(Property).where(Property.owner_id == account.id).order_by(Property.created_at.desc())
        ).all()
    )


@router.post("/properties/{property_id}/submit-review", response_model=PropertyCard)
def submit_property_for_review(
    property_id: UUID,
    account: Account = Depends(require_roles("LANDLORD", "ADMIN")),
    db: Session = Depends(get_db),
) -> Property:
    listing = db.scalar(select(Property).where(Property.id == property_id, Property.owner_id == account.id))
    if listing is None:
        raise HTTPException(status_code=404, detail="Property not found.")
    if listing.review_status not in {"DRAFT", "CHANGES_REQUESTED"}:
        raise HTTPException(status_code=409, detail="This property cannot be submitted from its current review state.")
    if not listing.street_address_private:
        raise HTTPException(status_code=422, detail="Add the exact property address before requesting review.")
    if not listing.ownership_document_object_key:
        raise HTTPException(status_code=422, detail="Add ownership or authority evidence before requesting review.")
    if not listing.media:
        raise HTTPException(status_code=422, detail="Add recent photos of the actual property before requesting review.")
    listing.review_status = "SUBMITTED"
    db.commit()
    db.refresh(listing)
    return listing

