from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy import select

from app.models import Order, OrderOffer, Rider, User
from app.security import hash_password


ORDER_DATA = {
    "item_name": "Paneer Pizza",
    "quantity": 2,
    "delivery_address": "Mysuru",
    "pickup_latitude": 12.2958,
    "pickup_longitude": 76.6394
}


@pytest.fixture
def admin_headers(client, db_session):

    admin = User(
        email="admin@test.example",
        password_hash=hash_password("Admin12345"),
        role="admin"
    )

    db_session.add(admin)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@test.example",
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
def ready_order(
    client,
    customer_headers,
    db_session,
    pay_order
):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            **customer_headers,
            "Idempotency-Key": "offer-test-order-001"
        }
    )

    assert response.status_code == 201, response.text

    order_id = response.json()["id"]

    pay_order(order_id)

    order = db_session.get(Order, order_id)

    order.status = "READY"

    db_session.commit()

    return order_id


@pytest.fixture
def available_rider(
    client,
    rider_headers,
    db_session
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958,
            "longitude": 76.6394
        },
        headers=rider_headers
    )

    assert response.status_code == 200, response.text

    response = client.patch(
        "/riders/me/availability",
        json={"is_available": True},
        headers=rider_headers
    )

    assert response.status_code == 200, response.text

    rider = db_session.scalar(
        select(Rider)
        .join(User, Rider.user_id == User.id)
        .where(User.email == "rider@test.example")
    )

    assert rider is not None

    return rider.id


@pytest.fixture
def pending_offer(
    client,
    admin_headers,
    ready_order,
    available_rider
):

    response = client.post(
        "/offers",
        json={
            "order_id": ready_order,
            "rider_id": available_rider,
            "distance_km": 1.5
        },
        headers=admin_headers
    )

    assert response.status_code == 201, response.text

    return response.json()


# 1. Admin can create an offer

def test_create_offer(pending_offer):

    assert pending_offer["status"] == "PENDING"
    assert pending_offer["distance_km"] == 1.5
    assert pending_offer["responded_at"] is None


# 2. Customer cannot create an offer

def test_customer_cannot_create_offer(
    client,
    customer_headers,
    ready_order,
    available_rider
):

    response = client.post(
        "/offers",
        json={
            "order_id": ready_order,
            "rider_id": available_rider,
            "distance_km": 1.5
        },
        headers=customer_headers
    )

    assert response.status_code == 403


# 3. Unauthenticated offer creation is rejected

def test_create_offer_unauthenticated(client):

    response = client.post(
        "/offers",
        json={
            "order_id": 1,
            "rider_id": 1,
            "distance_km": 1.5
        }
    )

    assert response.status_code == 401


# 4. Duplicate pending offer is rejected

def test_duplicate_pending_offer(
    client,
    admin_headers,
    pending_offer
):

    response = client.post(
        "/offers",
        json={
            "order_id": pending_offer["order_id"],
            "rider_id": pending_offer["rider_id"],
            "distance_km": 1.5
        },
        headers=admin_headers
    )

    assert response.status_code == 409


# 5. Offline rider cannot receive an offer

def test_offline_rider_offer(
    client,
    admin_headers,
    ready_order,
    available_rider,
    db_session
):

    rider = db_session.get(Rider, available_rider)

    rider.is_available = False

    db_session.commit()

    response = client.post(
        "/offers",
        json={
            "order_id": ready_order,
            "rider_id": available_rider,
            "distance_km": 1.5
        },
        headers=admin_headers
    )

    assert response.status_code == 409

    assert response.json()["detail"] == "Rider is offline"


# 6. Rider can see pending offers

def test_list_pending_offers(
    client,
    rider_headers,
    pending_offer
):

    response = client.get(
        "/offers/pending",
        headers=rider_headers
    )

    assert response.status_code == 200

    offer_ids = [
        offer["id"]
        for offer in response.json()
    ]

    assert pending_offer["id"] in offer_ids


# 7. Customer cannot list rider offers

def test_customer_cannot_list_offers(
    client,
    customer_headers
):

    response = client.get(
        "/offers/pending",
        headers=customer_headers
    )

    assert response.status_code == 403


# 8. Rider can accept an offer

