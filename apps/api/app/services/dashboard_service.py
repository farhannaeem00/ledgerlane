import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models.activity import Reminder, ReminderStatus
from app.models.receivables import Invoice, InvoiceStatus
from app.schemas.dashboard import AgingBucket, DailyRecovery, DashboardSummary

BUCKET_LABELS = (
    ("not_due", "Not yet due"),
    ("late_1_30", "1 to 30 days late"),
    ("late_31_60", "31 to 60 days late"),
    ("late_60_plus", "Over 60 days late"),
)


def _aging(
    db: Session, organization_id: uuid.UUID, currency: str, today: date
) -> list[AgingBucket]:
    """Unpaid invoices grouped by how late they are, based on due dates."""
    thirty = today - timedelta(days=30)
    sixty = today - timedelta(days=60)
    conditions = {
        "not_due": Invoice.due_date >= today,
        "late_1_30": and_(Invoice.due_date < today, Invoice.due_date >= thirty),
        "late_31_60": and_(Invoice.due_date < thirty, Invoice.due_date >= sixty),
        "late_60_plus": Invoice.due_date < sixty,
    }

    columns = []
    for key, _label in BUCKET_LABELS:
        condition = conditions[key]
        amount = func.sum(case((condition, Invoice.amount_cents), else_=0))
        columns.append(func.coalesce(amount, 0))
        columns.append(func.count(case((condition, 1))))

    row = db.execute(
        select(*columns).where(
            Invoice.organization_id == organization_id,
            Invoice.currency == currency,
            Invoice.status.in_([InvoiceStatus.OPEN, InvoiceStatus.OVERDUE]),
        )
    ).one()

    return [
        AgingBucket(
            key=key,
            label=label,
            amount_cents=int(row[index * 2]),
            count=int(row[index * 2 + 1]),
        )
        for index, (key, label) in enumerate(BUCKET_LABELS)
    ]


def _recovery(
    db: Session, organization_id: uuid.UUID, currency: str, today: date, days: int
) -> tuple[int, int, float | None, list[DailyRecovery]]:
    """Cash recovered in the period, plus the average time customers take to pay."""
    first_day = today - timedelta(days=days - 1)
    window_start = datetime.combine(first_day, time.min, tzinfo=UTC)

    rows = db.execute(
        select(
            Invoice.paid_at, Invoice.issue_date, Invoice.due_date, Invoice.amount_cents
        ).where(
            Invoice.organization_id == organization_id,
            Invoice.currency == currency,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at.is_not(None),
            Invoice.paid_at >= window_start,
        )
    )

    daily = {first_day + timedelta(days=offset): 0 for offset in range(days)}
    recovered_cents = 0
    recovered_count = 0
    days_to_pay: list[int] = []

    for paid_at, issue_date, due_date, amount_cents in rows:
        paid_day = paid_at.astimezone(UTC).date()
        days_to_pay.append((paid_day - issue_date).days)
        if paid_day > due_date and paid_day in daily:  # paid after it became late
            daily[paid_day] += amount_cents
            recovered_cents += amount_cents
            recovered_count += 1

    average = round(sum(days_to_pay) / len(days_to_pay), 1) if days_to_pay else None
    series = [DailyRecovery(day=day, amount_cents=cents) for day, cents in daily.items()]
    return recovered_cents, recovered_count, average, series


def build_summary(
    db: Session,
    organization_id: uuid.UUID,
    *,
    currency: str,
    days: int,
    today: date | None = None,
) -> DashboardSummary:
    today = today or datetime.now(UTC).date()
    currency = currency.upper()

    aging = _aging(db, organization_id, currency, today)
    recovered_cents, recovered_count, average, series = _recovery(
        db, organization_id, currency, today, days
    )
    pending = (
        db.scalar(
            select(func.count())
            .select_from(Reminder)
            .where(
                Reminder.organization_id == organization_id,
                Reminder.status == ReminderStatus.PENDING_APPROVAL,
            )
        )
        or 0
    )

    overdue = [bucket for bucket in aging if bucket.key != "not_due"]
    return DashboardSummary(
        currency=currency,
        days=days,
        outstanding_cents=sum(bucket.amount_cents for bucket in aging),
        overdue_cents=sum(bucket.amount_cents for bucket in overdue),
        overdue_count=sum(bucket.count for bucket in overdue),
        recovered_cents=recovered_cents,
        recovered_count=recovered_count,
        average_days_to_pay=average,
        pending_approvals=pending,
        aging=aging,
        recovered_daily=series,
    )