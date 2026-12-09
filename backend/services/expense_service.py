import csv
import io
from datetime import date
from decimal import Decimal
from typing import Iterator, Literal

from pydantic import ValidationError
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

CSV_HEADERS = ["title", "amount", "category", "date", "description"]
REQUIRED_CSV_COLUMNS = {"title", "amount", "category", "date"}
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 1000
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class ExpenseNotFoundError(Exception):
    """Raised when an expense does not exist or belongs to a different user."""


class InvalidDateRangeError(Exception):
    """Raised when start_date is after end_date."""


class CsvImportError(Exception):
    """Raised when an uploaded CSV file cannot be parsed or exceeds limits."""


class CsvValidationError(Exception):
    """Raised when one or more CSV rows fail Pydantic validation."""

    def __init__(self, errors: list[dict]):
        super().__init__("CSV validation failed")
        self.errors = errors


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


def _sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection (`=`, `+`, `-`, `@`, tabs)."""
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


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


def iter_expenses_csv(
    db: Session,
    user_id: int,
    *,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
) -> Iterator[str]:
    """Build a streaming CSV generator for filtered user expenses."""
    filters = _build_expense_filters(
        user_id,
        category=category,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )

    def _generate() -> Iterator[str]:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(CSV_HEADERS)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)

        query = (
            db.query(Expense)
            .filter(*filters)
            .order_by(Expense.date.desc(), Expense.id.desc())
            .yield_per(200)
        )
        for expense in query:
            writer.writerow(
                [
                    _sanitize_csv_cell(expense.title),
                    f"{expense.amount:.2f}",
                    _sanitize_csv_cell(expense.category),
                    expense.date.isoformat(),
                    _sanitize_csv_cell(expense.description),
                ]
            )
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)

    return _generate()


def import_expenses_csv(db: Session, user_id: int, raw_bytes: bytes) -> int:
    """Validate every CSV row and insert all expenses in one atomic transaction."""
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise CsvImportError("CSV file exceeds 2 MB limit")

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvImportError("File must be a UTF-8 encoded CSV") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise CsvImportError("CSV file is empty or missing headers")

    normalized_fields = {name.strip() for name in reader.fieldnames if name}
    missing = sorted(REQUIRED_CSV_COLUMNS - normalized_fields)
    if missing:
        raise CsvImportError(
            f"Missing required CSV columns: {', '.join(missing)}"
        )

    records: list[Expense] = []
    errors: list[dict] = []

    for row_num, raw_row in enumerate(reader, start=2):
        if row_num - 1 > MAX_CSV_ROWS:
            raise CsvImportError(
                f"CSV exceeds maximum of {MAX_CSV_ROWS} rows per import"
            )

        cleaned = {
            (k.strip() if k else k): (v.strip() if isinstance(v, str) else v)
            for k, v in raw_row.items()
        }
        payload = {
            "title": cleaned.get("title") or "",
            "amount": cleaned.get("amount"),
            "category": cleaned.get("category") or "",
            "date": cleaned.get("date"),
            "description": cleaned.get("description") or None,
        }
        try:
            validated = ExpenseCreate.model_validate(payload)
        except ValidationError as exc:
            first_err = exc.errors()[0]
            loc = ".".join(str(part) for part in first_err.get("loc", []))
            msg = first_err.get("msg", "Invalid value")
            errors.append({"row": row_num, "error": f"{loc}: {msg}"})
            continue

        records.append(
            Expense(
                title=validated.title,
                amount=validated.amount,
                category=validated.category,
                date=validated.date,
                description=validated.description,
                user_id=user_id,
            )
        )

    if errors:
        raise CsvValidationError(errors)

    if not records:
        raise CsvImportError("CSV file contains no expense rows")

    db.add_all(records)
    db.commit()
    return len(records)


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
            func.coalesce(func.sum(Expense.amount), Decimal("0.00")).label(
                "total"
            ),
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
