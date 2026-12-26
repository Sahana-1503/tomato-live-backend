import pytest

from app.models import User
from app.security import hash_password


ORDER_DATA = {
    "item_name": "Paneer Pizza",
    "quantity": 2,
    "delivery_address": "Mysuru, Karnataka",
    "pickup_latitude": 12.2958,
    "pickup_longitude": 76.6394
}


@pytest.fixture
def lifecycle_admin(client, db_session):

    admin = User(
        email="lifecycle-admin@test.example",
        password_hash=hash_password("Admin12345"),
        role="admin"
    )

    db_session.add(admin)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "lifecycle-admin@test.example",
            "password": "Admin12345"
        }
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        )
    }


def create_order(client, customer_headers, key):

    return client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            **customer_headers,
            "Idempotency-Key": key
        }
    )


def make_offer(
    client,
    order_id,
    admin_headers,
    rider_headers
):

    ready = client.patch(
        f"/orders/{order_id}/ready",
        headers=admin_headers
    )

    assert ready.status_code == 200, ready.text

    location = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958,
            "longitude": 76.6394
        },
        headers=rider_headers
    )

    assert location.status_code == 200, location.text

    online = client.patch(
        "/riders/me/availability",
        json={"is_available": True},
        headers=rider_headers
    )

    assert online.status_code == 200, online.text

    dispatch = client.post(
        "/dispatch/nearest-rider",
        json={
            "pickup_latitude": 12.2958,
            "pickup_longitude": 76.6394
        },
        headers=admin_headers
    )

    assert dispatch.status_code == 200, dispatch.text

    offer = client.post(
        "/offers",
        json={
            "order_id": order_id,
            "rider_id": dispatch.json()["rider_id"],
            "distance_km": dispatch.json()["distance_km"]
        },
        headers=admin_headers
    )

    assert offer.status_code == 201, offer.text

    return offer.json()["id"]


# 1. Complete successful lifecycle

def test_complete_order_lifecycle(
    client,
    customer_headers,
    rider_headers,
    lifecycle_admin
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-001"
    )

    assert created.status_code == 201, created.text
    assert created.json()["status"] == "PLACED"

    order_id = created.json()["id"]

    offer_id = make_offer(
        client,
        order_id,
        lifecycle_admin,
        rider_headers
    )

    accepted = client.post(
        f"/offers/{offer_id}/accept",
        headers=rider_headers
    )

    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "ACCEPTED"

    picked_up = client.patch(
        f"/orders/{order_id}/pickup",
        headers=rider_headers
    )

    assert picked_up.status_code == 200, picked_up.text
    assert picked_up.json()["status"] == "PICKED_UP"

    delivered = client.patch(
        f"/orders/{order_id}/deliver",
        headers=rider_headers
    )

    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["status"] == "DELIVERED"

    final_order = client.get(
        f"/orders/{order_id}",
        headers=customer_headers
    )

    assert final_order.status_code == 200
    assert final_order.json()["status"] == "DELIVERED"


# 2. Cannot deliver before pickup

def test_cannot_deliver_before_pickup(
    client,
    customer_headers,
    rider_headers,
    lifecycle_admin
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-002"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    offer_id = make_offer(
        client,
        order_id,
        lifecycle_admin,
        rider_headers
    )

    accepted = client.post(
        f"/offers/{offer_id}/accept",
        headers=rider_headers
    )

    assert accepted.status_code == 200

    delivered = client.patch(
        f"/orders/{order_id}/deliver",
        headers=rider_headers
    )

    assert delivered.status_code == 409

    assert (
        "ACCEPTED to DELIVERED"
        in delivered.json()["detail"]
    )


# 3. Cannot pickup same order twice

