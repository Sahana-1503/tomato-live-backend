import hashlib

import hmac

import os

from dotenv import load_dotenv


load_dotenv()


def get_webhook_secret() -> str:

    secret = os.getenv(
        "PAYMENT_WEBHOOK_SECRET"
    )

    if not secret:

        raise RuntimeError(
            "PAYMENT_WEBHOOK_SECRET is missing"
        )

    return secret


def generate_signature(
    payload: bytes,
    secret: str
) -> str:

    return hmac.new(

        secret.encode("utf-8"),

        payload,

        hashlib.sha256

    ).hexdigest()


def verify_signature(
    payload: bytes,
    received_signature: str,
    secret: str
) -> bool:

    expected_signature = generate_signature(

        payload,

        secret
    )

    return hmac.compare_digest(

        expected_signature,

        received_signature
    )