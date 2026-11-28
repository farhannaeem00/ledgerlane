import re
import uuid
from datetime import date, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.receivables import InvoiceStatus

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean_email(value: str | None) -> str | None:
    if value is None:
        return None
    email = value.strip().lower()
    if not email:
        return None
    if not EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address")
    return email


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return _clean_email(value)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return _clean_email(value)


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    created_at: datetime


class CustomerPage(BaseModel):
    items: list[CustomerRead]
    total: int
    limit: int
    offset: int


class InvoiceCreate(BaseModel):
    customer_id: uuid.UUID
    invoice_number: str = Field(min_length=1, max_length=64)
    amount_cents: int = Field(gt=0, le=10_000_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    issue_date: date
    due_date: date

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        code = value.strip().upper()
        if not code.isalpha():
            raise ValueError("Currency must be a 3-letter code")
        return code

    @model_validator(mode="after")
    def due_date_not_before_issue_date(self) -> Self:
        if self.due_date < self.issue_date:
            raise ValueError("Due date cannot be before the issue date")
        return self


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    customer: CustomerRead
    invoice_number: str
    amount_cents: int
    currency: str
    issue_date: date
    due_date: date
    status: InvoiceStatus
    paid_at: datetime | None
    risk_score: int | None
    created_at: datetime


class InvoicePage(BaseModel):
    items: list[InvoiceRead]
    total: int
    limit: int
    offset: int