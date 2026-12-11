import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.schemas.receivables import CustomerCreate, CustomerUpdate, InvoiceCreate


class ConflictError(Exception):
    """The request clashes with data that already exists."""


class NotFoundError(Exception):
    """The requested record does not exist in this organization."""


# ---------- customers ----------


def list_customers(
    db: Session, org_id: uuid.UUID, search: str | None, limit: int, offset: int
) -> tuple[list[Customer], int]:
    stmt = select(Customer).where(Customer.organization_id == org_id)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            Customer.name.icontains(term, autoescape=True)
            | Customer.email.icontains(term, autoescape=True)
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(db.scalars(stmt.order_by(Customer.name).limit(limit).offset(offset)))
    return items, total


def get_customer(db: Session, org_id: uuid.UUID, customer_id: uuid.UUID) -> Customer | None:
    return db.scalar(
        select(Customer).where(Customer.organization_id == org_id, Customer.id == customer_id)
    )


def create_customer(db: Session, org_id: uuid.UUID, data: CustomerCreate) -> Customer:
    customer = Customer(
        organization_id=org_id, name=data.name, email=data.email, phone=data.phone
    )
    db.add(customer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A customer with this email already exists") from None
    return customer


def update_customer(db: Session, customer: Customer, data: CustomerUpdate) -> Customer:
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "name" and value is None:
            continue
        setattr(customer, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A customer with this email already exists") from None
    return customer


# ---------- invoices ----------


def create_invoice(db: Session, org_id: uuid.UUID, data: InvoiceCreate) -> Invoice:
    customer = get_customer(db, org_id, data.customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")

    invoice = Invoice(
        organization_id=org_id,
        customer=customer,
        invoice_number=data.invoice_number,
        amount_cents=data.amount_cents,
        currency=data.currency,
        issue_date=data.issue_date,
        due_date=data.due_date,
        status=InvoiceStatus.OPEN,
    )
    db.add(invoice)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("An invoice with this number already exists") from None
    return invoice


def get_invoice(db: Session, org_id: uuid.UUID, invoice_id: uuid.UUID) -> Invoice | None:
    return db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.customer))
        .where(Invoice.organization_id == org_id, Invoice.id == invoice_id)
    )


def list_invoices(
    db: Session,
    org_id: uuid.UUID,
    *,
    status: InvoiceStatus | None,
    customer_id: uuid.UUID | None,
    overdue: bool,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Invoice], int]:
    base = select(Invoice).where(Invoice.organization_id == org_id)
    if status is not None:
        base = base.where(Invoice.status == status)
    if customer_id is not None:
        base = base.where(Invoice.customer_id == customer_id)
    if overdue:
        today = datetime.now(UTC).date()
        base = base.where(
            Invoice.status.in_([InvoiceStatus.OPEN, InvoiceStatus.OVERDUE]),
            Invoice.due_date < today,
        )
    if search and search.strip():
        term = search.strip()
        base = base.join(Customer, Customer.id == Invoice.customer_id).where(
            Invoice.invoice_number.icontains(term, autoescape=True)
            | Customer.name.icontains(term, autoescape=True)
        )

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.options(joinedload(Invoice.customer))
            .order_by(Invoice.due_date, Invoice.invoice_number)
            .limit(limit)
            .offset(offset)
        )
    )
    return items, total


def mark_invoice_paid(db: Session, invoice: Invoice) -> Invoice:
    if invoice.status == InvoiceStatus.VOID:
        raise ConflictError("A void invoice cannot be marked as paid")
    if invoice.status != InvoiceStatus.PAID:
        invoice.status = InvoiceStatus.PAID
        invoice.paid_at = datetime.now(UTC)
        db.commit()
    return invoice