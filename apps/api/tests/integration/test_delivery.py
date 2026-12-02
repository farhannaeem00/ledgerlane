import smtplib
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.delivery import DeliveryOutcome, run_delivery, send_reminder
from app.agents.orchestrator import run_pipeline
from app.core.config import Settings
from app.models.activity import AgentName, AgentRun, AgentRunStatus, Reminder, ReminderStatus
from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.models.tenancy import Organization, User
from app.services.email_sender import (
    ConsoleEmailSender,
    EmailSendError,
    OutgoingEmail,
    build_email_sender,
)
from app.services.receivables_service import ConflictError

EMAIL = "ap@northbeam.example"


class RecordingSender:
    """A fake mail server for tests."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[OutgoingEmail] = []

    def send(self, email: OutgoingEmail) -> None:
        if self.fail:
            raise EmailSendError("The mail server rejected the email")
        self.sent.append(email)


def _setup(db: Session) -> tuple[Organization, Customer]:
    org = Organization(name="Acme Co", slug=f"acme-{uuid.uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    customer = Customer(organization_id=org.id, name="Northbeam Studio", email=EMAIL)
    db.add(customer)
    db.flush()
    return org, customer


def _approved(db: Session, org: Organization, customer: Customer) -> Reminder:
    """An overdue invoice whose reminder has been drafted, reviewed and approved."""
    today = date.today()
    invoice = Invoice(
        organization_id=org.id,
        customer_id=customer.id,
        invoice_number="INV-1",
        amount_cents=420_000,
        issue_date=today - timedelta(days=40),
        due_date=today - timedelta(days=10),
        status=InvoiceStatus.OPEN,
    )
    db.add(invoice)
    db.flush()
    run_pipeline(db, org.id, today=today)

    reminder = db.scalar(select(Reminder).where(Reminder.invoice_id == invoice.id))
    assert reminder is not None
    reminder.status = ReminderStatus.APPROVED
    db.flush()
    return reminder


def _delivery_run(db: Session) -> AgentRun:
    run = db.scalar(select(AgentRun).where(AgentRun.agent == AgentName.DELIVERY))
    assert run is not None
    return run


# ---------- the Delivery agent ----------


def test_approved_reminder_is_sent(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    sender = RecordingSender()

    result = run_delivery(db_session, org.id, sender)

    assert (result.sent, result.failed, result.skipped) == (1, 0, 0)
    assert reminder.status == ReminderStatus.SENT
    assert reminder.sent_at is not None
    assert len(sender.sent) == 1
    assert sender.sent[0].to == EMAIL
    assert sender.sent[0].subject == reminder.subject
    assert _delivery_run(db_session).status == AgentRunStatus.SUCCESS


def test_pending_reminders_are_not_sent(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    reminder.status = ReminderStatus.PENDING_APPROVAL
    db_session.flush()
    sender = RecordingSender()

    result = run_delivery(db_session, org.id, sender)

    assert result.sent == 0
    assert sender.sent == []
    assert reminder.status == ReminderStatus.PENDING_APPROVAL


def test_second_run_does_not_send_again(db_session: Session) -> None:
    org, customer = _setup(db_session)
    _approved(db_session, org, customer)
    sender = RecordingSender()

    run_delivery(db_session, org.id, sender)
    second = run_delivery(db_session, org.id, sender)

    assert second.sent == 0
    assert len(sender.sent) == 1


def test_failed_send_is_recorded(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)

    result = run_delivery(db_session, org.id, RecordingSender(fail=True))

    assert (result.sent, result.failed) == (0, 1)
    assert reminder.status == ReminderStatus.FAILED
    assert reminder.sent_at is None
    run = _delivery_run(db_session)
    assert run.status == AgentRunStatus.FAILED
    assert "mail server" in run.summary


def test_paid_invoice_is_skipped(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    reminder.invoice.status = InvoiceStatus.PAID
    db_session.flush()
    sender = RecordingSender()

    result = run_delivery(db_session, org.id, sender)

    assert (result.sent, result.skipped) == (0, 1)
    assert sender.sent == []
    assert reminder.status == ReminderStatus.SKIPPED
    assert "no longer overdue" in _delivery_run(db_session).summary


def test_reply_to_is_the_person_who_approved(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    user = User(organization_id=org.id, email="sam@acme.example", full_name="Sam Khan")
    db_session.add(user)
    db_session.flush()
    reminder.approved_by_id = user.id
    sender = RecordingSender()

    run_delivery(db_session, org.id, sender)

    assert sender.sent[0].reply_to == "sam@acme.example"


def test_send_reminder_sends_one_approved_reminder(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    sender = RecordingSender()

    outcome = send_reminder(db_session, reminder, sender)

    assert outcome == DeliveryOutcome.SENT
    assert reminder.status == ReminderStatus.SENT
    assert len(sender.sent) == 1


def test_send_reminder_requires_approved_status(db_session: Session) -> None:
    org, customer = _setup(db_session)
    reminder = _approved(db_session, org, customer)
    reminder.status = ReminderStatus.PENDING_APPROVAL
    db_session.flush()
    sender = RecordingSender()

    with pytest.raises(ConflictError):
        send_reminder(db_session, reminder, sender)
    assert sender.sent == []


def test_delivery_only_touches_its_own_organization(db_session: Session) -> None:
    org_a, customer_a = _setup(db_session)
    org_b, customer_b = _setup(db_session)
    reminder_a = _approved(db_session, org_a, customer_a)
    reminder_b = _approved(db_session, org_b, customer_b)
    sender = RecordingSender()

    run_delivery(db_session, org_a.id, sender)

    assert reminder_a.status == ReminderStatus.SENT
    assert reminder_b.status == ReminderStatus.APPROVED
    assert len(sender.sent) == 1


# ---------- the email senders ----------


class FakeSMTP:
    """Stands in for smtplib.SMTP so no real connection is made."""

    instances: list["FakeSMTP"] = []
    fail_on_send = False

    def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
        self.host = host
        self.port = port
        self.calls: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def starttls(self, context: object = None) -> None:
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.calls.append(("login", username, password))

    def send_message(self, message: Any) -> None:
        if FakeSMTP.fail_on_send:
            raise smtplib.SMTPException("authentication failed for secret")
        self.calls.append(
            ("send", message["From"], message["To"], message["Subject"], message["Reply-To"])
        )


def _smtp_sender() -> Any:
    return build_email_sender(
        Settings(
            email_backend="smtp",
            smtp_host="mail.example.com",
            smtp_username="user",
            smtp_password=SecretStr("secret"),
            email_from="Acme <billing@acme.example>",
        )
    )


def test_console_sender_accepts_a_normal_email(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO"):
        ConsoleEmailSender().send(OutgoingEmail(to=EMAIL, subject="Hello", body="Body"))
    assert EMAIL in caplog.text


def test_header_injection_is_rejected() -> None:
    attack = OutgoingEmail(to=EMAIL, subject="Hi\nBcc: someone@else.example", body="x")
    with pytest.raises(EmailSendError):
        ConsoleEmailSender().send(attack)


def test_default_backend_is_console() -> None:
    assert isinstance(build_email_sender(Settings(email_backend="console")), ConsoleEmailSender)


def test_smtp_backend_needs_a_host() -> None:
    with pytest.raises(ValidationError):
        Settings(email_backend="smtp", smtp_host="")


def test_smtp_sender_uses_tls_login_and_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSMTP.instances.clear()
    FakeSMTP.fail_on_send = False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    _smtp_sender().send(
        OutgoingEmail(to=EMAIL, subject="Hello", body="Body", reply_to="sam@acme.example")
    )

    smtp = FakeSMTP.instances[0]
    assert smtp.host == "mail.example.com"
    assert smtp.calls == [
        "starttls",
        ("login", "user", "secret"),
        ("send", "Acme <billing@acme.example>", EMAIL, "Hello", "sam@acme.example"),
    ]


def test_smtp_failure_becomes_a_safe_send_error(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSMTP.instances.clear()
    FakeSMTP.fail_on_send = True
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    try:
        with pytest.raises(EmailSendError) as error:
            _smtp_sender().send(OutgoingEmail(to=EMAIL, subject="Hello", body="Body"))
    finally:
        FakeSMTP.fail_on_send = False

    assert "SMTPException" in str(error.value)
    assert "secret" not in str(error.value)