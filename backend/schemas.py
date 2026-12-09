from datetime import date as DateType
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


class ExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    category: str = Field(min_length=1, max_length=50)
    date: DateType
    description: str | None = Field(default=None, max_length=500)


class ExpenseUpdate(BaseModel):
    """Partial update payload for PATCH /expenses/{expense_id}."""

    title: str | None = Field(default=None, min_length=1, max_length=100)
    amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    category: str | None = Field(default=None, min_length=1, max_length=50)
    date: DateType | None = None
    description: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reject_explicit_nulls_for_required_fields(self):
        for field_name in ("title", "amount", "category", "date"):
            if (
                field_name in self.model_fields_set
                and getattr(self, field_name) is None
            ):
                raise ValueError(f"{field_name} cannot be null")
        return self


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    amount: Decimal
    category: str
    date: DateType
    description: str | None
    created_at: datetime


class PaginatedExpensesResponse(BaseModel):
    items: list[ExpenseResponse]
    total: int
    limit: int
    offset: int


class CategorySummary(BaseModel):
    category: str
    total: Decimal
    count: int


class ExpenseSummaryResponse(BaseModel):
    total_spending: Decimal
    monthly_spending: Decimal
    expense_count: int
    by_category: list[CategorySummary]


class BudgetUpsert(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    month: str = Field(pattern=MONTH_PATTERN)
    limit_amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class BudgetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str
    month: str
    limit_amount: Decimal
    created_at: datetime


class BudgetStatusItem(BaseModel):
    id: int
    category: str
    month: str
    limit_amount: Decimal
    spent_amount: Decimal
    remaining_amount: Decimal
    percent_used: float
    status: Literal["ok", "warning", "over_budget"]


class BudgetStatusResponse(BaseModel):
    month: str
    items: list[BudgetStatusItem]


class RecurringExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    category: str = Field(min_length=1, max_length=50)
    frequency: Literal["weekly", "monthly"]
    next_run_date: DateType
    description: str | None = Field(default=None, max_length=500)


class RecurringExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    amount: Decimal
    category: str
    frequency: str
    next_run_date: DateType
    description: str | None
    is_active: bool
    created_at: datetime


class RecurringProcessResponse(BaseModel):
    generated_count: int
    expenses: list[ExpenseResponse]


class CsvImportResponse(BaseModel):
    imported_count: int


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


# Separate schema from UserCreate so registration rules (e.g. min_length=8)
# do not silently apply at login.
class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)
