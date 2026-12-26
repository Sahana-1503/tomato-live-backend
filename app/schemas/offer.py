from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class OfferCreate(BaseModel):
    order_id: int = Field(gt=0)

    rider_id: int = Field(gt=0)

    distance_km: float = Field(ge=0)


class OfferResponse(BaseModel):
    id: int
    order_id: int
    rider_id: int

    status: Literal[
        "PENDING",
        "ACCEPTED",
        "REJECTED",
        "EXPIRED"
    ]

    distance_km: float

    created_at: datetime
    expires_at: datetime
    responded_at: datetime | None

    model_config = ConfigDict(from_attributes=True)