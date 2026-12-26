from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_role
from app.models import Rider, User

from app.schemas.offer import (
    OfferCreate,
    OfferResponse
)

from app.services.offer import (
    create_offer,
    get_pending_offers,
    accept_offer,
    reject_offer
)


router = APIRouter(
    prefix="/offers",
    tags=["Offers"]
)


def get_current_rider(
    db: Session,
    user: User
) -> Rider:

    rider = db.scalar(
        select(Rider)
        .where(Rider.user_id == user.id)
    )

    if not rider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider profile not found"
        )

    return rider


@router.post(
    "",
    response_model=OfferResponse,
    status_code=status.HTTP_201_CREATED
)
def create_order_offer(
    data: OfferCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("admin")
    )
):

    return create_offer(
        db=db,
        order_id=data.order_id,
        rider_id=data.rider_id,
        distance_km=data.distance_km
    )


@router.get(
    "/pending",
    response_model=list[OfferResponse]
)
def list_pending_offers(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user
    )

    return get_pending_offers(
        db,
        rider.id
    )


@router.post(
    "/{offer_id}/accept",
    response_model=OfferResponse
)
def accept_order_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user
    )

    return accept_offer(
        db,
        offer_id,
        rider.id
    )


@router.post(
    "/{offer_id}/reject",
    response_model=OfferResponse
)
def reject_order_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user
    )

    return reject_offer(
        db,
        offer_id,
        rider.id
    )