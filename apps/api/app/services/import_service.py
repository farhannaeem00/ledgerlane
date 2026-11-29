import csv
import io
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.schemas.imports import ImportResult, ImportRowError
from app.schemas.receivables import EMAIL_PATTERN

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_REPORTED_ERRORS = 100
MAX_AMOUNT_CENTS = 10_000_000_000
REQUIRED_COLUMNS = ("customer_name", "invoice_number", "amount", "issue_date", "due_date")

TEMPLATE_CSV = (
    "customer_name,customer_email,invoice_number,amount,currency,issue_date,due_date\n"
    "Northbeam Studio,ap@northbeam.example,INV-1001,4200.00,USD,2026-09-01,2026-10-01\n"
)


class ImportFileError(Exception):
    """The uploaded file cannot be imported at all."""


class ParsedRow(NamedTuple):
    customer_name: str
    customer_email: str | None
    invoice_number: str
    amount_cents: int
    currency: str
    issue_date: date
    due_date: date


def _parse_amount_cents(raw: str) -> int:
    cleaned = raw.replace(",", "").replace("$", "").strip()
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError("amount is not a number") from None
    if not amount.is_finite():
        raise ValueError("amount is not a number")
    if amount <= 0:
        raise ValueError("amount must be greater than zero")
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("amount has more than 2 decimal places")
    if cents > MAX_AMOUNT_CENTS:
        raise ValueError("amount is too large")
    return int(cents)


def _parse_date(raw: str, label: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"{label} must be a date like 2026-10-31") from None


def _parse_row(row: dict[str, str]) -> ParsedRow:
    name = row.get("customer_name", "")
    if not 2 <= len(name) <= 200:
        raise ValueError("customer_name must be 2 to 200 characters")

    email = row.get("customer_email", "").lower() or None
    if email is not None and (len(email) > 320 or not EMAIL_PATTERN.match(email)):
        raise ValueError("customer_email is not a valid email address")

    number = row.get("invoice_number", "")
    if not 1 <= len(number) <= 64:
        raise ValueError("invoice_number must be 1 to 64 characters")

    amount_cents = _parse_amount_cents(row.get("amount", ""))

    currency = (row.get("currency", "") or "USD").upper()
    if len(currency) != 3 or not currency.isalpha():
        raise ValueError("currency must be a 3-letter code")

    issue_date = _parse_date(row.get("issue_date", ""), "issue_date")
    due_date = _parse_date(row.get("due_date", ""), "due_date")
    if due_date < issue_date:
        raise ValueError("due_date cannot be before issue_date")

    return ParsedRow(name, email, number, amount_cents, currency, issue_date, due_date)


def import_invoices_csv(db: Session, org_id: uuid.UUID, content: bytes) -> ImportResult:
    if len(content) > MAX_FILE_BYTES:
        raise ImportFileError("The file is larger than 2 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFileError("The file must be a UTF-8 encoded CSV") from None

    reader = csv.DictReader(io.StringIO(text))
    try:
        fieldnames = reader.fieldnames
        raw_rows = list(reader)
    except csv.Error:
        raise ImportFileError("The file is not a valid CSV") from None
    if not fieldnames:
        raise ImportFileError("The file is empty")

    columns = {name.strip().lower() for name in fieldnames if name}
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    if missing:
        raise ImportFileError("Missing required column(s): " + ", ".join(missing))
    if len(raw_rows) > MAX_ROWS:
        raise ImportFileError(f"The file has more than {MAX_ROWS} rows")

    customers = list(db.scalars(select(Customer).where(Customer.organization_id == org_id)))
    by_email = {customer.email: customer for customer in customers if customer.email}
    by_name = {customer.name.lower(): customer for customer in customers}
    seen_numbers = set(
        db.scalars(select(Invoice.invoice_number).where(Invoice.organization_id == org_id))
    )

    created = 0
    skipped_duplicates = 0
    customers_created = 0
    error_count = 0
    errors: list[ImportRowError] = []

    for line_number, raw in enumerate(raw_rows, start=2):
        row = {key.strip().lower(): (value or "").strip() for key, value in raw.items() if key}
        try:
            parsed = _parse_row(row)
        except ValueError as exc:
            error_count += 1
            if len(errors) < MAX_REPORTED_ERRORS:
                errors.append(ImportRowError(row=line_number, message=str(exc)))
            continue

        if parsed.invoice_number in seen_numbers:
            skipped_duplicates += 1
            continue

        if parsed.customer_email:
            customer = by_email.get(parsed.customer_email)
        else:
            customer = by_name.get(parsed.customer_name.lower())

        if customer is None:
            customer = Customer(
                organization_id=org_id,
                name=parsed.customer_name,
                email=parsed.customer_email,
            )
            db.add(customer)
            customers_created += 1
            by_name[parsed.customer_name.lower()] = customer
            if parsed.customer_email:
                by_email[parsed.customer_email] = customer

        db.add(
            Invoice(
                organization_id=org_id,
                customer=customer,
                invoice_number=parsed.invoice_number,
                amount_cents=parsed.amount_cents,
                currency=parsed.currency,
                issue_date=parsed.issue_date,
                due_date=parsed.due_date,
                status=InvoiceStatus.OPEN,
            )
        )
        seen_numbers.add(parsed.invoice_number)
        created += 1

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ImportFileError(
            "Nothing was imported because of a data conflict. Please try again."
        ) from None

    return ImportResult(
        total_rows=len(raw_rows),
        created=created,
        skipped_duplicates=skipped_duplicates,
        customers_created=customers_created,
        error_count=error_count,
        errors=errors,
    )