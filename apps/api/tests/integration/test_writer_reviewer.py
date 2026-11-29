from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_pipeline
from app.agents.reviewer import review_draft
from app.agents.writer import choose_tone
from app.models.activity import (
    AgentName,
    AgentRun,
    AgentRunStatus,
    Reminder,
    ReminderStatus,
    ReminderTone,
)
from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.models.tenancy import Organization

GOOD_DRAFT = {
    "subject": "Payment confirmation needed for invoice INV-1",
    "body": "Hi, invoice INV-1 for $4,200.00 is overdue.",
    "invoice_number": "INV-1",
    "amount_display": "$4,200.00",
    "recipient_email": "ap@northbeam.example",
}


def _setup(
    db: Session, email: str | None = "ap@northbeam.example"
) -> tuple[Organization, Customer]:
    org = Organization(name="Acme Co", slug="acme-co")
    db.add(org)
    db.flush()
    customer = Customer(organization_id=org.id, name="Northbeam Studio", email=email)
    db.add(customer)
    db.flush()
    return org, customer


def _invoice(
    db: Session,
    org: Organization,
    customer: Customer,
    *,
    days_late: int,
    status: InvoiceStatus = InvoiceStatus.OPEN,
) -> Invoice:
    today = date.today()
    invoice = Invoice(
        organization_id=org.id,
        customer_id=customer.id,
        invoice_number="INV-1",
        amount_cents=420_000,
        issue_date=today - timedelta(days=days_late + 30),
        due_date=today - timedelta(days=days_late),
        status=status,
    )
    db.add(invoice)
    db.flush()
    return invoice


def _reminders(db: Session) -> list[Reminder]:
    return list(db.scalars(select(Reminder)))


def test_tone_gets_firmer_as_invoices_age() -> None:
    assert choose_tone(1) == ReminderTone.FRIENDLY
    assert choose_tone(14) == ReminderTone.FRIENDLY
    assert choose_tone(15) == ReminderTone.FIRM
    assert choose_tone(44) == ReminderTone.FIRM
    assert choose_tone(45) == ReminderTone.FINAL


def test_writer_drafts_a_reminder_that_passes_review(db_session: Session) -> None:
    org, customer = _setup(db_session)
    _invoice(db_session, org, customer, days_late=34)

    result = run_pipeline(db_session, org.id, today=date.today())

    assert (result.drafted, result.ready_for_approval, result.flagged) == (1, 1, 0)
    reminder = _reminders(db_session)[0]
    assert reminder.tone == ReminderTone.FIRM
    assert reminder.status == ReminderStatus.PENDING_APPROVAL
    assert "INV-1" in reminder.subject
    assert "$4,200.00" in reminder.body
    assert "Northbeam Studio" in reminder.body
    assert "Acme Co" in reminder.body
    assert "34 days overdue" in reminder.body


def test_second_run_does_not_create_duplicate_drafts(db_session: Session) -> None:
    org, customer = _setup(db_session)
    _invoice(db_session, org, customer, days_late=34)

    run_pipeline(db_session, org.id, today=date.today())
    second = run_pipeline(db_session, org.id, today=date.today())

    assert second.drafted == 0
    assert len(_reminders(db_session)) == 1


def test_customer_without_email_is_flagged_for_review(db_session: Session) -> None:
    org, customer = _setup(db_session, email=None)
    _invoice(db_session, org, customer, days_late=34)

    result = run_pipeline(db_session, org.id, today=date.today())

    assert result.ready_for_approval == 0
    assert result.flagged == 1
    assert _reminders(db_session)[0].status == ReminderStatus.DRAFT
    run = db_session.scalar(select(AgentRun).where(AgentRun.agent == AgentName.REVIEWER))
    assert run is not None
    assert run.status == AgentRunStatus.NEEDS_REVIEW
    assert "no email address" in run.summary.lower()


def test_firmer_reminder_follows_a_sent_one(db_session: Session) -> None:
    org, customer = _setup(db_session)
    _invoice(db_session, org, customer, days_late=20)
    today = date.today()

    run_pipeline(db_session, org.id, today=today)
    first = _reminders(db_session)[0]
    assert first.tone == ReminderTone.FIRM
    first.status = ReminderStatus.SENT
    db_session.flush()

    run_pipeline(db_session, org.id, today=today)
    assert len(_reminders(db_session)) == 1  # a firm reminder was already sent

    run_pipeline(db_session, org.id, today=today + timedelta(days=30))  # now 50 days late
    assert {reminder.tone for reminder in _reminders(db_session)} == {
        ReminderTone.FIRM,
        ReminderTone.FINAL,
    }


def test_paid_invoices_get_no_reminder(db_session: Session) -> None:
    org, customer = _setup(db_session)
    _invoice(db_session, org, customer, days_late=30, status=InvoiceStatus.PAID)

    result = run_pipeline(db_session, org.id, today=date.today())

    assert result.drafted == 0
    assert _reminders(db_session) == []


def test_reviewer_catches_bad_drafts() -> None:
    assert review_draft(**GOOD_DRAFT) == []

    
    threat_body = GOOD_DRAFT["body"] + " We will take legal action."
    threat = review_draft(**{**GOOD_DRAFT, "body": threat_body})

    assert any("not allowed" in issue for issue in threat)

    placeholder = review_draft(**{**GOOD_DRAFT, "body": "Hi {name}, INV-1 for $4,200.00."})
    assert any("placeholder" in issue for issue in placeholder)

    wrong_amount = review_draft(**{**GOOD_DRAFT, "body": "Hi, INV-1 for $1.00 is overdue."})
    assert any("amount" in issue for issue in wrong_amount)

    no_number = review_draft(
        **{**GOOD_DRAFT, "subject": "Payment needed", "body": "Please pay $4,200.00."}
    )
    assert any("invoice number" in issue for issue in no_number)

    no_email = review_draft(**{**GOOD_DRAFT, "recipient_email": None})
    assert any("email" in issue for issue in no_email)