from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from typing import Literal


class OrderCreate(BaseModel):

    item_name: str = Field(
        min_length=1,
        max_length=150
    )

    quantity: int = Field(
        ge=1,
        le=100
    )

    delivery_address: str = Field(
        min_length=5,
        max_length=500
    )

    pickup_latitude: float = Field(
        ge=-90,
        le=90
    )

    pickup_longitude: float = Field(
        ge=-180,
        le=180
    )


class OrderResponse(BaseModel):

    id: int

    customer_id: int

    rider_id: int | None

    item_name: str

    quantity: int

    delivery_address: str

    pickup_latitude: float | None

    pickup_longitude: float | None

    idempotency_key: str

    status: str

    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class RiderOrderStatusUpdate(BaseModel):

    status: Literal[
        "PICKED_UP",
        "DELIVERED"
    ]