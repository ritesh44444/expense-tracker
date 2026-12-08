from datetime import datetime, timedelta, timezone
import os

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User


load_dotenv()

# PasswordHash.recommended() currently picks Argon2.
password_hash = PasswordHash.recommended()

SECRET_KEY = os.getenv("SECRET_KEY")

# Fail loudly at startup if the secret is missing, rather than
# signing tokens with `None` and silently accepting garbage.
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set")

ALGORITHM = "HS256"

# CHANGED: this line used to be duplicated (appeared twice).
# Kept once. `tokenUrl="login"` only affects Swagger's "Authorize"
# button; the frontend sends its own Authorization header.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: int) -> str:
    payload = {
        # `sub` must be a string per JWT spec; get_current_user
        # converts it back with int(...).
        "sub": str(user_id),
        # CHANGED: comment only. 30 minutes is short enough that a
        # stolen token expires quickly, long enough that users don't
        # re-login mid-session.
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        # Covers bad signature, expired token, missing "sub",
        # non-integer "sub". One error message is fine — we don't
        # tell the caller *why* the token failed.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    return user