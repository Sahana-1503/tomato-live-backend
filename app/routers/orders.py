from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Response,
    status
)

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db

from app.dependencies import require_role

from app.models import Order,Rider, User

from app.schemas.order import (
    OrderCreate,
    OrderResponse
)

from app.services.order_state import (
    PLACED,
    READY,
    ACCEPTED,
    PICKED_UP,
    DELIVERED,
    CANCELLED,
    validate_transition
)


router = APIRouter(
    prefix="/orders",
    tags=["Orders"]
)


def get_existing_order(
    db: Session,
    customer_id: int,
    idempotency_key: str
) -> Order | None:

    statement = select(Order).where(
        Order.customer_id == customer_id,
        Order.idempotency_key == idempotency_key
    )

    return db.scalar(statement)


def is_same_order(
    order: Order,
    data: OrderCreate
) -> bool:

    return (
        order.item_name == data.item_name

        and order.quantity == data.quantity

        and order.delivery_address
        == data.delivery_address

        and order.pickup_latitude
        == data.pickup_latitude

        and order.pickup_longitude
        == data.pickup_longitude
    )


def return_existing_order(
    order: Order,
    data: OrderCreate,
    response: Response
) -> Order:

    if not is_same_order(order, data):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Idempotency key already used "
                "with different order data"
            )
        )

    response.status_code = status.HTTP_200_OK

    return order


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an order"
)
def create_order(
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
        require_role("customer")
    )
):

    existing_order = get_existing_order(
        db=db,
        customer_id=current_user.id,
        idempotency_key=idempotency_key
    )

    if existing_order is not None:

        return return_existing_order(
            order=existing_order,
            data=data,
            response=response
        )

    new_order = Order(

        customer_id=current_user.id,

        item_name=data.item_name,

        quantity=data.quantity,

        delivery_address=data.delivery_address,

        pickup_latitude=data.pickup_latitude,

        pickup_longitude=data.pickup_longitude,

        idempotency_key=idempotency_key,

        status=PLACED
    )

    db.add(new_order)

    try:

        db.commit()

        db.refresh(new_order)

    except IntegrityError as exc:

        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None
        )

        if (
            constraint_name
            != "uq_orders_customer_idempotency"
        ):

            raise

        existing_order = get_existing_order(
            db=db,
            customer_id=current_user.id,
            idempotency_key=idempotency_key
        )

        if existing_order is None:

            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Please retry the order request"
            )

        return return_existing_order(
            order=existing_order,
            data=data,
            response=response
        )

    return new_order


@router.get(
    "",
    response_model=list[OrderResponse],
    summary="List my orders"
)
def list_orders(
    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("customer")
    )
):

    statement = (

        select(Order)

        .where(
            Order.customer_id == current_user.id
        )

        .order_by(Order.id.desc())
    )

    return db.scalars(statement).all()


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Get an order"
)
def get_order(
    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("customer")
    )
):

    statement = select(Order).where(

        Order.id == order_id,

        Order.customer_id == current_user.id
    )

    order = db.scalar(statement)

    if order is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    return order


@router.patch(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    summary="Cancel an order"
)
def cancel_order(
    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("customer")
    )
):

    statement = (

        select(Order)

        .where(
            Order.id == order_id,

            Order.customer_id == current_user.id
        )

        .with_for_update()
    )

    order = db.scalar(statement)

    if order is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    validate_transition(
        order.status,
        CANCELLED
    )

    order.status = CANCELLED

    db.commit()

    db.refresh(order)

    return order


@router.patch(
    "/{order_id}/ready",
    response_model=OrderResponse,
    summary="Mark an order ready for dispatch"
)
def mark_order_ready(
    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("admin")
    )
):

    statement = (

        select(Order)

        .where(
            Order.id == order_id
        )

        .with_for_update()
    )

    order = db.scalar(statement)

    if order is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    if (
        order.pickup_latitude is None

        or order.pickup_longitude is None
    ):

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has no pickup coordinates"
        )

    validate_transition(
        order.status,
        READY
    )

    order.status = READY

    db.commit()

    db.refresh(order)

    return order
def get_locked_rider_order(
    db: Session,
    order_id: int,
    user_id: int
) -> Order:

    rider = db.scalar(

        select(Rider).where(
            Rider.user_id == user_id
        )
    )

    if rider is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rider profile not found"
        )

    order = db.scalar(

        select(Order)
        .where(
            Order.id == order_id,
            Order.rider_id == rider.id
        )
        .with_for_update()
    )

    if order is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned order not found"
        )

    return order
@router.patch(
    "/{order_id}/pickup",
    response_model=OrderResponse,
    summary="Mark assigned order as picked up"
)
def pickup_order(
    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("rider")
    )
):

    order = get_locked_rider_order(
        db,
        order_id,
        current_user.id
    )

    validate_transition(
        order.status,
        PICKED_UP
    )

    order.status = PICKED_UP

    db.commit()

    db.refresh(order)

    return order
@router.patch(
    "/{order_id}/deliver",
    response_model=OrderResponse,
    summary="Mark assigned order as delivered"
)
def deliver_order(
    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("rider")
    )
):

    order = get_locked_rider_order(
        db,
        order_id,
        current_user.id
    )

    validate_transition(
        order.status,
        DELIVERED
    )

    order.status = DELIVERED

    db.commit()

    db.refresh(order)

    return order