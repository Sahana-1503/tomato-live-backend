from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal

from app.models import Order, OrderOffer, Payment

from app.services.dispatch import find_nearest_rider

from app.services.offer import create_offer

from app.services.rider_presence import utc_now

from app.services.order_state import READY


def expire_pending_offers(
    db: Session,
    order_id: int
) -> int:

    statement = (
        select(OrderOffer)
        .where(
            OrderOffer.order_id == order_id,

            OrderOffer.status == "PENDING",

            OrderOffer.expires_at <= utc_now()
        )
        .with_for_update()
    )

    expired_offers = db.scalars(
        statement
    ).all()

    for offer in expired_offers:

        offer.status = "EXPIRED"

        offer.responded_at = utc_now()

    db.flush()

    return len(expired_offers)


def dispatch_order(
    db: Session,
    order_id: int
) -> None:

    order = db.scalar(

        select(Order)

        .where(Order.id == order_id)

        .with_for_update()
    )

    if order is None:

        db.rollback()

        return

    if (
        order.status != READY
        or order.rider_id is not None
    ):

        db.rollback()

        return

    if (
        order.pickup_latitude is None
        or order.pickup_longitude is None
    ):

        db.rollback()

        return

    expired_count = expire_pending_offers(
        db,
        order.id
    )

    pending_offer = db.scalar(

        select(OrderOffer).where(

            OrderOffer.order_id == order.id,

            OrderOffer.status == "PENDING"
        )
    )

    if pending_offer is not None:

        db.commit()

        return

    result = find_nearest_rider(

        db,

        order.pickup_latitude,

        order.pickup_longitude,

        order_id=order.id
    )

    if result is None:

        db.commit()

        if expired_count > 0:

            print(
                f"Order {order.id}: "
                "No new eligible rider"
            )

        return

    rider, distance_km = result

    create_offer(

        db=db,

        order_id=order.id,

        rider_id=rider.id,

        distance_km=distance_km
    )

    db.commit()

    print(

        f"Order {order.id}: "

        f"Offer sent to rider {rider.id}, "

        f"distance={distance_km:.2f} km"
    )


def run_dispatch_cycle() -> None:

    with SessionLocal() as db:

        order_ids = db.scalars(
    select(Order.id)
    .where(
        Order.status == READY,
        Order.rider_id.is_(None),
        Order.id.in_(
            select(Payment.order_id)
            .where(Payment.status == "SUCCESS")
        )
    )
    .order_by(Order.created_at)
    .limit(100)
).all()
        db.rollback()

        for order_id in order_ids:

            try:

                dispatch_order(
                    db,
                    order_id
                )

            except Exception as exc:

                db.rollback()

                print(

                    f"Dispatch failed "

                    f"for order {order_id}: "

                    f"{exc}"
                )