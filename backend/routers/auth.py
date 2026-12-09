from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.core.rate_limit import auth_rate_limiter
from backend.database import get_db
from backend.schemas import RefreshRequest, TokenResponse, UserCreate, UserLogin
from backend.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    authenticate_user,
    login_demo_user,
    logout_user,
    refresh_access_token,
    register_user,
)

router = APIRouter(tags=["auth"])


@router.post("/register", dependencies=[Depends(auth_rate_limiter)])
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


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(auth_rate_limiter)],
)
def login(user: UserLogin, db: Session = Depends(get_db)):
    """Authenticate an existing user and issue access + refresh tokens."""
    try:
        return authenticate_user(db, user)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


@router.post(
    "/demo-login",
    response_model=TokenResponse,
    dependencies=[Depends(auth_rate_limiter)],
)
def demo_login(db: Session = Depends(get_db)):
    """One-click login into a pre-seeded demo account for quick exploration."""
    return login_demo_user(db)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(auth_rate_limiter)],
)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    """Rotate a refresh token and return a new access + refresh token pair."""
    try:
        return refresh_access_token(db, payload.refresh_token)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


@router.post("/logout")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    """Revoke the supplied refresh token."""
    logout_user(db, payload.refresh_token)
    return {"message": "Logged out successfully"}
