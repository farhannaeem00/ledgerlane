import re
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.agents.base import record_run
from app.agents.drafting import format_amount
from app.models.activity import AgentName, AgentRunStatus, Reminder, ReminderStatus

MAX_SUBJECT_LENGTH = 150
MAX_BODY_LENGTH = 3000

# Wording that must never appear in a reminder, whatever the tone.
FORBIDDEN_PATTERN = re.compile(
    r"\b(lawyer|attorney|legal action|sue|lawsuit|court|collections agency|"
    r"debt collector|police|arrest|blacklist)\b",
    re.IGNORECASE,
)
PLACEHOLDER_PATTERN = re.compile(r"[{}]")


@dataclass(frozen=True)
class ReviewResult:
    passed: int
    flagged: int


def review_draft(
    *,
    subject: str,
    body: str,
    invoice_number: str,
    amount_display: str,
    recipient_email: str | None,
) -> list[str]:
    """Return a list of problems. An empty list means the draft is safe to approve."""
    issues: list[str] = []
    text = f"{subject}\n{body}"

    if not recipient_email:
        issues.append("The customer has no email address")
    if invoice_number not in text:
        issues.append("The invoice number is missing")
    if amount_display not in body:
        issues.append("The amount is missing or does not match the invoice")
    if PLACEHOLDER_PATTERN.search(text):
        issues.append("Contains an unfilled placeholder")
    forbidden = FORBIDDEN_PATTERN.search(text)
    if forbidden:
        issues.append(f"Contains wording that is not allowed: {forbidden.group(0)}")
    if len(subject) > MAX_SUBJECT_LENGTH or len(body) > MAX_BODY_LENGTH:
        issues.append("The subject or body is too long")
    return issues


def review_reminder(db: Session, organization_id: uuid.UUID, reminder: Reminder) -> list[str]:
    """Review one reminder, log the result, and move it to the right status."""
    invoice = reminder.invoice
    issues = review_draft(
        subject=reminder.subject,
        body=reminder.body,
        invoice_number=invoice.invoice_number,
        amount_display=format_amount(invoice.amount_cents, invoice.currency),
        recipient_email=invoice.customer.email,
    )

    if issues:
        reminder.status = ReminderStatus.DRAFT
        record_run(
            db,
            organization_id=organization_id,
            agent=AgentName.REVIEWER,
            invoice_id=invoice.id,
            reminder_id=reminder.id,
            status=AgentRunStatus.NEEDS_REVIEW,
            summary=f"Flagged the reminder for {invoice.invoice_number}: " + "; ".join(issues),
            output={"issues": issues},
        )
    else:
        reminder.status = ReminderStatus.PENDING_APPROVAL
        record_run(
            db,
            organization_id=organization_id,
            agent=AgentName.REVIEWER,
            invoice_id=invoice.id,
            reminder_id=reminder.id,
            summary=(
                f"Checked the reminder for {invoice.invoice_number}: "
                "passed tone, amount and policy checks"
            ),
            output={"issues": []},
        )
    return issues


def run_reviewer(
    db: Session, organization_id: uuid.UUID, reminders: list[Reminder]
) -> ReviewResult:
    """Check each new draft. Good drafts go to the approvals queue, the rest stay as drafts."""
    passed = 0
    flagged = 0

    for reminder in reminders:
        if review_reminder(db, organization_id, reminder):
            flagged += 1
        else:
            passed += 1

    db.flush()
    return ReviewResult(passed=passed, flagged=flagged)