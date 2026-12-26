import json

from fastapi import (

    APIRouter,

    Depends,

    Header,

    HTTPException,

    Request,

    status
)

from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import require_role

from app.models import User

from app.schemas.payment import (

    PaymentCreate,

    PaymentResponse,

    PaymentWebhookPayload
)

from app.services.payment import (

    create_payment,

    get_order_payment,

    process_webhook
)

from app.services.payment_security import (

    get_webhook_secret,

    verify_signature
)


router = APIRouter(

    prefix="/payments",

    tags=["Payments"]
)


@router.post(

    "/orders/{order_id}",

    response_model=PaymentResponse
)

def initialize_payment(

    order_id: int,

    data: PaymentCreate,

    db: Session = Depends(get_db),

    current_user: User = Depends(

        require_role("customer")
    )

):

    return create_payment(

        db,

        order_id,

        current_user.id,

        data.amount
    )


@router.get(

    "/orders/{order_id}",

    response_model=PaymentResponse
)

def read_payment(

    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(

        require_role("customer")
    )

):

    payment = get_order_payment(

        db,

        order_id,

        current_user.id
    )

    if payment is None:

        raise HTTPException(

            status_code=404,

            detail="Payment not found"
        )

    return payment


@router.post("/webhook")

async def payment_webhook(

    request: Request,

    x_webhook_signature: str = Header(

        alias="X-Webhook-Signature",

        min_length=64,

        max_length=64
    ),

    db: Session = Depends(get_db)

):

    raw_body = await request.body()

    valid = verify_signature(

        raw_body,

        x_webhook_signature,

        get_webhook_secret()
    )

    if not valid:

        raise HTTPException(

            status_code=status.HTTP_401_UNAUTHORIZED,

            detail="Invalid webhook signature"
        )

    try:

        payload = PaymentWebhookPayload.model_validate_json(

            raw_body
        )

    except ValueError:

        raise HTTPException(

            status_code=422,

            detail="Invalid webhook payload"
        )

    return process_webhook(

        db,

        payload
    )