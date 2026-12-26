from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import require_role

from app.models import Rider, User

from app.schemas.rider import (
    RiderLocationUpdate,
    RiderAvailabilityUpdate,
    RiderResponse
)


router = APIRouter(
    prefix="/riders",
    tags=["Riders"]
)


def get_current_rider(
    db: Session,
    user_id: int
) -> Rider:

    statement = select(Rider).where(
        Rider.user_id == user_id
    )

    rider = db.scalar(statement)

    if rider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider profile not found"
        )

    return rider


@router.get(
    "/me",
    response_model=RiderResponse
)
def get_my_rider_profile(

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user.id
    )

    return rider


@router.patch(
    "/me/location",
    response_model=RiderResponse
)
def update_my_location(

    data: RiderLocationUpdate,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user.id
    )

    rider.latitude = data.latitude

    rider.longitude = data.longitude

    rider.location_updated_at = datetime.now(
        timezone.utc
    )

    db.commit()

    db.refresh(rider)

    return rider


@router.patch(
    "/me/availability",
    response_model=RiderResponse
)
def update_my_availability(

    data: RiderAvailabilityUpdate,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_current_rider(
        db,
        current_user.id
    )

    rider.is_available = data.is_available

    db.commit()

    db.refresh(rider)

    return rider