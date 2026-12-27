from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Response
)

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import get_current_user

from app.models import User

from app.schemas.order import (
    OrderCreate,
    OrderResponse
)

from app.schemas.rider import (
    RiderLocationUpdate,
    RiderResponse
)

from app.schemas.offer import OfferResponse

from app.routers.orders import (
    create_order,
    get_order,
    cancel_order,
    mark_order_ready,
    pickup_order,
    deliver_order
)

from app.routers.riders import (
    get_current_rider,
    update_my_location
)

from app.routers.offer import (
    list_pending_offers,
    accept_order_offer
)


router = APIRouter(
    prefix="/api",
    tags=["Accio API"]
)


class OrderStatusUpdate(BaseModel):

    status: Literal[
        "READY",
        "CANCELLED",
        "PICKED_UP",
        "DELIVERED"
    ]


def verify_rider_identity(
    rider_id: int,
    db: Session,
    current_user: User
):

    rider = get_current_rider(
        db,
        current_user.id
    )

    if rider.id != rider_id:

        raise HTTPException(
            status_code=403,
            detail="You cannot access another rider"
        )

    return rider


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=201
)
def accio_create_order(

    data: OrderCreate,

    response: Response,

    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=100,
            pattern=r"^[A-Za-z0-9._:-]+$"
        )
    ],

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if current_user.role != "customer":

        raise HTTPException(
            status_code=403,
            detail="Customer role required"
        )

    return create_order(
        data=data,
        response=response,
        idempotency_key=idempotency_key,
        db=db,
        current_user=current_user
    )


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse
)
def accio_get_order(

    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if current_user.role != "customer":

        raise HTTPException(
            status_code=403,
            detail="Customer role required"
        )

    return get_order(
        order_id=order_id,
        db=db,
        current_user=current_user
    )


@router.post(
    "/orders/{order_id}/status",
    response_model=OrderResponse
)
def accio_update_order_status(

    order_id: int,

    data: OrderStatusUpdate,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if data.status == "READY":

        if current_user.role != "admin":

            raise HTTPException(
                status_code=403,
                detail="Admin role required"
            )

        return mark_order_ready(
            order_id=order_id,
            db=db,
            current_user=current_user
        )

    if data.status == "CANCELLED":

        if current_user.role != "customer":

            raise HTTPException(
                status_code=403,
                detail="Customer role required"
            )

        return cancel_order(
            order_id=order_id,
            db=db,
            current_user=current_user
        )

    if data.status in (
        "PICKED_UP",
        "DELIVERED"
    ):

        if current_user.role != "rider":

            raise HTTPException(
                status_code=403,
                detail="Rider role required"
            )

        if data.status == "PICKED_UP":

            return pickup_order(
                order_id=order_id,
                db=db,
                current_user=current_user
            )

        return deliver_order(
            order_id=order_id,
            db=db,
            current_user=current_user
        )

    raise HTTPException(
        status_code=400,
        detail="Unsupported order status"
    )


@router.post(
    "/riders/{rider_id}/location",
    response_model=RiderResponse
)
def accio_update_rider_location(

    rider_id: int,

    data: RiderLocationUpdate,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if current_user.role != "rider":

        raise HTTPException(
            status_code=403,
            detail="Rider role required"
        )

    verify_rider_identity(
        rider_id,
        db,
        current_user
    )

    return update_my_location(
        data=data,
        db=db,
        current_user=current_user
    )


@router.get(
    "/riders/{rider_id}/offers",
    response_model=list[OfferResponse]
)
def accio_get_rider_offers(

    rider_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if current_user.role != "rider":

        raise HTTPException(
            status_code=403,
            detail="Rider role required"
        )

    verify_rider_identity(
        rider_id,
        db,
        current_user
    )

    return list_pending_offers(
        db=db,
        current_user=current_user
    )


@router.post(
    "/riders/{rider_id}/offers/{offer_id}/accept",
    response_model=OfferResponse
)
def accio_accept_offer(

    rider_id: int,

    offer_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_user
    )
):

    if current_user.role != "rider":

        raise HTTPException(
            status_code=403,
            detail="Rider role required"
        )

    verify_rider_identity(
        rider_id,
        db,
        current_user
    )

    return accept_order_offer(
        offer_id=offer_id,
        db=db,
        current_user=current_user
    )