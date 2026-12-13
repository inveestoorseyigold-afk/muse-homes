from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from muse_api.database import get_db
from muse_api.models import Property
from muse_api.schemas import PropertyCard, PropertySearchPage

router = APIRouter(prefix="/properties", tags=["properties"])


@router.get("", response_model=PropertySearchPage)
def search_properties(
    city: str | None = Query(default=None, max_length=80),
    neighbourhood: str | None = Query(default=None, max_length=100),
    property_type: str | None = Query(default=None, max_length=32),
    bedrooms_min: int | None = Query(default=None, ge=0, le=20),
    monthly_budget_max_ngn: int | None = Query(default=None, gt=0),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PropertySearchPage:
    """Search only approved, available homes; private address and owner contact stay hidden."""
    conditions = [Property.review_status == "APPROVED", Property.listing_status == "AVAILABLE"]
    if city:
        conditions.append(Property.city.ilike(f"%{city.strip()}%"))
    if neighbourhood:
        conditions.append(Property.neighbourhood.ilike(f"%{neighbourhood.strip()}%"))
    if property_type:
        conditions.append(Property.property_type == property_type.strip().upper())
    if bedrooms_min is not None:
        conditions.append(Property.bedrooms >= bedrooms_min)

    # Normalize the advertised rent to a monthly equivalent for a comparable budget filter.
    annualization_factor = case(
        (Property.rent_period == "YEARLY", 12),
        (Property.rent_period == "SIX_MONTHLY", 6),
        (Property.rent_period == "QUARTERLY", 3),
        else_=1,
    )
    if monthly_budget_max_ngn is not None:
        conditions.append(Property.rent_amount_ngn <= monthly_budget_max_ngn * annualization_factor)

    total = db.scalar(select(func.count()).select_from(Property).where(*conditions)) or 0
    properties = db.scalars(
        select(Property)
        .where(*conditions)
        .order_by(Property.created_at.desc(), Property.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return PropertySearchPage(
        items=[PropertyCard.model_validate(item) for item in properties],
        total=total,
        limit=limit,
        offset=offset,
    )

