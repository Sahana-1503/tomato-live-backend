from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy import select

from app.models import Order, OrderOffer, Rider, User
from app.security import hash_password

from app.services.dispatch import (
    calculate_distance,
    find_nearest_rider
)


PICKUP = {
    "pickup_latitude": 12.2958,
    "pickup_longitude": 76.6394
}


@pytest.fixture
def dispatch_admin_headers(client, db_session):

    admin = User(
        email="dispatch-admin@test.example",
        password_hash=hash_password("Admin12345"),
        role="admin"
    )

    db_session.add(admin)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "dispatch-admin@test.example",
            "password": "Admin12345"
        }
    )

    assert response.status_code == 200, response.text

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        )
    }


@pytest.fixture
def dispatch_rider(db_session, rider_headers):

    rider = db_session.scalar(
        select(Rider)
        .join(User, Rider.user_id == User.id)
        .where(User.email == "rider@test.example")
    )

    assert rider is not None

    rider.is_available = True
    rider.latitude = PICKUP["pickup_latitude"]
    rider.longitude = PICKUP["pickup_longitude"]
    rider.location_updated_at = datetime.now(timezone.utc)
    rider.capacity = 2

    db_session.commit()

    return rider.id


def nearest(client, headers, payload=PICKUP):

    return client.post(
        "/dispatch/nearest-rider",
        json=payload,
        headers=headers
    )


# 1. Admin can find nearest rider

def test_find_nearest_rider(
    client,
    dispatch_admin_headers,
    dispatch_rider
):

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["rider_id"] == dispatch_rider
    assert data["distance_km"] == 0


# 2. Unauthenticated request denied

def test_dispatch_requires_authentication(client):

    response = client.post(
        "/dispatch/nearest-rider",
        json=PICKUP
    )

    assert response.status_code == 401


# 3. Customer cannot dispatch

def test_customer_cannot_dispatch(
    client,
    customer_headers
):

    response = nearest(
        client,
        customer_headers
    )

    assert response.status_code == 403


# 4. Rider cannot dispatch

def test_rider_cannot_dispatch(
    client,
    rider_headers
):

    response = nearest(
        client,
        rider_headers
    )

    assert response.status_code == 403


# 5. No eligible riders

def test_no_eligible_riders(
    client,
    dispatch_admin_headers
):

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404

    assert (
        response.json()["detail"]
        == "No eligible riders found"
    )


# 6. Offline rider excluded

