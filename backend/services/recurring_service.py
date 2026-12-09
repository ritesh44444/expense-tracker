import calendar
from datetime import date, timedelta

from sqlalchemy.orm import Session

from backend.models import Expense, RecurringExpense
from backend.schemas import RecurringExpenseCreate

MAX_CATCHUP_RUNS_PER_RULE = 24


class RecurringExpenseNotFoundError(Exception):
    """Raised when a recurring expense rule does not exist for the user."""


def advance_schedule_date(current: date, frequency: str) -> date:
    """Advance a recurring schedule date by one week or one clamped calendar month."""
    if frequency == "weekly":
        return current + timedelta(days=7)

    next_year = current.year + (1 if current.month == 12 else 0)
    next_month = 1 if current.month == 12 else current.month + 1
    max_day = calendar.monthrange(next_year, next_month)[1]
    return date(next_year, next_month, min(current.day, max_day))


def create_recurring_expense(
    db: Session,
    user_id: int,
    data: RecurringExpenseCreate,
) -> RecurringExpense:
    """Create a recurring expense schedule owned by the user."""
    rule = RecurringExpense(
        user_id=user_id,
        title=data.title.strip(),
        amount=data.amount,
        category=data.category.strip(),
        frequency=data.frequency,
        next_run_date=data.next_run_date,
        description=data.description,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def list_recurring_expenses(
    db: Session, user_id: int
) -> list[RecurringExpense]:
    """List all active recurring expense rules for the user."""
    return (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.user_id == user_id,
            RecurringExpense.is_active.is_(True),
        )
        .order_by(RecurringExpense.next_run_date.asc(), RecurringExpense.id.asc())
        .all()
    )


def delete_recurring_expense(db: Session, rule_id: int, user_id: int) -> None:
    """Delete a recurring expense rule owned by the user."""
    rule = (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.id == rule_id,
            RecurringExpense.user_id == user_id,
        )
        .first()
    )
    if rule is None:
        raise RecurringExpenseNotFoundError("Recurring expense not found")

    db.delete(rule)
    db.commit()


def process_due_recurring_expenses(
    db: Session,
    user_id: int,
    *,
    as_of_date: date | None = None,
) -> list[Expense]:
    """Generate Expense entries for all active due rules and advance next_run_date."""
    target_date = as_of_date or date.today()
    due_rules = (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.user_id == user_id,
            RecurringExpense.is_active.is_(True),
            RecurringExpense.next_run_date <= target_date,
        )
        .order_by(RecurringExpense.next_run_date.asc(), RecurringExpense.id.asc())
        .all()
    )

    generated: list[Expense] = []
    for rule in due_rules:
        runs = 0
        while (
            rule.next_run_date <= target_date
            and runs < MAX_CATCHUP_RUNS_PER_RULE
        ):
            generated.append(
                Expense(
                    user_id=user_id,
                    title=rule.title,
                    amount=rule.amount,
                    category=rule.category,
                    date=rule.next_run_date,
                    description=rule.description,
                )
            )
            rule.next_run_date = advance_schedule_date(
                rule.next_run_date, rule.frequency
            )
            runs += 1

    if generated:
        db.add_all(generated)
        db.commit()
        for item in generated:
            db.refresh(item)

    return generated
