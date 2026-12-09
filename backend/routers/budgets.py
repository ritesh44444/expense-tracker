from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.database import get_db
from backend.models import User
from backend.schemas import (
    MONTH_PATTERN,
    BudgetResponse,
    BudgetStatusResponse,
    BudgetUpsert,
)
from backend.services import budget_service
from backend.services.budget_service import BudgetNotFoundError

router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.put("", response_model=BudgetResponse)
def upsert_budget(
    budget: BudgetUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create or update a monthly spending limit for a category."""
    return budget_service.upsert_budget(db, current_user.id, budget)


@router.get("", response_model=BudgetStatusResponse)
def get_budgets(
    month: str | None = Query(default=None, pattern=MONTH_PATTERN),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return monthly budgets paired with actual spending and alert status."""
    target_month = month or date.today().strftime("%Y-%m")
    return budget_service.get_budget_status(db, current_user.id, target_month)


@router.delete("/{budget_id}")
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a budget owned by the authenticated user."""
    try:
        budget_service.delete_budget(db, budget_id, current_user.id)
    except BudgetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {"message": "Budget deleted successfully"}
