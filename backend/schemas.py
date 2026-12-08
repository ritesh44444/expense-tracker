from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ExpenseCreate(BaseModel):
    # CHANGED: bounded title so a 10k-char title can't be stored
    title: str = Field(min_length=1, max_length=100)
    # CHANGED: Decimal + gt=0 rejects negative/zero and matches Numeric(10,2)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    # CHANGED: bounded category
    category: str = Field(min_length=1, max_length=50)
    date: date
    # CHANGED: bounded optional description
    description: str | None = Field(default=None, max_length=500)


class ExpenseResponse(BaseModel):
    # CHANGED: modern config style; old inner `class Config` is deprecated
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    # CHANGED: Decimal so money isn't a float on the way out
    amount: Decimal
    category: str
    date: date
    description: str | None
    created_at: datetime


class UserCreate(BaseModel):
    # CHANGED: EmailStr validates the shape of the email
    email: EmailStr
    # CHANGED: min length so "a" isn't a password
    password: str = Field(min_length=8, max_length=128)


# NEW: separate schema for login so registration rules
# (e.g. min_length=8) don't silently apply to login, and so the
# intent of the endpoint is clear.
class UserLogin(BaseModel):
    email: EmailStr
    password: str