from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas import UserCreate, UserLogin
from backend.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    authenticate_user,
    register_user,
)

router = APIRouter(tags=["auth"])


@router.post("/register")
def register(user: UserCreate, db: Session = Depends(get_db)):
    """Register a new user account."""
    try:
        new_user = register_user(db, user)
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
    }


@router.post("/login")
def login(user: UserLogin, db: Session = Depends(get_db)):
    """Authenticate an existing user and issue a Bearer JWT."""
    try:
        access_token = authenticate_user(db, user)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }
