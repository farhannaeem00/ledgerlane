import uuid
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.activity import Reminder, ReminderStatus, ReminderTone


class ApprovalRead(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str
    customer_id: uuid.UUID
    customer_name: str
    customer_email: str | None
    amount_cents: int
    currency: str
    due_date: date
    days_late: int
    risk_score: int | None
    tone: ReminderTone
    status: ReminderStatus
    subject: str
    body: str
    approved_at: datetime | None
    sent_at: datetime | None
    created_at: datetime

    @classmethod
    def from_reminder(cls, reminder: Reminder, today: date) -> Self:
        invoice = reminder.invoice
        customer = invoice.customer
        return cls(
            id=reminder.id,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number,
            customer_id=customer.id,
            customer_name=customer.name,
            customer_email=customer.email,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
            due_date=invoice.due_date,
            days_late=max((today - invoice.due_date).days, 0),
            risk_score=invoice.risk_score,
            tone=reminder.tone,
            status=reminder.status,
            subject=reminder.subject,
            body=reminder.body,
            approved_at=reminder.approved_at,
            sent_at=reminder.sent_at,
            created_at=reminder.created_at,
        )


class ApprovalEditResult(ApprovalRead):
    issues: list[str]


class ApprovalSendResult(ApprovalRead):
    outcome: Literal["sent", "failed", "skipped"]
    message: str


class DeliveryResponse(BaseModel):
    sent: int
    failed: int
    skipped: int


class ApprovalPage(BaseModel):
    items: list[ApprovalRead]
    total: int
    limit: int
    offset: int


class ReminderEdit(BaseModel):
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=5000)

    @field_validator("subject", "body")
    @classmethod
    def not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Cannot be empty")
        return value

    @model_validator(mode="after")
    def at_least_one_field(self) -> Self:
        if self.subject is None and self.body is None:
            raise ValueError("Provide a subject or a body")
        return self