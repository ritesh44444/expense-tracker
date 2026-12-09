from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.security import create_access_token, hash_password, verify_password
from backend.models import User
from backend.schemas import UserCreate, UserLogin


class EmailAlreadyRegisteredError(Exception):
    """Raised when attempting to register an email that already exists."""


class InvalidCredentialsError(Exception):
    """Raised when login email does not exist or password verification fails."""


def register_user(db: Session, user_data: UserCreate) -> User:
    """Create a new user with an Argon2-hashed password."""
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user is not None:
        raise EmailAlreadyRegisteredError("Email already registered")

    new_user = User(
        email=user_data.email,
        password_hash=hash_password(user_data.password),
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError as exc:
        # Handles concurrent signups that pass the SELECT check simultaneously.
        db.rollback()
        raise EmailAlreadyRegisteredError("Email already registered") from exc

    db.refresh(new_user)
    return new_user


def authenticate_user(db: Session, credentials: UserLogin) -> str:
    """Verify credentials and return a signed JWT access token."""
    user = db.query(User).filter(User.email == credentials.email).first()
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise InvalidCredentialsError("Invalid email or password")

    return create_access_token(user.id)
