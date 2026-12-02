import enum
import logging
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.base import record_run
from app.models.activity import AgentName, AgentRunStatus, Reminder, ReminderStatus
from app.models.receivables import Invoice, InvoiceStatus
from app.models.tenancy import User
from app.services.email_sender import EmailSender, EmailSendError, OutgoingEmail
from app.services.receivables_service import ConflictError

logger = logging.getLogger(__name__)

MAX_PER_RUN = 200


class DeliveryOutcome(enum.StrEnum):
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class DeliveryResult:
    sent: int
    failed: int
    skipped: int


def _reply_to(db: Session, reminder: Reminder) -> str | None:
    """Replies go to the person who approved the reminder."""
    if reminder.approved_by_id is None:
        return None
    user = db.get(User, reminder.approved_by_id)
    return user.email if user else None


def deliver_reminder(db: Session, reminder: Reminder, sender: EmailSender) -> DeliveryOutcome:
    """Send one approved reminder and record what happened. The caller commits."""
    invoice = reminder.invoice
    number = invoice.invoice_number
    common = {
        "organization_id": reminder.organization_id,
        "agent": AgentName.DELIVERY,
        "invoice_id": invoice.id,
        "reminder_id": reminder.id,
    }

    if invoice.status not in (InvoiceStatus.OPEN, InvoiceStatus.OVERDUE):
        reminder.status = ReminderStatus.SKIPPED
        record_run(
            db,
            summary=f"Did not send the reminder for {number}: the invoice is no longer overdue",
            output={"reason": "invoice_not_overdue"},
            **common,
        )
        return DeliveryOutcome.SKIPPED

    recipient = invoice.customer.email
    if not recipient:
        reminder.status = ReminderStatus.FAILED
        record_run(
            db,
            status=AgentRunStatus.FAILED,
            summary=f"Could not send the reminder for {number}: the customer has no email address",
            output={"error": "no_recipient"},
            **common,
        )
        return DeliveryOutcome.FAILED

    started = time.perf_counter()
    try:
        sender.send(
            OutgoingEmail(
                to=recipient,
                subject=reminder.subject,
                body=reminder.body,
                reply_to=_reply_to(db, reminder),
            )
        )
    except EmailSendError as exc:
        logger.warning("Could not send the reminder for %s: %s", number, exc)
        reminder.status = ReminderStatus.FAILED
        record_run(
            db,
            status=AgentRunStatus.FAILED,
            summary=f"Could not send the reminder for {number}: {exc}",
            output={"error": str(exc)},
            **common,
        )
        return DeliveryOutcome.FAILED

    reminder.status = ReminderStatus.SENT
    reminder.sent_at = datetime.now(UTC)
    record_run(
        db,
        summary=f"Sent the {reminder.tone.value} reminder for {number} to {recipient}",
        output={"to": recipient},
        duration_ms=int((time.perf_counter() - started) * 1000),
        **common,
    )
    return DeliveryOutcome.SENT


def send_reminder(db: Session, reminder: Reminder, sender: EmailSender) -> DeliveryOutcome:
    """Send one reminder now. It is locked first so two requests cannot both send it."""
    locked = db.scalar(
        select(Reminder)
        .where(Reminder.id == reminder.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None or locked.status != ReminderStatus.APPROVED:
        raise ConflictError("Only approved reminders can be sent")

    outcome = deliver_reminder(db, locked, sender)
    db.commit()
    return outcome


def _claim_next(db: Session, organization_id: uuid.UUID) -> Reminder | None:
    return db.scalar(
        select(Reminder)
        .options(selectinload(Reminder.invoice).selectinload(Invoice.customer))
        .where(
            Reminder.organization_id == organization_id,
            Reminder.status == ReminderStatus.APPROVED,
        )
        .order_by(Reminder.approved_at, Reminder.id)
        .limit(1)
        .with_for_update(skip_locked=True, of=Reminder)
    )


def run_delivery(db: Session, organization_id: uuid.UUID, sender: EmailSender) -> DeliveryResult:
    """Send every approved reminder, one at a time, saving after each one."""
    counts: Counter[DeliveryOutcome] = Counter()

    for _ in range(MAX_PER_RUN):
        reminder = _claim_next(db, organization_id)
        if reminder is None:
            break
        counts[deliver_reminder(db, reminder, sender)] += 1
        db.commit()  # saved straight away, so a crash can never lead to a second send

    return DeliveryResult(
        sent=counts[DeliveryOutcome.SENT],
        failed=counts[DeliveryOutcome.FAILED],
        skipped=counts[DeliveryOutcome.SKIPPED],
    )