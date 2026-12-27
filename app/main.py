from fastapi import (
    FastAPI,
    Depends,
    HTTPException
)

from sqlalchemy import text

from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.accio import router as accio_router
from app.routers.auth import (
    router as auth_router
)

from app.routers.orders import (
    router as orders_router
)

from app.routers.riders import (
    router as riders_router
)

from app.routers.rider_orders import (
    router as rider_orders_router
)

from app.routers.dispatch import (
    router as dispatch_router
)

from app.routers.offer import (
    router as offer_router
)

from app.routers.presence import (
    router as presence_router
)

from app.routers.tracking import (
    router as tracking_router
)

from app.routers.payments import (
    router as payments_router
)


app = FastAPI(

    title="Tomato Live Backend",

    version="0.1.0"
)


app.include_router(auth_router)

app.include_router(orders_router)

app.include_router(riders_router)

app.include_router(rider_orders_router)

app.include_router(dispatch_router)

app.include_router(offer_router)

app.include_router(presence_router)

app.include_router(tracking_router)

app.include_router(payments_router)

app.include_router(accio_router)


@app.get("/")

def root():

    return {

        "message": "Tomato Live Backend is running"
    }


@app.get("/health")

def health():

    return {

        "status": "healthy"
    }


@app.get("/health/db")

def database_health(

    db: Session = Depends(get_db)
):

    try:

        db.execute(text("SELECT 1"))

        return {

            "status": "healthy",

            "database": "connected"
        }

    except Exception:

        raise HTTPException(

            status_code=503,

            detail="Database connection failed"
        )