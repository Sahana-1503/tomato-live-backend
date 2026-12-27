from fastapi import HTTPException

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models import (
    Order,
    Payment,
    PaymentWebhookEvent
)

from app.schemas.payment import (
    PaymentWebhookPayload
)


def get_order_payment(

    db: Session,

    order_id: int,

    customer_id: int

) -> Payment | None:

    statement = (

        select(Payment)

        .join(

            Order,

            Payment.order_id == Order.id
        )

        .where(

            Payment.order_id == order_id,

            Order.customer_id == customer_id
        )
    )

    return db.scalar(statement)


def create_payment(

    db: Session,

    order_id: int,

    customer_id: int,

    amount: float

) -> Payment:

    order = db.scalar(

        select(Order).where(

            Order.id == order_id,

            Order.customer_id == customer_id
        )
    )

    if order is None:

        raise HTTPException(

            status_code=404,

            detail="Order not found"
        )

    existing = db.scalar(

        select(Payment).where(

            Payment.order_id == order_id
        )
    )

    if existing is not None:

        if existing.amount != amount:

            raise HTTPException(

                status_code=409,

                detail="Payment amount already fixed"
            )

        return existing

    payment = Payment(

        order_id=order_id,

        amount=amount,

        status="PENDING"
    )

    db.add(payment)

    db.commit()

    db.refresh(payment)

    return payment


def process_webhook(

    db: Session,

    payload: PaymentWebhookPayload

) -> dict:

    order = db.scalar(

        select(Order)

        .where(Order.id == payload.order_id)

        .with_for_update()
    )

    if order is None:

        raise HTTPException(

            status_code=404,

            detail="Order not found"
        )

    existing_event = db.scalar(

        select(PaymentWebhookEvent).where(

            PaymentWebhookEvent.event_id
            == payload.event_id
        )
    )

    if existing_event is not None:

        db.rollback()

        return {

            "message": "Duplicate event ignored"
        }

    payment = db.scalar(

        select(Payment)

        .where(

            Payment.order_id == payload.order_id

        )

        .with_for_update()
    )

    if payment is None:

        raise HTTPException(

            status_code=404,

            detail="Payment not found"
        )

    if payment.amount != payload.amount:

        raise HTTPException(

            status_code=409,

            detail="Payment amount mismatch"
        )

    target_status = (

        "SUCCESS"

        if payload.event_type == "payment.success"

        else "FAILED"
    )

    if (

        payment.status == "SUCCESS"

        and target_status != "SUCCESS"

    ):

        raise HTTPException(

            status_code=409,

            detail="Successful payment cannot be reversed by this event"
        )

    if (

        payment.provider_payment_id is not None

        and payment.provider_payment_id
        != payload.provider_payment_id

    ):

        raise HTTPException(

            status_code=409,

            detail="Provider payment ID mismatch"
        )

    payment.provider_payment_id = (
        payload.provider_payment_id
    )

    payment.status = target_status

    event = PaymentWebhookEvent(

        event_id=payload.event_id,

        event_type=payload.event_type
    )

    db.add(event)

    db.commit()

    return {

        "message": "Webhook processed",

        "payment_status": target_status
    }
def require_successful_payment(
    db: Session,
    order_id: int
) -> Payment:

    payment = db.scalar(
        select(Payment)
        .where(
            Payment.order_id == order_id
        )
        .with_for_update()
    )

    if payment is None or payment.status != "SUCCESS":

        raise HTTPException(
            status_code=409,
            detail="Successful payment required before dispatch"
        )

    return payment