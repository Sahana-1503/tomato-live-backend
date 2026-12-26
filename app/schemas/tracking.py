from datetime import datetime

from pydantic import BaseModel


class RiderTrackingResponse(BaseModel):

    rider_id: int

    latitude: float | None

    longitude: float | None

    location_updated_at: datetime | None


class OrderTrackingResponse(BaseModel):

    order_id: int

    status: str

    rider: RiderTrackingResponse | None