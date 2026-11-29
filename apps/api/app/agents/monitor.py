import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.base import record_run
from app.models.activity import AgentName
from app.models.receivables import Invoice, InvoiceStatus


@dataclass(frozen=True)
class MonitorResult:
    newly_overdue: int
    total_overdue: int


def run_monitor(db: Session, organization_id: uuid.UUID, today: date) -> MonitorResult:
    """Mark open invoices whose due date has passed as overdue, and log each change."""
    newly_overdue = list(
        db.scalars(
            select(Invoice).where(
                Invoice.organization_id == organization_id,
                Invoice.status == InvoiceStatus.OPEN,
                Invoice.due_date < today,
            )
        )
    )

    for invoice in newly_overdue:
        days_late = (today - invoice.due_date).days
        invoice.status = InvoiceStatus.OVERDUE
        record_run(
            db,
            organization_id=organization_id,
            agent=AgentName.MONITOR,
            invoice_id=invoice.id,
            summary=f"Found overdue invoice {invoice.invoice_number}, {days_late} days late",
            output={"days_late": days_late},
        )
    db.flush()

    total_overdue = (
        db.scalar(
            select(func.count())
            .select_from(Invoice)
            .where(
                Invoice.organization_id == organization_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
        )
        or 0
    )
    return MonitorResult(newly_overdue=len(newly_overdue), total_overdue=total_overdue)