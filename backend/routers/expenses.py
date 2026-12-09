from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.database import get_db
from backend.models import User
from backend.schemas import (
    CsvImportResponse,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseSummaryResponse,
    ExpenseUpdate,
    PaginatedExpensesResponse,
)
from backend.services import expense_service
from backend.services.expense_service import (
    CsvImportError,
    CsvValidationError,
    ExpenseNotFoundError,
    InvalidDateRangeError,
)

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("", response_model=PaginatedExpensesResponse)
def get_expenses(
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    sort_by: Literal["date", "amount", "created_at", "title"] = "date",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List filtered, sorted, and paginated expenses for the authenticated user."""
    try:
        return expense_service.list_expenses(
            db,
            current_user.id,
            category=category,
            start_date=start_date,
            end_date=end_date,
            search=search,
            sort_by=sort_by,
            order=order,
            limit=limit,
            offset=offset,
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# Declared before /{expense_id} so FastAPI does not match "summary" as an integer ID.
@router.get("/summary", response_model=ExpenseSummaryResponse)
def get_expense_summary(
    start_date: date | None = None,
    end_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return SQL-aggregated spending totals and per-category breakdown."""
    try:
        return expense_service.get_expense_summary(
            db,
            current_user.id,
            start_date=start_date,
            end_date=end_date,
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# Declared before /{expense_id} so FastAPI does not match "export" as an integer ID.
@router.get("/export")
def export_expenses_csv(
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream filtered expenses as a downloadable CSV file."""
    try:
        csv_stream = expense_service.iter_expenses_csv(
            db,
            current_user.id,
            category=category,
            start_date=start_date,
            end_date=end_date,
            search=search,
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return StreamingResponse(
        csv_stream,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="expenses.csv"'},
    )


@router.post(
    "/import",
    response_model=CsvImportResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_expenses_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Validate and atomically import expenses from an uploaded CSV file."""
    raw_bytes = file.file.read()
    try:
        imported_count = expense_service.import_expenses_csv(
            db, current_user.id, raw_bytes
        )
    except CsvImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except CsvValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": str(exc), "errors": exc.errors},
        ) from exc

    return {"imported_count": imported_count}


@router.get("/{expense_id}", response_model=ExpenseResponse)
def get_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch a single expense owned by the authenticated user."""
    try:
        return expense_service.get_expense(db, expense_id, current_user.id)
    except ExpenseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_expense(
    expense: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new expense for the authenticated user."""
    return expense_service.create_expense(db, current_user.id, expense)


@router.put("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    expense_id: int,
    expense: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace all fields of an existing expense owned by the authenticated user."""
    try:
        return expense_service.update_expense(
            db, expense_id, current_user.id, expense
        )
    except ExpenseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch("/{expense_id}", response_model=ExpenseResponse)
def patch_expense(
    expense_id: int,
    expense: ExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Partially update an existing expense owned by the authenticated user."""
    try:
        return expense_service.patch_expense(
            db, expense_id, current_user.id, expense
        )
    except ExpenseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an expense owned by the authenticated user."""
    try:
        expense_service.delete_expense(db, expense_id, current_user.id)
    except ExpenseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {"message": "Expense deleted successfully"}
