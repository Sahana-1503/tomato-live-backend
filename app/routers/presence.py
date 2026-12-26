from fastapi import APIRouter, Depends, HTTPException, status

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_role
from app.models import Rider, User

from app.schemas.rider import RiderLocationUpdate
from app.services.rider_presence import utc_now


router = APIRouter(
    prefix="/riders",
    tags=["Rider Presence"]
)


@router.post("/heartbeat")
def rider_heartbeat(
    data: RiderLocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = db.scalar(
        select(Rider)
        .where(Rider.user_id == current_user.id)
        .with_for_update()
    )

    if not rider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider profile not found"
        )

    now = utc_now()

    rider.latitude = data.latitude
    rider.longitude = data.longitude
    rider.location_updated_at = now

    db.commit()

    return {
        "message": "Heartbeat received",
        "rider_id": rider.id,
        "latitude": rider.latitude,
        "longitude": rider.longitude,
        "last_seen": now,
        "heartbeat_interval_seconds": 5,
        "offline_after_seconds": 60
    }