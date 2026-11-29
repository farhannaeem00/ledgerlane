import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_pipeline
from app.agents.risk import calculate_risk
from app.models.activity import AgentName, AgentRun
from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.models.tenancy import Organization


def _org_and_customer(db: Session) -> tuple[Organization, Customer]:
    org = Organization(name="Acme Co", slug=f"acme-{uuid.uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    customer = Customer(organization_id=org.id, name="Northbeam Studio")
    db.add(customer)
    db.flush()
    return org, customer


def _invoice(
    db: Session,
    org: Organization,
    customer: Customer,
    number: str,
    *,
    due_in_days: int,
    status: InvoiceStatus = InvoiceStatus.OPEN,
    paid_at: datetime | None = None,
) -> Invoice:
    today = date.today()
    invoice = Invoice(
        organization_id=org.id,
        customer_id=customer.id,
        invoice_number=number,
        amount_cents=420_000,
        issue_date=today - timedelta(days=60),
        due_date=today + timedelta(days=due_in_days),
        status=status,
        paid_at=paid_at,
    )
    db.add(invoice)
    db.flush()
    return invoice


def _monitor_runs(db: Session) -> int:
    runs = db.scalars(select(AgentRun).where(AgentRun.agent == AgentName.MONITOR))
    return len(list(runs))


def test_risk_score_combines_days_amount_and_history() -> None:
    medium = calculate_risk(days_late=34, amount_cents=420_000, late_payment_history=0)
    assert medium.score == 44
    assert medium.level == "medium"

    high = calculate_risk(days_late=60, amount_cents=1_000_000, late_payment_history=5)
    assert high.score == 100
    assert high.level == "high"

    assert calculate_risk(3, 5_000, 0).level == "low"


def test_risk_score_is_capped_at_100() -> None:
    assert calculate_risk(500, 10**9, 50).score == 100


def test_monitor_flags_only_past_due_open_invoices(db_session: Session) -> None:
    org, customer = _org_and_customer(db_session)
    past_due = _invoice(db_session, org, customer, "INV-1", due_in_days=-10)
    not_due = _invoice(db_session, org, customer, "INV-2", due_in_days=10)

    result = run_pipeline(db_session, org.id, today=date.today())

    assert result.newly_overdue == 1
    assert past_due.status == InvoiceStatus.OVERDUE
    assert not_due.status == InvoiceStatus.OPEN


def test_pipeline_scores_overdue_invoices(db_session: Session) -> None:
    org, customer = _org_and_customer(db_session)
    invoice = _invoice(db_session, org, customer, "INV-1", due_in_days=-10)

    result = run_pipeline(db_session, org.id, today=date.today())

    assert result.scored == 1
    assert invoice.risk_score == 20  # 10 days late + 10 points for the amount


def test_late_payment_history_raises_the_score(db_session: Session) -> None:
    org, customer = _org_and_customer(db_session)
    _invoice(
        db_session,
        org,
        customer,
        "OLD-1",
        due_in_days=-30,
        status=InvoiceStatus.PAID,
        paid_at=datetime.now(UTC),
    )
    invoice = _invoice(db_session, org, customer, "INV-1", due_in_days=-10)

    run_pipeline(db_session, org.id, today=date.today())

    assert invoice.risk_score == 24  # 20 as before, plus 4 for one earlier late payment


def test_pipeline_is_safe_to_run_twice(db_session: Session) -> None:
    org, customer = _org_and_customer(db_session)
    _invoice(db_session, org, customer, "INV-1", due_in_days=-10)

    first = run_pipeline(db_session, org.id, today=date.today())
    second = run_pipeline(db_session, org.id, today=date.today())

    assert first.newly_overdue == 1
    assert second.newly_overdue == 0
    assert _monitor_runs(db_session) == 1


def test_pipeline_only_touches_its_own_organization(db_session: Session) -> None:
    org_a, customer_a = _org_and_customer(db_session)
    org_b, customer_b = _org_and_customer(db_session)
    _invoice(db_session, org_a, customer_a, "INV-1", due_in_days=-10)
    invoice_b = _invoice(db_session, org_b, customer_b, "INV-1", due_in_days=-10)

    run_pipeline(db_session, org_a.id, today=date.today())

    assert invoice_b.status == InvoiceStatus.OPEN
    assert invoice_b.risk_score is None