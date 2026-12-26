import json

import pytest

from app.services.payment_security import (
    generate_signature,
    get_webhook_secret
)


ORDER_DATA = {
    "item_name": "Paneer Pizza",
    "quantity": 2,
    "delivery_address": "Mysuru, Karnataka",
    "pickup_latitude": 12.2958,
    "pickup_longitude": 76.6394
}

AMOUNT = 250.0


@pytest.fixture
def payment_order(client, customer_headers):

    response = client.post(
        "/orders",
        json=ORDER_DATA,
        headers={
            **customer_headers,
            "Idempotency-Key": "payment-test-order-001"
        }
    )

    assert response.status_code == 201, response.text

    return response.json()["id"]


@pytest.fixture
def pending_payment(
    client,
    customer_headers,
    payment_order
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": AMOUNT},
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    return response.json()


def send_webhook(
    client,
    payload,
    valid_signature=True
):

    raw_body = json.dumps(
        payload,
        separators=(",", ":")
    ).encode("utf-8")

    if valid_signature:

        signature = generate_signature(
            raw_body,
            get_webhook_secret()
        )

    else:

        signature = "0" * 64

    return client.post(
        "/payments/webhook",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature
        }
    )


def make_payload(
    order_id,
    event_id="evt_test_001",
    event_type="payment.success",
    amount=AMOUNT,
    provider_payment_id="pay_test_001"
):

    return {
        "event_id": event_id,
        "event_type": event_type,
        "order_id": order_id,
        "provider_payment_id": provider_payment_id,
        "amount": amount
    }


def test_create_payment(
    pending_payment,
    payment_order
):

    assert pending_payment["order_id"] == payment_order

    assert pending_payment["amount"] == AMOUNT

    assert pending_payment["status"] == "PENDING"

    assert pending_payment["provider_payment_id"] is None


def test_duplicate_payment_returns_same_payment(
    client,
    customer_headers,
    payment_order,
    pending_payment
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": AMOUNT},
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    assert response.json()["id"] == pending_payment["id"]


def test_duplicate_payment_with_different_amount(
    client,
    customer_headers,
    payment_order,
    pending_payment
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": 500.0},
        headers=customer_headers
    )

    assert response.status_code == 409

    assert response.json()["detail"] == "Payment amount already fixed"


def test_get_payment(
    client,
    customer_headers,
    payment_order,
    pending_payment
):

    response = client.get(
        f"/payments/orders/{payment_order}",
        headers=customer_headers
    )

    assert response.status_code == 200, response.text

    assert response.json()["id"] == pending_payment["id"]


def test_unauthorized_payment_creation(
    client,
    payment_order
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": AMOUNT}
    )

    assert response.status_code == 401


def test_rider_cannot_create_payment(
    client,
    rider_headers,
    payment_order
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": AMOUNT},
        headers=rider_headers
    )

    assert response.status_code == 403


def test_get_missing_payment(
    client,
    customer_headers,
    payment_order
):

    response = client.get(
        f"/payments/orders/{payment_order}",
        headers=customer_headers
    )

    assert response.status_code == 404

    assert response.json()["detail"] == "Payment not found"


def test_invalid_payment_amount(
    client,
    customer_headers,
    payment_order
):

    response = client.post(
        f"/payments/orders/{payment_order}",
        json={"amount": 0},
        headers=customer_headers
    )

    assert response.status_code == 422


def test_invalid_webhook_signature(
    client,
    payment_order,
    pending_payment
):

    payload = make_payload(payment_order)

    response = send_webhook(
        client,
        payload,
        valid_signature=False
    )

    assert response.status_code == 401

    assert response.json()["detail"] == "Invalid webhook signature"


def test_webhook_with_wrong_amount(
    client,
    payment_order,
    pending_payment
):

    payload = make_payload(
        payment_order,
        amount=999.0
    )

    response = send_webhook(client, payload)

    assert response.status_code == 409

    assert response.json()["detail"] == "Payment amount mismatch"


def test_successful_payment_webhook(
    client,
    payment_order,
    pending_payment
):

    payload = make_payload(payment_order)

    response = send_webhook(client, payload)

    assert response.status_code == 200, response.text

    assert response.json()["payment_status"] == "SUCCESS"


def test_duplicate_webhook_event(
    client,
    payment_order,
    pending_payment
):

    payload = make_payload(payment_order)

    first = send_webhook(client, payload)

    second = send_webhook(client, payload)

    assert first.status_code == 200, first.text

    assert first.json()["payment_status"] == "SUCCESS"

    assert second.status_code == 200, second.text

    assert second.json()["message"] == "Duplicate event ignored"


def test_failed_payment_webhook(
    client,
    payment_order,
    pending_payment
):

    payload = make_payload(
        payment_order,
        event_type="payment.failed"
    )

    response = send_webhook(client, payload)

    assert response.status_code == 200, response.text

    assert response.json()["payment_status"] == "FAILED"


def test_successful_payment_cannot_be_reversed(
    client,
    payment_order,
    pending_payment
):

    success_payload = make_payload(payment_order)

    first = send_webhook(client, success_payload)

    assert first.status_code == 200, first.text

    failed_payload = make_payload(
        payment_order,
        event_id="evt_failed_002",
        event_type="payment.failed"
    )

    second = send_webhook(client, failed_payload)

    assert second.status_code == 409, second.text

    assert (
        second.json()["detail"]
        == "Successful payment cannot be reversed by this event"
    )


def test_webhook_without_payment(
    client,
    payment_order
):

    payload = make_payload(payment_order)

    response = send_webhook(client, payload)

    assert response.status_code == 404

    assert response.json()["detail"] == "Payment not found"