def test_accept_offer(
    client,
    rider_headers,
    pending_offer,
    db_session
):

    response = client.post(
        f"/offers/{pending_offer['id']}/accept",
        headers=rider_headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "ACCEPTED"

    assert response.json()["responded_at"] is not None

    db_session.expire_all()

    order = db_session.get(
        Order,
        pending_offer["order_id"]
    )

    assert order.status == "ACCEPTED"

    assert order.rider_id == pending_offer["rider_id"]


# 9. Duplicate acceptance is rejected

def test_duplicate_acceptance(
    client,
    rider_headers,
    pending_offer
):

    url = f"/offers/{pending_offer['id']}/accept"

    first = client.post(
        url,
        headers=rider_headers
    )

    second = client.post(
        url,
        headers=rider_headers
    )

    assert first.status_code == 200

    assert second.status_code == 409


# 10. Rider can reject an offer

def test_reject_offer(
    client,
    rider_headers,
    pending_offer,
    db_session
):

    response = client.post(
        f"/offers/{pending_offer['id']}/reject",
        headers=rider_headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "REJECTED"

    db_session.expire_all()

    order = db_session.get(
        Order,
        pending_offer["order_id"]
    )

    assert order.status == "READY"

    assert order.rider_id is None


# 11. Rejected offer cannot be accepted

def test_accept_rejected_offer(
    client,
    rider_headers,
    pending_offer
):

    rejected = client.post(
        f"/offers/{pending_offer['id']}/reject",
        headers=rider_headers
    )

    accepted = client.post(
        f"/offers/{pending_offer['id']}/accept",
        headers=rider_headers
    )

    assert rejected.status_code == 200

    assert accepted.status_code == 409


# 12. Customer cannot accept an offer

def test_customer_cannot_accept_offer(
    client,
    customer_headers,
    pending_offer
):

    response = client.post(
        f"/offers/{pending_offer['id']}/accept",
        headers=customer_headers
    )

    assert response.status_code == 403


# 13. Missing offer returns 404

def test_missing_offer(
    client,
    rider_headers
):

    response = client.post(
        "/offers/999999/accept",
        headers=rider_headers
    )

    assert response.status_code == 404


# 14. Expired offer cannot be accepted

def test_expired_offer(
    client,
    rider_headers,
    pending_offer,
    db_session
):

    offer = db_session.get(
        OrderOffer,
        pending_offer["id"]
    )

    offer.expires_at = (
        datetime.now(timezone.utc)
        - timedelta(seconds=5)
    )

    db_session.commit()

    response = client.post(
        f"/offers/{pending_offer['id']}/accept",
        headers=rider_headers
    )

    assert response.status_code == 409

    assert response.json()["detail"] == "Offer has expired"

    db_session.expire_all()

    offer = db_session.get(
        OrderOffer,
        pending_offer["id"]
    )

    assert offer.status == "EXPIRED"


# 15. Invalid distance is rejected

def test_invalid_offer_distance(
    client,
    admin_headers,
    ready_order,
    available_rider
):

    response = client.post(
        "/offers",
        json={
            "order_id": ready_order,
            "rider_id": available_rider,
            "distance_km": -1
        },
        headers=admin_headers
    )

    assert response.status_code == 422


# 16. Unpaid order cannot be dispatched

def test_unpaid_order_cannot_receive_offer(
    client,
    customer_headers,
    admin_headers,
    available_rider,
    db_session
):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            **customer_headers,
            "Idempotency-Key": "unpaid-offer-001"
        }
    )

    assert response.status_code == 201, response.text

    order_id = response.json()["id"]

    order = db_session.get(Order, order_id)

    order.status = "READY"

    db_session.commit()

    response = client.post(
        "/offers",
        json={
            "order_id": order_id,
            "rider_id": available_rider,
            "distance_km": 1.5
        },
        headers=admin_headers
    )

    assert response.status_code == 409

    assert (
        response.json()["detail"]
        == "Successful payment required before dispatch"
    )

    offers = db_session.scalars(
        select(OrderOffer).where(
            OrderOffer.order_id == order_id
        )
    ).all()

    assert len(offers) == 0


# 17. Rider cannot accept an offer without payment

def test_unpaid_offer_cannot_be_accepted(
    client,
    customer_headers,
    rider_headers,
    available_rider,
    db_session
):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            **customer_headers,
            "Idempotency-Key": "unpaid-accept-001"
        }
    )

    assert response.status_code == 201, response.text

    order_id = response.json()["id"]

    order = db_session.get(Order, order_id)

    order.status = "READY"

    db_session.commit()

    # Simulate an existing offer created before payment
    # validation was enforced.

    offer = OrderOffer(
        order_id=order_id,
        rider_id=available_rider,
        distance_km=1.5,
        status="PENDING",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(seconds=30)
        )
    )

    db_session.add(offer)

    db_session.commit()

    response = client.post(
        f"/offers/{offer.id}/accept",
        headers=rider_headers
    )

    assert response.status_code == 409

    assert (
        response.json()["detail"]
        == "Successful payment required before dispatch"
    )

    db_session.expire_all()

    order = db_session.get(Order, order_id)

    offer = db_session.get(OrderOffer, offer.id)

    assert order.status == "READY"

    assert order.rider_id is None

    assert offer.status == "PENDING"