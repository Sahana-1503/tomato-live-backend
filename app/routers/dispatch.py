from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import require_role

from app.models import User

from app.schemas.dispatch import (
    NearestRiderRequest,
    NearestRiderResponse
)

from app.services.dispatch import (
    find_nearest_rider
)


router = APIRouter(
    prefix="/dispatch",
    tags=["Dispatch"]
)


@router.post(
    "/nearest-rider",
    response_model=NearestRiderResponse
)
def get_nearest_rider(

    data: NearestRiderRequest,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("admin")
    )
):

    result = find_nearest_rider(
        db,
        data.pickup_latitude,
        data.pickup_longitude
    )

    if result is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No eligible riders found"
        )


    rider, distance = result


    return NearestRiderResponse(
        rider_id=rider.id,
        distance_km=round(distance, 3)
    )