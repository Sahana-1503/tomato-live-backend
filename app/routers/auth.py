from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    get_current_user,
    require_role
)
from app.models import Rider, User

from app.schemas.auth import (
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse
)

from app.security import (
    create_access_token,
    hash_password,
    verify_password
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register_user(
    data: UserRegister,
    db: Session = Depends(get_db)
):

    email = str(data.email).lower()

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    new_user = User(
        email=email,
        password_hash=hash_password(data.password),
        role=data.role
    )

    db.add(new_user)

    try:
        db.flush()

        if data.role == "rider":

            new_rider = Rider(
                user_id=new_user.id
            )

            db.add(new_rider)

        db.commit()

    except IntegrityError:

        db.rollback()

        existing_user = db.query(User).filter(
            User.email == email
        ).first()

        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered"
            )

        raise

    db.refresh(new_user)

    return new_user


@router.post(
    "/login",
    response_model=TokenResponse
)
def login_user(
    data: UserLogin,
    db: Session = Depends(get_db)
):

    email = str(data.email).lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if user is None or not verify_password(
        data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    token = create_access_token(
        user_id=user.id,
        role=user.role
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }


@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):

    return current_user


@router.get("/customer-only")
def customer_endpoint(
    current_user: User = Depends(
        require_role("customer")
    )
):

    return {
        "message": "Customer access granted",
        "user_id": current_user.id
    }


@router.get("/rider-only")
def rider_endpoint(
    current_user: User = Depends(
        require_role("rider")
    )
):

    return {
        "message": "Rider access granted",
        "user_id": current_user.id
    }


@router.get("/admin-only")
def admin_endpoint(
    current_user: User = Depends(
        require_role("admin")
    )
):

    return {
        "message": "Admin access granted",
        "user_id": current_user.id
    }