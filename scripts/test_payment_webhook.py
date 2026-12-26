import json

import requests

from app.services.payment_security import (
    generate_signature,
    get_webhook_secret
)


BASE_URL = "http://127.0.0.1:8000"

ORDER_ID = int(input("Enter test order ID: "))

AMOUNT = 250.0


def send_webhook(
    payload: dict,
    use_valid_signature: bool = True
):
    raw_body = json.dumps(
        payload,
        separators=(",", ":")
    ).encode("utf-8")

    if use_valid_signature:
        signature = generate_signature(
            raw_body,
            get_webhook_secret()
        )
    else:
        signature = "0" * 64

    response = requests.post(
        f"{BASE_URL}/payments/webhook",
        data=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature
        },
        timeout=10
    )

    print("HTTP status:", response.status_code)

    try:
        print("Response:", response.json())
    except ValueError:
        print("Response:", response.text)

    return response


def main():

    payload = {
        "event_id": f"evt_success_order_{ORDER_ID}",
        "event_type": "payment.success",
        "order_id": ORDER_ID,
        "provider_payment_id": f"pay_test_order_{ORDER_ID}",
        "amount": AMOUNT
    }

    print("\n--- Test 1: Invalid signature ---")

    response = send_webhook(
        payload,
        use_valid_signature=False
    )

    assert response.status_code == 401


    print("\n--- Test 2: Incorrect payment amount ---")

    wrong_amount_payload = {
        **payload,
        "event_id": f"evt_wrong_amount_{ORDER_ID}",
        "amount": 999.0
    }

    response = send_webhook(
        wrong_amount_payload
    )

    assert response.status_code == 409


    print("\n--- Test 3: Valid payment webhook ---")

    response = send_webhook(payload)

    assert response.status_code == 200

    assert (
        response.json()["payment_status"]
        == "SUCCESS"
    )


    print("\n--- Test 4: Duplicate webhook event ---")

    response = send_webhook(payload)

    assert response.status_code == 200

    assert (
        response.json()["message"]
        == "Duplicate event ignored"
    )


    print("\n--- Test 5: Attempt to reverse successful payment ---")

    failed_payload = {
        **payload,
        "event_id": f"evt_failed_order_{ORDER_ID}",
        "event_type": "payment.failed"
    }

    response = send_webhook(failed_payload)

    assert response.status_code == 409


    print("\nAll 5 webhook tests passed!")


if __name__ == "__main__":
    main()