from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.database import get_db
from backend.models import User
from backend.schemas import (
    RecurringExpenseCreate,
    RecurringExpenseResponse,
    RecurringProcessResponse,
)
from backend.services import recurring_service
from backend.services.recurring_service import RecurringExpenseNotFoundError

router = APIRouter(prefix="/recurring", tags=["recurring"])


@router.post(
    "",
    response_model=RecurringExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_recurring_expense(
    rule: RecurringExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a recurring expense schedule."""
    return recurring_service.create_recurring_expense(db, current_user.id, rule)


@router.get("", response_model=list[RecurringExpenseResponse])
def list_recurring_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List active recurring expense schedules for the authenticated user."""
    return recurring_service.list_recurring_expenses(db, current_user.id)


@router.post("/process", response_model=RecurringProcessResponse)
def process_recurring_expenses(
    as_of_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate expenses for any due recurring rules up to `as_of_date`."""
    expenses = recurring_service.process_due_recurring_expenses(
        db, current_user.id, as_of_date=as_of_date
    )
    return {"generated_count": len(expenses), "expenses": expenses}


@router.delete("/{rule_id}")
def delete_recurring_expense(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a recurring expense rule owned by the authenticated user."""
    try:
        recurring_service.delete_recurring_expense(db, rule_id, current_user.id)
    except RecurringExpenseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {"message": "Recurring expense deleted successfully"}
