from fastapi import HTTPException, status


PLACED = "PLACED"
READY = "READY"
ACCEPTED = "ACCEPTED"
PICKED_UP = "PICKED_UP"
DELIVERED = "DELIVERED"
CANCELLED = "CANCELLED"


ALLOWED_TRANSITIONS = {
    PLACED: {
        READY,
        CANCELLED,
    },

    READY: {
        ACCEPTED,
        CANCELLED,
    },

    ACCEPTED: {
        PICKED_UP,
    },

    PICKED_UP: {
        DELIVERED,
    },

    DELIVERED: set(),

    CANCELLED: set(),
}


def validate_transition(
    current_status: str,
    new_status: str
) -> None:

    if current_status not in ALLOWED_TRANSITIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown order status: {current_status}"
        )

    allowed = ALLOWED_TRANSITIONS[current_status]

    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot transition order from "
                f"{current_status} to {new_status}"
            )
        )