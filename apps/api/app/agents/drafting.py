from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.models.activity import ReminderTone


def format_amount(amount_cents: int, currency: str) -> str:
    value = f"{Decimal(amount_cents) / 100:,.2f}"
    return f"${value}" if currency == "USD" else f"{currency} {value}"


def format_date(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def _plural_days(days: int) -> str:
    return f"{days} day" if days == 1 else f"{days} days"


@dataclass(frozen=True)
class DraftContext:
    tone: ReminderTone
    customer_name: str
    organization_name: str
    invoice_number: str
    amount_display: str
    due_date: date
    days_late: int


@dataclass(frozen=True)
class Draft:
    subject: str
    body: str


class DraftEngine(Protocol):
    """Anything that can turn an invoice's details into an email draft."""

    def draft(self, context: DraftContext) -> Draft:
        """Return a subject and body for the reminder."""


_TEMPLATES: dict[ReminderTone, tuple[str, str]] = {
    ReminderTone.FRIENDLY: (
        "A quick note about invoice {number}",
        "Hi {name},\n\n"
        "I hope you are well. Our records show that invoice {number} for {amount}, "
        "due on {due}, is still open.\n\n"
        "Could you let us know when we can expect payment? If it has already been sent, "
        "please reply and we will update our records.\n\n"
        "Thank you,\n{org}",
    ),
    ReminderTone.FIRM: (
        "Payment confirmation needed for invoice {number}",
        "Hi {name},\n\n"
        "Invoice {number} for {amount} was due on {due} and is now {days} overdue.\n\n"
        "Please confirm a payment date by return email this week. If this has already "
        "been paid, reply and we will update our records. If there is a problem with the "
        "invoice, tell us and we will help resolve it.\n\n"
        "Thank you,\n{org}",
    ),
    ReminderTone.FINAL: (
        "Final notice for invoice {number}",
        "Hi {name},\n\n"
        "This is a final reminder that invoice {number} for {amount}, due on {due}, "
        "is now {days} overdue.\n\n"
        "Please arrange payment within 7 days, or reply to let us know about any issue "
        "so we can resolve it together. If you have already paid, please reply with the "
        "payment details and we will update our records.\n\n"
        "Thank you,\n{org}",
    ),
}


class TemplateDraftEngine:
    """Fixed, professional templates. Needs no API key and always gives the same result."""

    def draft(self, context: DraftContext) -> Draft:
        subject_template, body_template = _TEMPLATES[context.tone]
        values = {
            "name": context.customer_name,
            "org": context.organization_name,
            "number": context.invoice_number,
            "amount": context.amount_display,
            "due": format_date(context.due_date),
            "days": _plural_days(context.days_late),
        }
        return Draft(
            subject=subject_template.format(**values),
            body=body_template.format(**values),
        )