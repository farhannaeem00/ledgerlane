import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.agents.drafting import format_amount
from app.agents.reviewer import review_draft, review_reminder
from app.models.activity import Reminder, ReminderStatus
from app.models.receivables import Invoice, InvoiceStatus
from app.schemas.approvals import ReminderEdit
from app.services.receivables_service import ConflictError

EDITABLE_STATUSES = (ReminderStatus.DRAFT, ReminderStatus.PENDING_APPROVAL)


def get_reminder(db: Session, org_id: uuid.UUID, reminder_id: uuid.UUID) -> Reminder | None:
    return db.scalar(
        select(Reminder)
        .options(joinedload(Reminder.invoice).joinedload(Invoice.customer))
        .where(Reminder.organization_id == org_id, Reminder.id == reminder_id)
    )


def list_reminders(
    db: Session, org_id: uuid.UUID, status: ReminderStatus, limit: int, offset: int
) -> tuple[list[Reminder], int]:
    """Highest-risk invoices first, so the most urgent drafts are at the top."""
    base = (
        select(Reminder)
        .join(Invoice, Reminder.invoice_id == Invoice.id)
        .where(Reminder.organization_id == org_id, Reminder.status == status)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.options(joinedload(Reminder.invoice).joinedload(Invoice.customer))
            .order_by(Invoice.risk_score.desc().nulls_last(), Reminder.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return items, total


def _require_editable(reminder: Reminder) -> None:
    if reminder.status not in EDITABLE_STATUSES:
        raise ConflictError("Only drafts and reminders waiting for approval can be changed")


def edit_reminder(db: Session, reminder: Reminder, data: ReminderEdit) -> list[str]:
    """Save the edit, then let the Reviewer check it again."""
    _require_editable(reminder)
    if data.subject is not None:
        reminder.subject = data.subject
    if data.body is not None:
        reminder.body = data.body
    issues = review_reminder(db, reminder.organization_id, reminder)
    db.commit()
    return issues


def recheck_reminder(db: Session, reminder: Reminder) -> list[str]:
    """Run the review again, for example after the customer's email address was added."""
    _require_editable(reminder)
    issues = review_reminder(db, reminder.organization_id, reminder)
    db.commit()
    return issues


def approve_reminder(db: Session, reminder: Reminder, user_id: uuid.UUID) -> Reminder:
    if reminder.status != ReminderStatus.PENDING_APPROVAL:
        raise ConflictError("Only reminders waiting for approval can be approved")

    invoice = reminder.invoice
    if invoice.status not in (InvoiceStatus.OPEN, InvoiceStatus.OVERDUE):
        raise ConflictError("This invoice is no longer overdue")

    issues = review_draft(
        subject=reminder.subject,
        body=reminder.body,
        invoice_number=invoice.invoice_number,
        amount_display=format_amount(invoice.amount_cents, invoice.currency),
        recipient_email=invoice.customer.email,
    )
    if issues:
        reminder.status = ReminderStatus.DRAFT
        db.commit()
        raise ConflictError("The draft no longer passes review: " + "; ".join(issues))

    reminder.status = ReminderStatus.APPROVED
    reminder.approved_by_id = user_id
    reminder.approved_at = datetime.now(UTC)
    db.commit()
    return reminder


def skip_reminder(db: Session, reminder: Reminder) -> Reminder:
    _require_editable(reminder)
    reminder.status = ReminderStatus.SKIPPED
    db.commit()
    return reminder


def retry_reminder(db: Session, reminder: Reminder) -> Reminder:
    """Put a failed reminder back in the sending queue. It was already approved once."""
    if reminder.status != ReminderStatus.FAILED:
        raise ConflictError("Only failed reminders can be retried")
    if reminder.invoice.status not in (InvoiceStatus.OPEN, InvoiceStatus.OVERDUE):
        raise ConflictError("This invoice is no longer overdue")

    reminder.status = ReminderStatus.APPROVED
    db.commit()
    return reminder