def test_offline_rider_excluded(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(Rider, dispatch_rider)

    rider.is_available = False

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 7. Missing latitude excluded

def test_missing_rider_latitude(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(Rider, dispatch_rider)

    rider.latitude = None

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 8. Missing longitude excluded

def test_missing_rider_longitude(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(Rider, dispatch_rider)

    rider.longitude = None

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 9. Missing location timestamp excluded

def test_missing_location_timestamp(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(Rider, dispatch_rider)

    rider.location_updated_at = None

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 10. Expired rider location excluded

def test_stale_rider_location(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(Rider, dispatch_rider)

    rider.location_updated_at = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    )

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 11. Invalid pickup latitude

def test_invalid_pickup_latitude(
    client,
    dispatch_admin_headers
):

    response = nearest(
        client,
        dispatch_admin_headers,
        {
            "pickup_latitude": 91,
            "pickup_longitude": 76.6394
        }
    )

    assert response.status_code == 422


# 12. Invalid pickup longitude

def test_invalid_pickup_longitude(
    client,
    dispatch_admin_headers
):

    response = nearest(
        client,
        dispatch_admin_headers,
        {
            "pickup_latitude": 12.2958,
            "pickup_longitude": 181
        }
    )

    assert response.status_code == 422


# 13. Missing pickup coordinates

def test_missing_pickup_coordinates(
    client,
    dispatch_admin_headers
):

    response = nearest(
        client,
        dispatch_admin_headers,
        {}
    )

    assert response.status_code == 422


# 14. Haversine distance calculation

def test_distance_calculation():

    distance = calculate_distance(
        12.9716,
        77.5946,
        12.2958,
        76.6394
    )

    assert 125 < distance < 135


# 15. Distance from a point to itself

def test_same_location_distance():

    distance = calculate_distance(
        12.2958,
        76.6394,
        12.2958,
        76.6394
    )

    assert distance == 0
    
# 16. Nearest rider selected among multiple riders

def test_nearest_among_multiple_riders(
    client,
    db_session,
    dispatch_admin_headers,
    dispatch_rider
):

    first_rider = db_session.get(
        Rider,
        dispatch_rider
    )

    first_rider.latitude = 12.3500
    first_rider.longitude = 76.7000

    second_user = User(
        email="dispatch-rider2@test.example",
        password_hash=hash_password("Rider12345"),
        role="rider"
    )

    db_session.add(second_user)
    db_session.flush()

    second_rider = Rider(
        user_id=second_user.id,
        capacity=2,
        is_available=True,
        latitude=12.2960,
        longitude=76.6395,
        location_updated_at=datetime.now(timezone.utc)
    )

    db_session.add(second_rider)
    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 200, response.text

    assert (
        response.json()["rider_id"]
        == second_rider.id
    )


# 17. Rider at capacity excluded

def test_rider_at_capacity_excluded(
    client,
    db_session,
    customer_headers,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(
        Rider,
        dispatch_rider
    )

    rider.capacity = 1

    order_response = client.post(
        "/orders",
        headers={
            **customer_headers,
            "Idempotency-Key": "dispatch-capacity-001"
        },
        json={
            "item_name": "Paneer Pizza",
            "quantity": 1,
            "delivery_address": "Mysuru",
            **PICKUP
        }
    )

    assert order_response.status_code == 201

    order = db_session.get(
        Order,
        order_response.json()["id"]
    )

    order.rider_id = dispatch_rider
    order.status = "ACCEPTED"

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404


# 18. Delivered order does not consume capacity

def test_delivered_order_does_not_consume_capacity(
    client,
    db_session,
    customer_headers,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(
        Rider,
        dispatch_rider
    )

    rider.capacity = 1

    order_response = client.post(
        "/orders",
        headers={
            **customer_headers,
            "Idempotency-Key": "dispatch-capacity-002"
        },
        json={
            "item_name": "Burger",
            "quantity": 1,
            "delivery_address": "Mysuru",
            **PICKUP
        }
    )

    assert order_response.status_code == 201

    order = db_session.get(
        Order,
        order_response.json()["id"]
    )

    order.rider_id = dispatch_rider
    order.status = "DELIVERED"

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 200, response.text

    assert (
        response.json()["rider_id"]
        == dispatch_rider
    )


# 19. Previously offered rider excluded

def test_previous_offer_excludes_rider(
    client,
    db_session,
    customer_headers,
    dispatch_rider
):

    order_response = client.post(
        "/orders",
        headers={
            **customer_headers,
            "Idempotency-Key": "dispatch-exclusion-001"
        },
        json={
            "item_name": "Pizza",
            "quantity": 1,
            "delivery_address": "Mysuru",
            **PICKUP
        }
    )

    assert order_response.status_code == 201

    order = db_session.get(
        Order,
        order_response.json()["id"]
    )

    order.status = "READY"

    offer = OrderOffer(
        order_id=order.id,
        rider_id=dispatch_rider,
        status="REJECTED",
        distance_km=1.0,
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(seconds=30)
        )
    )

    db_session.add(offer)
    db_session.commit()

    result = find_nearest_rider(
        db_session,
        PICKUP["pickup_latitude"],
        PICKUP["pickup_longitude"],
        order_id=order.id
    )

    assert result is None


# 20. Picked-up order consumes capacity

def test_picked_up_order_consumes_capacity(
    client,
    db_session,
    customer_headers,
    dispatch_admin_headers,
    dispatch_rider
):

    rider = db_session.get(
        Rider,
        dispatch_rider
    )

    rider.capacity = 1

    order_response = client.post(
        "/orders",
        headers={
            **customer_headers,
            "Idempotency-Key": "dispatch-capacity-003"
        },
        json={
            "item_name": "Sandwich",
            "quantity": 1,
            "delivery_address": "Mysuru",
            **PICKUP
        }
    )

    assert order_response.status_code == 201

    order = db_session.get(
        Order,
        order_response.json()["id"]
    )

    order.rider_id = dispatch_rider
    order.status = "PICKED_UP"

    db_session.commit()

    response = nearest(
        client,
        dispatch_admin_headers
    )

    assert response.status_code == 404