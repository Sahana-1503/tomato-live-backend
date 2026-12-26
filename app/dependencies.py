from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import decode_access_token


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db)
) -> User:

    unauthorized_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid, expired or missing authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None:
        raise unauthorized_exception

    try:
        payload = decode_access_token(
            credentials.credentials
        )

        subject = payload.get("sub")

        if not isinstance(subject, str):
            raise unauthorized_exception

        user_id = int(subject)

        if user_id <= 0:
            raise unauthorized_exception

    except (
        jwt.InvalidTokenError,
        ValueError,
        OverflowError
    ):
        raise unauthorized_exception

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if user is None:
        raise unauthorized_exception

    return user


def require_role(role: str) -> Callable:

    def role_checker(
        current_user: User = Depends(get_current_user)
    ) -> User:

        if current_user.role != role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access allowed only for {role}"
            )

        return current_user

    return role_checker