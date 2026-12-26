from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_role
from app.models import Order, Rider, User
from app.schemas.order import (
    OrderResponse,
    RiderOrderStatusUpdate
)
from app.services.order_state import (
    PLACED,
    ACCEPTED,
    PICKED_UP,
    DELIVERED,
    validate_transition
)


router = APIRouter(
    prefix="/rider/orders",
    tags=["Rider Orders"]
)


ACTIVE_STATUSES = {
    ACCEPTED,
    PICKED_UP
}


def get_rider(
    db: Session,
    user_id: int,
    lock: bool = False
) -> Rider:

    statement = select(Rider).where(
        Rider.user_id == user_id
    )

    if lock:
        statement = statement.with_for_update()

    rider = db.scalar(statement)

    if rider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider profile not found"
        )

    return rider


def get_active_order_count(
    db: Session,
    rider_id: int
) -> int:

    statement = (
        select(func.count(Order.id))
        .where(
            Order.rider_id == rider_id,
            Order.status.in_(ACTIVE_STATUSES)
        )
    )

    return db.scalar(statement) or 0


@router.get(
    "/available",
    response_model=list[OrderResponse]
)
def get_available_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_rider(
        db,
        current_user.id
    )

    if not rider.is_available:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Rider is currently unavailable"
        )

    statement = (
        select(Order)
        .where(
            Order.status == PLACED,
            Order.rider_id.is_(None)
        )
        .order_by(Order.created_at.asc())
    )

    return db.scalars(statement).all()


@router.get(
    "/active",
    response_model=list[OrderResponse]
)
def get_active_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    rider = get_rider(
        db,
        current_user.id
    )

    statement = (
        select(Order)
        .where(
            Order.rider_id == rider.id,
            Order.status.in_(ACTIVE_STATUSES)
        )
        .order_by(Order.id.asc())
    )

    return db.scalars(statement).all()


@router.post(
    "/{order_id}/accept",
    response_model=OrderResponse
)
def accept_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    # Lock the rider row first.
    rider = get_rider(
        db,
        current_user.id,
        lock=True
    )

    if not rider.is_available:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Rider is currently unavailable"
        )

    # Lock the requested order.
    statement = (
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    order = db.scalar(statement)

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    # Reject orders already assigned to any rider.
    if order.rider_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has already been assigned"
        )

    validate_transition(
        order.status,
        ACCEPTED
    )

    # Count active orders while holding the rider lock.
    active_count = get_active_order_count(
        db,
        rider.id
    )

    if active_count >= rider.capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rider capacity reached"
        )

    # Assign rider and change status atomically.
    order.rider_id = rider.id
    order.status = ACCEPTED

    db.commit()
    db.refresh(order)

    return order


@router.patch(
    "/{order_id}/status",
    response_model=OrderResponse
)
def update_order_status(
    order_id: int,
    data: RiderOrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("rider")
    )
):

    # Use the same lock order as acceptance:
    # rider first, order second.
    rider = get_rider(
        db,
        current_user.id,
        lock=True
    )

    statement = (
        select(Order)
        .where(
            Order.id == order_id,
            Order.rider_id == rider.id
        )
        .with_for_update()
    )

    order = db.scalar(statement)

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned order not found"
        )

    validate_transition(
        order.status,
        data.status
    )

    order.status = data.status

    db.commit()
    db.refresh(order)

    return order