def test_duplicate_pickup_rejected(
    client,
    customer_headers,
    rider_headers,
    lifecycle_admin
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-003"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    offer_id = make_offer(
        client,
        order_id,
        lifecycle_admin,
        rider_headers
    )

    accepted = client.post(
        f"/offers/{offer_id}/accept",
        headers=rider_headers
    )

    assert accepted.status_code == 200

    first = client.patch(
        f"/orders/{order_id}/pickup",
        headers=rider_headers
    )

    assert first.status_code == 200

    second = client.patch(
        f"/orders/{order_id}/pickup",
        headers=rider_headers
    )

    assert second.status_code == 409


# 4. Customer cannot mark order picked up

def test_customer_cannot_pickup_order(
    client,
    customer_headers
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-004"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    response = client.patch(
        f"/orders/{order_id}/pickup",
        headers=customer_headers
    )

    assert response.status_code == 403


# 5. Customer cannot mark order delivered

def test_customer_cannot_deliver_order(
    client,
    customer_headers
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-005"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    response = client.patch(
        f"/orders/{order_id}/deliver",
        headers=customer_headers
    )

    assert response.status_code == 403
    
# 6. Unauthenticated user cannot pick up

def test_unauthenticated_cannot_pickup(client):

    response = client.patch(
        "/orders/1/pickup"
    )

    assert response.status_code == 401


# 7. Unauthenticated user cannot deliver

def test_unauthenticated_cannot_deliver(client):

    response = client.patch(
        "/orders/1/deliver"
    )

    assert response.status_code == 401


# 8. Nonexistent assigned order returns 404

def test_nonexistent_assigned_order(
    client,
    rider_headers
):

    response = client.patch(
        "/orders/999999999/pickup",
        headers=rider_headers
    )

    assert response.status_code == 404


# 9. Another rider cannot pick up assigned order

def test_another_rider_cannot_pickup(
    client,
    customer_headers,
    rider_headers,
    lifecycle_admin
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-006"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    offer_id = make_offer(
        client,
        order_id,
        lifecycle_admin,
        rider_headers
    )

    accepted = client.post(
        f"/offers/{offer_id}/accept",
        headers=rider_headers
    )

    assert accepted.status_code == 200

    registration = client.post(
        "/auth/register",
        json={
            "email": "other-rider@test.example",
            "password": "Rider12345",
            "role": "rider"
        }
    )

    assert registration.status_code == 201, registration.text

    login = client.post(
        "/auth/login",
        json={
            "email": "other-rider@test.example",
            "password": "Rider12345"
        }
    )

    assert login.status_code == 200

    other_headers = {
        "Authorization": (
            f"Bearer {login.json()['access_token']}"
        )
    }

    response = client.patch(
        f"/orders/{order_id}/pickup",
        headers=other_headers
    )

    assert response.status_code == 404


# 10. Another rider cannot deliver assigned order

def test_another_rider_cannot_deliver(
    client,
    customer_headers,
    rider_headers,
    lifecycle_admin
):

    created = create_order(
        client,
        customer_headers,
        "lifecycle-007"
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    offer_id = make_offer(
        client,
        order_id,
        lifecycle_admin,
        rider_headers
    )

    accepted = client.post(
        f"/offers/{offer_id}/accept",
        headers=rider_headers
    )

    assert accepted.status_code == 200

    pickup = client.patch(
        f"/orders/{order_id}/pickup",
        headers=rider_headers
    )

    assert pickup.status_code == 200

    registration = client.post(
        "/auth/register",
        json={
            "email": "other-rider@test.example",
            "password": "Rider12345",
            "role": "rider"
        }
    )

    assert registration.status_code == 201, registration.text

    login = client.post(
        "/auth/login",
        json={
            "email": "other-rider@test.example",
            "password": "Rider12345"
        }
    )

    assert login.status_code == 200

    other_headers = {
        "Authorization": (
            f"Bearer {login.json()['access_token']}"
        )
    }

    response = client.patch(
        f"/orders/{order_id}/deliver",
        headers=other_headers
    )

    assert response.status_code == 404