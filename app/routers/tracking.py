import asyncio

import json

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status
)

from fastapi.responses import StreamingResponse

from sqlalchemy.orm import Session

from app.database import (
    SessionLocal,
    get_db
)

from app.dependencies import require_role

from app.models import User

from app.services.tracking import (
    get_order_tracking
)


router = APIRouter(

    prefix="/tracking",

    tags=["Tracking"]
)


TERMINAL_STATUSES = (

    "DELIVERED",

    "CANCELLED"
)


POLL_INTERVAL_SECONDS = 2

KEEP_ALIVE_SECONDS = 15


def format_sse(
    event: str,
    data: str
) -> str:

    return (

        f"event: {event}\n"

        f"data: {data}\n\n"
    )


@router.get("/{order_id}")

def get_tracking_snapshot(

    order_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("customer")
    )
):

    tracking = get_order_tracking(

        db,

        order_id,

        current_user.id
    )

    if tracking is None:

        raise HTTPException(

            status_code=status.HTTP_404_NOT_FOUND,

            detail="Order not found"
        )

    return tracking


@router.get("/{order_id}/stream")

async def stream_order_tracking(

    order_id: int,

    request: Request,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_role("customer")
    )
):

    customer_id = current_user.id

    initial_tracking = get_order_tracking(

        db,

        order_id,

        customer_id
    )

    if initial_tracking is None:

        raise HTTPException(

            status_code=status.HTTP_404_NOT_FOUND,

            detail="Order not found"
        )

    async def event_generator():

        previous_payload = None

        elapsed_seconds = 0

        while True:

            if await request.is_disconnected():

                break

            with SessionLocal() as stream_db:

                tracking = get_order_tracking(

                    stream_db,

                    order_id,

                    customer_id
                )

            if tracking is None:

                yield format_sse(

                    "error",

                    json.dumps({

                        "message": "Order no longer available"

                    })
                )

                break

            payload = tracking.model_dump_json()

            if payload != previous_payload:

                yield format_sse(

                    "tracking",

                    payload
                )

                previous_payload = payload

                elapsed_seconds = 0

            elif elapsed_seconds >= KEEP_ALIVE_SECONDS:

                yield ": keep-alive\n\n"

                elapsed_seconds = 0

            if tracking.status in TERMINAL_STATUSES:

                yield format_sse(

                    "complete",

                    json.dumps({

                        "status": tracking.status

                    })
                )

                break

            await asyncio.sleep(

                POLL_INTERVAL_SECONDS
            )

            elapsed_seconds += POLL_INTERVAL_SECONDS

    return StreamingResponse(

        event_generator(),

        media_type="text/event-stream",

        headers={

            "Cache-Control": "no-cache",

            "X-Accel-Buffering": "no"
        }
    )