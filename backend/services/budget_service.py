from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import Budget, Expense
from backend.schemas import BudgetUpsert


class BudgetNotFoundError(Exception):
    """Raised when a budget does not exist or belongs to another user."""


def _month_date_bounds(month: str) -> tuple[date, date]:
    year, mon = map(int, month.split("-"))
    month_start = date(year, mon, 1)
    next_month_start = (
        date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    )
    return month_start, next_month_start


def upsert_budget(db: Session, user_id: int, data: BudgetUpsert) -> Budget:
    """Create or update a user's monthly spending limit for a category."""
    category = data.category.strip()
    existing = (
        db.query(Budget)
        .filter(
            Budget.user_id == user_id,
            Budget.category == category,
            Budget.month == data.month,
        )
        .first()
    )
    if existing is not None:
        existing.limit_amount = data.limit_amount
        db.commit()
        db.refresh(existing)
        return existing

    budget = Budget(
        user_id=user_id,
        category=category,
        month=data.month,
        limit_amount=data.limit_amount,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget


def get_budget_status(db: Session, user_id: int, month: str) -> dict:
    """Compare each monthly category budget against actual SQL-aggregated spend."""
    month_start, next_month_start = _month_date_bounds(month)

    spent_subq = (
        db.query(
            Expense.category.label("category"),
            func.coalesce(func.sum(Expense.amount), Decimal("0.00")).label(
                "spent"
            ),
        )
        .filter(
            Expense.user_id == user_id,
            Expense.date >= month_start,
            Expense.date < next_month_start,
        )
        .group_by(Expense.category)
        .subquery()
    )

    rows = (
        db.query(
            Budget,
            func.coalesce(spent_subq.c.spent, Decimal("0.00")).label(
                "spent_amount"
            ),
        )
        .outerjoin(spent_subq, Budget.category == spent_subq.c.category)
        .filter(Budget.user_id == user_id, Budget.month == month)
        .order_by(Budget.category.asc())
        .all()
    )

    items = []
    for budget, spent_amount in rows:
        remaining = budget.limit_amount - spent_amount
        percent_used = round(
            float((spent_amount / budget.limit_amount) * 100), 1
        )
        if spent_amount > budget.limit_amount:
            budget_status = "over_budget"
        elif percent_used >= 80.0:
            budget_status = "warning"
        else:
            budget_status = "ok"

        items.append(
            {
                "id": budget.id,
                "category": budget.category,
                "month": budget.month,
                "limit_amount": budget.limit_amount,
                "spent_amount": spent_amount,
                "remaining_amount": remaining,
                "percent_used": percent_used,
                "status": budget_status,
            }
        )

    return {"month": month, "items": items}


def delete_budget(db: Session, budget_id: int, user_id: int) -> None:
    """Delete a budget owned by the given user."""
    budget = (
        db.query(Budget)
        .filter(Budget.id == budget_id, Budget.user_id == user_id)
        .first()
    )
    if budget is None:
        raise BudgetNotFoundError("Budget not found")

    db.delete(budget)
    db.commit()
