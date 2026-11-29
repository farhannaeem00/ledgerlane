import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.agents.base import record_run
from app.models.activity import AgentName
from app.models.receivables import Invoice, InvoiceStatus

DAYS_CAP = 60  # one point per day late, up to 60 points
HISTORY_POINTS_EACH = 4  # per earlier invoice this customer paid late
HISTORY_CAP = 5
# (minimum amount in cents, points), checked from the highest tier down
AMOUNT_TIERS = ((1_000_000, 20), (500_000, 15), (100_000, 10), (25_000, 5))
MEDIUM_FROM = 25
HIGH_FROM = 50


@dataclass(frozen=True)
class RiskAssessment:
    score: int
    level: str
    factors: dict[str, int]


def calculate_risk(
    days_late: int, amount_cents: int, late_payment_history: int
) -> RiskAssessment:
    """A transparent score from 0 to 100. Every point can be explained to a customer."""
    days_points = min(max(days_late, 0), DAYS_CAP)
    amount_points = next((pts for floor, pts in AMOUNT_TIERS if amount_cents >= floor), 0)
    history_points = min(max(late_payment_history, 0), HISTORY_CAP) * HISTORY_POINTS_EACH

    score = min(100, days_points + amount_points + history_points)
    if score >= HIGH_FROM:
        level = "high"
    elif score >= MEDIUM_FROM:
        level = "medium"
    else:
        level = "low"

    return RiskAssessment(
        score=score,
        level=level,
        factors={"days_late": days_points, "amount": amount_points, "history": history_points},
    )


def run_risk(db: Session, organization_id: uuid.UUID, today: date) -> int:
    """Score every overdue invoice, save the score, and log the reasoning."""
    late_history_rows = db.execute(
        select(Invoice.customer_id, func.count())
        .where(
            Invoice.organization_id == organization_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at.is_not(None),
            cast(Invoice.paid_at, Date) > Invoice.due_date,
        )
        .group_by(Invoice.customer_id)
    )
    late_history = {customer_id: count for customer_id, count in late_history_rows}

    overdue = list(
        db.scalars(
            select(Invoice).where(
                Invoice.organization_id == organization_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
        )
    )

    for invoice in overdue:
        days_late = (today - invoice.due_date).days
        assessment = calculate_risk(
            days_late, invoice.amount_cents, late_history.get(invoice.customer_id, 0)
        )
        invoice.risk_score = assessment.score
        record_run(
            db,
            organization_id=organization_id,
            agent=AgentName.RISK,
            invoice_id=invoice.id,
            summary=(
                f"Scored {invoice.invoice_number}: {assessment.score} of 100, "
                f"{assessment.level} risk"
            ),
            output={
                "score": assessment.score,
                "level": assessment.level,
                "days_late": days_late,
                "factors": assessment.factors,
            },
        )
    db.flush()
    return len(overdue)