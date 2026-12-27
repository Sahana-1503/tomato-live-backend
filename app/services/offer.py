from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.services.payment import require_successful_payment
from app.models import Order, OrderOffer, Rider
from app.services.order_state import (
    READY,
    ACCEPTED,
    validate_transition
)


OFFER_DURATION_SECONDS = 30


ACTIVE_ORDER_STATUSES = (
    "ACCEPTED",
    "PICKED_UP",
)


def utc_now():

    return datetime.now(timezone.utc)


def get_locked_order(
    db: Session,
    order_id: int
) -> Order:

    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    if not order:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    return order


def get_locked_rider(
    db: Session,
    rider_id: int
) -> Rider:

    rider = db.scalar(
        select(Rider)
        .where(Rider.id == rider_id)
        .with_for_update()
    )

    if not rider:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider not found"
        )

    return rider


def get_active_order_count(
    db: Session,
    rider_id: int
) -> int:

    count = db.scalar(
        select(func.count(Order.id))
        .where(
            Order.rider_id == rider_id,
            Order.status.in_(
                ACTIVE_ORDER_STATUSES
            )
        )
    )

    return count or 0


def expire_pending_offers(
    db: Session,
    order_id: int
) -> None:

    now = utc_now()

    offers = db.scalars(
        select(OrderOffer)
        .where(
            OrderOffer.order_id == order_id,
            OrderOffer.status == "PENDING",
            OrderOffer.expires_at <= now
        )
        .with_for_update()
    ).all()

    for offer in offers:

        offer.status = "EXPIRED"
        offer.responded_at = now

    db.flush()


def create_offer(
    db: Session,
    order_id: int,
    rider_id: int,
    distance_km: float
) -> OrderOffer:

    order = get_locked_order(
        db,
        order_id
    )
    require_successful_payment(
    db,
    order.id
    )

    expire_pending_offers(
        db,
        order.id
    )

    if (
        order.status != READY
        or order.rider_id is not None
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is not READY for dispatch"
        )

    existing_pending = db.scalar(
        select(OrderOffer)
        .where(
            OrderOffer.order_id == order.id,
            OrderOffer.status == "PENDING"
        )
    )

    if existing_pending:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order already has a pending offer"
        )

    previous_offer = db.scalar(
        select(OrderOffer)
        .where(
            OrderOffer.order_id == order.id,
            OrderOffer.rider_id == rider_id
        )
    )

    if previous_offer:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This rider was already offered the order"
        )

    rider = get_locked_rider(
        db,
        rider_id
    )

    if not rider.is_available:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rider is offline"
        )

    active_count = get_active_order_count(
        db,
        rider.id
    )

    if active_count >= rider.capacity:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rider has reached maximum capacity"
        )

    now = utc_now()

    offer = OrderOffer(
        order_id=order.id,
        rider_id=rider.id,
        status="PENDING",
        distance_km=distance_km,
        created_at=now,
        expires_at=now + timedelta(
            seconds=OFFER_DURATION_SECONDS
        )
    )

    db.add(offer)

    try:

        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Offer conflicts with an existing offer"
        )

    db.refresh(offer)

    return offer


def get_pending_offers(
    db: Session,
    rider_id: int
) -> list[OrderOffer]:

    return db.scalars(
        select(OrderOffer)
        .where(
            OrderOffer.rider_id == rider_id,
            OrderOffer.status == "PENDING",
            OrderOffer.expires_at > utc_now()
        )
        .order_by(
            OrderOffer.created_at.asc()
        )
    ).all()


def get_locked_offer_for_rider(
    db: Session,
    offer_id: int,
    rider_id: int
) -> tuple[Order, OrderOffer]:

    order_id = db.scalar(
        select(OrderOffer.order_id)
        .where(
            OrderOffer.id == offer_id,
            OrderOffer.rider_id == rider_id
        )
    )

    if order_id is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )

    # Lock in a consistent order:
    # Order -> Offer -> Rider

    order = get_locked_order(
        db,
        order_id
    )

    offer = db.scalar(
        select(OrderOffer)
        .where(
            OrderOffer.id == offer_id,
            OrderOffer.rider_id == rider_id
        )
        .with_for_update()
    )

    if not offer:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )

    return order, offer


def validate_pending_offer(
    db: Session,
    offer: OrderOffer
) -> None:

    if offer.status != "PENDING":

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Offer is already {offer.status}"
        )

    now = utc_now()

    if offer.expires_at <= now:

        offer.status = "EXPIRED"
        offer.responded_at = now

        # Save expiry before returning an error.
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Offer has expired"
        )


def accept_offer(
    db: Session,
    offer_id: int,
    rider_id: int
) -> OrderOffer:

    order, offer = get_locked_offer_for_rider(
        db,
        offer_id,
        rider_id
    )
    require_successful_payment(
    db,
    order.id
    )

    validate_pending_offer(
        db,
        offer
    )

    if (
        order.status != READY
        or order.rider_id is not None
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has already been assigned or changed"
        )

    rider = get_locked_rider(
        db,
        rider_id
    )

    if not rider.is_available:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rider is offline"
        )

    active_count = get_active_order_count(
        db,
        rider.id
    )

    if active_count >= rider.capacity:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rider has reached maximum capacity"
        )

    # Recheck expiry after waiting for the rider lock.

    validate_pending_offer(
        db,
        offer
    )

    validate_transition(
        order.status,
        ACCEPTED
    )

    now = utc_now()

    order.rider_id = rider.id
    order.status = ACCEPTED

    offer.status = "ACCEPTED"
    offer.responded_at = now

    # Commit order assignment and offer acceptance together.

    db.commit()

    db.refresh(offer)

    return offer


def reject_offer(
    db: Session,
    offer_id: int,
    rider_id: int
) -> OrderOffer:

    order, offer = get_locked_offer_for_rider(
        db,
        offer_id,
        rider_id
    )

    validate_pending_offer(
        db,
        offer
    )

    offer.status = "REJECTED"
    offer.responded_at = utc_now()

    db.commit()

    db.refresh(offer)

    return offer