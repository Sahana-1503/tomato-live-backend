from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class RiderLocationUpdate(BaseModel):

    latitude: float = Field(
        ge=-90,
        le=90
    )

    longitude: float = Field(
        ge=-180,
        le=180
    )


class RiderAvailabilityUpdate(BaseModel):

    is_available: bool


class RiderResponse(BaseModel):

    id: int

    user_id: int

    capacity: int

    is_available: bool

    latitude: float | None

    longitude: float | None

    location_updated_at: datetime | None

    model_config = ConfigDict(
        from_attributes=True
    )