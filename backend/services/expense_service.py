from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.models import Expense
from backend.schemas import ExpenseCreate, ExpenseUpdate

SORT_COLUMNS = {
    "date": Expense.date,
    "amount": Expense.amount,
    "created_at": Expense.created_at,
    "title": Expense.title,
}


class ExpenseNotFoundError(Exception):
    """Raised when an expense does not exist or belongs to a different user."""


class InvalidDateRangeError(Exception):
    """Raised when start_date is after end_date."""


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise InvalidDateRangeError("start_date cannot be after end_date")


def _build_expense_filters(
    user_id: int,
    *,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
) -> list:
    _validate_date_range(start_date, end_date)

    filters = [Expense.user_id == user_id]
    if category and category.strip():
        filters.append(Expense.category == category.strip())
    if start_date is not None:
        filters.append(Expense.date >= start_date)
    if end_date is not None:
        filters.append(Expense.date <= end_date)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Expense.title.ilike(pattern),
                Expense.description.ilike(pattern),
            )
        )
    return filters


def _get_user_expense_or_raise(
    db: Session,
    expense_id: int,
    user_id: int,
) -> Expense:
    expense = (
        db.query(Expense)
        .filter(Expense.id == expense_id, Expense.user_id == user_id)
        .first()
    )
    if expense is None:
        raise ExpenseNotFoundError("Expense not found")
    return expense


def list_expenses(
    db: Session,
    user_id: int,
    *,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    sort_by: Literal["date", "amount", "created_at", "title"] = "date",
    order: Literal["asc", "desc"] = "desc",
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """Return filtered, sorted, paginated expenses owned by the given user."""
    filters = _build_expense_filters(
        user_id,
        category=category,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )
    base_query = db.query(Expense).filter(*filters)
    total = base_query.count()

    sort_col = SORT_COLUMNS[sort_by]
    primary_order = sort_col.asc() if order == "asc" else sort_col.desc()
    items = (
        base_query.order_by(primary_order, Expense.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get_expense_summary(
    db: Session,
    user_id: int,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    """Aggregate total spending, current-month spending, and category breakdown in SQL."""
    filters = _build_expense_filters(
        user_id,
        start_date=start_date,
        end_date=end_date,
    )

    total_spending, expense_count = (
        db.query(
            func.coalesce(func.sum(Expense.amount), Decimal("0.00")),
            func.count(Expense.id),
        )
        .filter(*filters)
        .one()
    )

    today = date.today()
    month_start = today.replace(day=1)
    next_month_start = (
        date(today.year + 1, 1, 1)
        if today.month == 12
        else date(today.year, today.month + 1, 1)
    )
    monthly_spending = (
        db.query(func.coalesce(func.sum(Expense.amount), Decimal("0.00")))
        .filter(
            Expense.user_id == user_id,
            Expense.date >= month_start,
            Expense.date < next_month_start,
        )
        .scalar()
    )

    category_rows = (
        db.query(
            Expense.category,
            func.coalesce(func.sum(Expense.amount), Decimal("0.00")).label("total"),
            func.count(Expense.id).label("count"),
        )
        .filter(*filters)
        .group_by(Expense.category)
        .order_by(func.sum(Expense.amount).desc(), Expense.category.asc())
        .all()
    )

    return {
        "total_spending": total_spending,
        "monthly_spending": monthly_spending,
        "expense_count": expense_count,
        "by_category": [
            {
                "category": row.category,
                "total": row.total,
                "count": row.count,
            }
            for row in category_rows
        ],
    }


def get_expense(db: Session, expense_id: int, user_id: int) -> Expense:
    """Return a single expense owned by the given user."""
    return _get_user_expense_or_raise(db, expense_id, user_id)


def create_expense(db: Session, user_id: int, data: ExpenseCreate) -> Expense:
    """Persist a new expense for the given user."""
    new_expense = Expense(
        title=data.title,
        amount=data.amount,
        category=data.category,
        date=data.date,
        description=data.description,
        user_id=user_id,
    )
    db.add(new_expense)
    db.commit()
    db.refresh(new_expense)
    return new_expense


def update_expense(
    db: Session,
    expense_id: int,
    user_id: int,
    data: ExpenseCreate,
) -> Expense:
    """Replace all fields of an existing expense owned by the given user."""
    expense = _get_user_expense_or_raise(db, expense_id, user_id)
    expense.title = data.title
    expense.amount = data.amount
    expense.category = data.category
    expense.date = data.date
    expense.description = data.description
    db.commit()
    db.refresh(expense)
    return expense


def patch_expense(
    db: Session,
    expense_id: int,
    user_id: int,
    data: ExpenseUpdate,
) -> Expense:
    """Update only the fields explicitly provided in the PATCH payload."""
    expense = _get_user_expense_or_raise(db, expense_id, user_id)
    updates = data.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(expense, field, value)

    db.commit()
    db.refresh(expense)
    return expense


def delete_expense(db: Session, expense_id: int, user_id: int) -> None:
    """Delete an existing expense owned by the given user."""
    expense = _get_user_expense_or_raise(db, expense_id, user_id)
    db.delete(expense)
    db.commit()
