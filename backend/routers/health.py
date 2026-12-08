from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db

router = APIRouter(tags=["health"])


@router.get("/")
def home():
    """Return a simple welcome payload for root health/discoverability."""
    return {"message": "Welcome to Expense Tracker API!"}


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Verify API liveness and PostgreSQL database connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

    return {"status": "ok", "database": "connected"}
