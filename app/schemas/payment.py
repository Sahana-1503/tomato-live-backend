from datetime import datetime

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field
)


class PaymentCreate(BaseModel):

    amount: float = Field(
        gt=0,
        le=1000000
    )


class PaymentResponse(BaseModel):

    id: int

    order_id: int

    amount: float

    status: str

    provider_payment_id: str | None

    created_at: datetime

    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class PaymentWebhookPayload(BaseModel):

    event_id: str = Field(
        min_length=1,
        max_length=150
    )

    event_type: Literal[
        "payment.success",
        "payment.failed"
    ]

    order_id: int

    provider_payment_id: str = Field(
        min_length=1,
        max_length=150
    )

    amount: float = Field(gt=0)