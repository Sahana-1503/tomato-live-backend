from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models import Order, Rider

from app.schemas.tracking import (
    OrderTrackingResponse,
    RiderTrackingResponse
)


def get_order_tracking(
    db: Session,
    order_id: int,
    customer_id: int
) -> OrderTrackingResponse | None:

    statement = (

        select(Order, Rider)

        .outerjoin(

            Rider,

            Order.rider_id == Rider.id
        )

        .where(

            Order.id == order_id,

            Order.customer_id == customer_id
        )
    )

    result = db.execute(
        statement
    ).first()

    if result is None:

        return None

    order, rider = result

    rider_tracking = None

    if rider is not None:

        rider_tracking = RiderTrackingResponse(

            rider_id=rider.id,

            latitude=rider.latitude,

            longitude=rider.longitude,

            location_updated_at=(
                rider.location_updated_at
            )
        )

    return OrderTrackingResponse(

        order_id=order.id,

        status=order.status,

        rider=rider_tracking
    )