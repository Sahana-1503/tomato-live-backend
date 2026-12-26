from math import radians, sin, cos, sqrt, atan2

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Order, OrderOffer, Rider

from app.services.rider_presence import (
    get_online_cutoff
)


EARTH_RADIUS_KM = 6371

ACTIVE_STATUSES = (
    "ACCEPTED",
    "PICKED_UP",
)


def calculate_distance(
    latitude1: float,
    longitude1: float,
    latitude2: float,
    longitude2: float
) -> float:

    lat1 = radians(latitude1)
    lon1 = radians(longitude1)

    lat2 = radians(latitude2)
    lon2 = radians(longitude2)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        sin(delta_lat / 2) ** 2
        +
        cos(lat1)
        * cos(lat2)
        * sin(delta_lon / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    c = 2 * atan2(
        sqrt(a),
        sqrt(1 - a)
    )

    return EARTH_RADIUS_KM * c


def find_nearest_rider(
    db: Session,
    pickup_latitude: float,
    pickup_longitude: float,
    order_id: int | None = None
) -> tuple[Rider, float] | None:

    active_order_count = (
        select(func.count(Order.id))
        .where(
            Order.rider_id == Rider.id,
            Order.status.in_(ACTIVE_STATUSES)
        )
        .correlate(Rider)
        .scalar_subquery()
    )

    statement = select(Rider).where(
        Rider.is_available.is_(True),

        Rider.latitude.is_not(None),

        Rider.longitude.is_not(None),

        Rider.location_updated_at > get_online_cutoff(),

        active_order_count < Rider.capacity
    )

    if order_id is not None:

        previous_rider_ids = (
            select(OrderOffer.rider_id)
            .where(OrderOffer.order_id == order_id)
        )

        statement = statement.where(
            Rider.id.not_in(previous_rider_ids)
        )

    riders = db.scalars(statement).all()

    nearest_rider = None

    shortest_distance = float("inf")

    for rider in riders:

        distance = calculate_distance(
            pickup_latitude,
            pickup_longitude,
            rider.latitude,
            rider.longitude
        )

        if distance < shortest_distance:

            shortest_distance = distance

            nearest_rider = rider

    if nearest_rider is None:
        return None

    return nearest_rider, shortest_distance