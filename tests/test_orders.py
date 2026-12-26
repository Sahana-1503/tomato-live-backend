ORDER_DATA = {
    "item_name": "Paneer Pizza",
    "quantity": 2,
    "delivery_address": "Mysuru, Karnataka",
    "pickup_latitude": 12.2958,
    "pickup_longitude": 76.6394
}


def order_headers(auth_headers, key):

    return {
        **auth_headers,
        "Idempotency-Key": key
    }


def test_create_order(client, customer_headers):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=order_headers(
            customer_headers,
            "test-order-001"
        )
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["item_name"] == "Paneer Pizza"
    assert data["quantity"] == 2
    assert data["status"] == "PLACED"
    assert data["pickup_latitude"] == 12.2958


def test_same_idempotency_key_returns_same_order(
    client,
    customer_headers
):

    headers = order_headers(
        customer_headers,
        "test-order-002"
    )

    first = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=headers
    )

    second = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=headers
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 200, second.text

    assert first.json()["id"] == second.json()["id"]


def test_idempotency_key_with_different_payload(
    client,
    customer_headers
):

    headers = order_headers(
        customer_headers,
        "test-order-003"
    )

    first = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=headers
    )

    assert first.status_code == 201

    changed_data = {
        **ORDER_DATA,
        "quantity": 5
    }

    second = client.post(
        "/orders",
        json=changed_data,
        headers=headers
    )

    assert second.status_code == 409


def test_missing_idempotency_key(client, customer_headers):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=customer_headers
    )

    assert response.status_code == 422


def test_invalid_quantity(client, customer_headers):

    invalid_data = {
        **ORDER_DATA,
        "quantity": 0
    }

    response = client.post(
        "/orders",
        json=invalid_data,
        headers=order_headers(
            customer_headers,
            "test-order-004"
        )
    )

    assert response.status_code == 422


def test_unauthorized_order_creation(client):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            "Idempotency-Key": "test-order-005"
        }
    )

    assert response.status_code == 401


def test_rider_cannot_create_customer_order(
    client,
    rider_headers
):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=order_headers(
            rider_headers,
            "test-order-006"
        )
    )

    assert response.status_code == 403


def test_customer_can_list_orders(
    client,
    customer_headers
):

    created = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=order_headers(
            customer_headers,
            "test-order-007"
        )
    )

    assert created.status_code == 201

    response = client.get(
        "/orders",
        headers=customer_headers
    )

    assert response.status_code == 200

    order_ids = [
        order["id"]
        for order in response.json()
    ]

    assert created.json()["id"] in order_ids


def test_customer_cannot_access_another_order(
    client,
    customer_headers
):

    created = client.post(
        "/orders",
        json=ORDER_DATA,
        headers=order_headers(
            customer_headers,
            "test-order-008"
        )
    )

    assert created.status_code == 201

    order_id = created.json()["id"]

    second_customer = {
        "email": "second@test.example",
        "password": "Customer123",
        "role": "customer"
    }

    registration = client.post(
        "/auth/register",
        json=second_customer
    )

    assert registration.status_code == 201

    login = client.post(
        "/auth/login",
        json={
            "email": second_customer["email"],
            "password": second_customer["password"]
        }
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    response = client.get(
        f"/orders/{order_id}",
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    assert response.status_code == 404