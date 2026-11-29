import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agents.base import record_run
from app.agents.drafting import DraftContext, DraftEngine, TemplateDraftEngine, format_amount
from app.models.activity import AgentName, Reminder, ReminderStatus, ReminderTone
from app.models.receivables import Invoice, InvoiceStatus
from app.models.tenancy import Organization

FRIENDLY_UNTIL_DAYS = 14
FIRM_UNTIL_DAYS = 44

# A new draft is not created while one of these already exists for the invoice.
ACTIVE_STATUSES = (
    ReminderStatus.DRAFT,
    ReminderStatus.PENDING_APPROVAL,
    ReminderStatus.APPROVED,
)


def choose_tone(days_late: int) -> ReminderTone:
    if days_late <= FRIENDLY_UNTIL_DAYS:
        return ReminderTone.FRIENDLY
    if days_late <= FIRM_UNTIL_DAYS:
        return ReminderTone.FIRM
    return ReminderTone.FINAL


def run_writer(
    db: Session,
    organization_id: uuid.UUID,
    today: date,
    engine: DraftEngine | None = None,
) -> list[Reminder]:
    """Draft one reminder per overdue invoice that needs one, and log each draft."""
    engine = engine or TemplateDraftEngine()

    overdue = list(
        db.scalars(
            select(Invoice)
            .options(joinedload(Invoice.customer))
            .where(
                Invoice.organization_id == organization_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
            .order_by(Invoice.due_date, Invoice.invoice_number)
        )
    )
    if not overdue:
        return []

    organization_name = (
        db.scalar(select(Organization.name).where(Organization.id == organization_id)) or ""
    )

    blocked: set[uuid.UUID] = set()
    already_sent: set[tuple[uuid.UUID, ReminderTone]] = set()
    existing = db.execute(
        select(Reminder.invoice_id, Reminder.status, Reminder.tone).where(
            Reminder.organization_id == organization_id,
            Reminder.invoice_id.in_([invoice.id for invoice in overdue]),
        )
    )
    for invoice_id, status, tone in existing:
        if status in ACTIVE_STATUSES:
            blocked.add(invoice_id)
        elif status == ReminderStatus.SENT:
            already_sent.add((invoice_id, tone))

    drafted: list[Reminder] = []
    for invoice in overdue:
        days_late = (today - invoice.due_date).days
        tone = choose_tone(days_late)
        if invoice.id in blocked or (invoice.id, tone) in already_sent:
            continue

        draft = engine.draft(
            DraftContext(
                tone=tone,
                customer_name=invoice.customer.name,
                organization_name=organization_name,
                invoice_number=invoice.invoice_number,
                amount_display=format_amount(invoice.amount_cents, invoice.currency),
                due_date=invoice.due_date,
                days_late=days_late,
            )
        )
        reminder = Reminder(
            organization_id=organization_id,
            invoice=invoice,
            tone=tone,
            status=ReminderStatus.DRAFT,
            subject=draft.subject,
            body=draft.body,
        )
        db.add(reminder)
        db.flush()
        record_run(
            db,
            organization_id=organization_id,
            agent=AgentName.WRITER,
            invoice_id=invoice.id,
            reminder_id=reminder.id,
            summary=f"Drafted a {tone.value} reminder for {invoice.invoice_number}",
            output={"tone": tone.value, "days_late": days_late},
        )
        drafted.append(reminder)

    db.flush()
    return drafted