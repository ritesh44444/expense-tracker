import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from backend.models import Budget, Expense, RecurringExpense, RefreshToken, User
from backend.schemas import UserCreate, UserLogin

DEMO_USER_EMAIL = "demo@expensetracker.dev"


class EmailAlreadyRegisteredError(Exception):
    """Raised when attempting to register an email that already exists."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials or refresh tokens are invalid/revoked."""


def _issue_token_pair(db: Session, user_id: int) -> dict:
    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=user_id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.refresh_token_expire_days),
        revoked=False,
    )
    db.add(refresh_row)
    db.commit()

    return {
        "access_token": create_access_token(user_id),
        "refresh_token": raw_refresh,
        "token_type": "bearer",
    }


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


def authenticate_user(db: Session, credentials: UserLogin) -> dict:
    """Verify credentials and issue an access + refresh token pair."""
    user = db.query(User).filter(User.email == credentials.email).first()
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise InvalidCredentialsError("Invalid email or password")

    return _issue_token_pair(db, user.id)


def refresh_access_token(db: Session, raw_refresh_token: str) -> dict:
    """Rotate a valid refresh token; revoke all user tokens if reuse is detected."""
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_hash)
        .first()
    )
    if stored is None:
        raise InvalidCredentialsError("Invalid refresh token")

    if stored.revoked:
        # Reuse of a rotated/logged-out token signals possible theft: revoke all active sessions.
        db.query(RefreshToken).filter(
            RefreshToken.user_id == stored.user_id,
            RefreshToken.revoked.is_(False),
        ).update({"revoked": True})
        db.commit()
        raise InvalidCredentialsError("Refresh token revoked")

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= datetime.now(timezone.utc):
        raise InvalidCredentialsError("Refresh token expired")

    stored.revoked = True
    return _issue_token_pair(db, stored.user_id)


def logout_user(db: Session, raw_refresh_token: str) -> None:
    """Revoke the provided refresh token so it can no longer mint access tokens."""
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_hash)
        .first()
    )
    if stored is not None and not stored.revoked:
        stored.revoked = True
        db.commit()


def _seed_demo_data(db: Session, user_id: int) -> None:
    today = date.today()
    month_str = today.strftime("%Y-%m")
    day = lambda d: today.replace(day=min(d, today.day))  # noqa: E731

    sample_expenses = [
        Expense(
            user_id=user_id,
            title="Weekly Groceries",
            amount=Decimal("2450.00"),
            category="Food",
            date=day(2),
            description="Produce, dairy, and pantry staples",
        ),
        Expense(
            user_id=user_id,
            title="Team Biryani Lunch",
            amount=Decimal("1800.00"),
            category="Food",
            date=day(5),
            description="Friday lunch with engineering team",
        ),
        Expense(
            user_id=user_id,
            title="Metro Monthly Pass",
            amount=Decimal("800.00"),
            category="Transport",
            date=day(1),
            description="Commute card recharge",
        ),
        Expense(
            user_id=user_id,
            title="Running Shoes",
            amount=Decimal("3300.00"),
            category="Shopping",
            date=day(4),
            description="Training sneakers",
        ),
        Expense(
            user_id=user_id,
            title="Fiber Internet Bill",
            amount=Decimal("999.00"),
            category="Utilities",
            date=day(3),
            description="Monthly broadband",
        ),
        Expense(
            user_id=user_id,
            title="IMAX Movie Night",
            amount=Decimal("640.00"),
            category="Entertainment",
            date=day(6),
            description="Weekend screening",
        ),
    ]
    sample_budgets = [
        Budget(
            user_id=user_id,
            category="Food",
            month=month_str,
            limit_amount=Decimal("5000.00"),
        ),
        Budget(
            user_id=user_id,
            category="Shopping",
            month=month_str,
            limit_amount=Decimal("3000.00"),
        ),
        Budget(
            user_id=user_id,
            category="Transport",
            month=month_str,
            limit_amount=Decimal("2000.00"),
        ),
    ]
    next_month = (
        date(today.year + 1, 1, 1)
        if today.month == 12
        else date(today.year, today.month + 1, 1)
    )
    sample_recurring = [
        RecurringExpense(
            user_id=user_id,
            title="Fiber Internet Bill",
            amount=Decimal("999.00"),
            category="Utilities",
            frequency="monthly",
            next_run_date=next_month,
            description="Auto-tracked monthly broadband",
        )
    ]

    db.add_all([*sample_expenses, *sample_budgets, *sample_recurring])
    db.commit()


def login_demo_user(db: Session) -> dict:
    """Log into the seeded demo account (creating and populating it on first visit)."""
    user = db.query(User).filter(User.email == DEMO_USER_EMAIL).first()
    if user is None:
        user = User(
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(secrets.token_urlsafe(24)),
        )
        db.add(user)
        try:
            db.commit()
            db.refresh(user)
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.email == DEMO_USER_EMAIL).first()

    has_expenses = (
        db.query(Expense.id).filter(Expense.user_id == user.id).first()
        is not None
    )
    has_budgets = (
        db.query(Budget.id).filter(Budget.user_id == user.id).first()
        is not None
    )
    if not has_expenses and not has_budgets:
        _seed_demo_data(db, user.id)

    return _issue_token_pair(db, user.id)
