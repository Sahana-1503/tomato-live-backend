from pydantic import BaseModel, Field


class NearestRiderRequest(BaseModel):

    pickup_latitude: float = Field(
        ge=-90,
        le=90
    )

    pickup_longitude: float = Field(
        ge=-180,
        le=180
    )


class NearestRiderResponse(BaseModel):

    rider_id: int

    distance_km: float