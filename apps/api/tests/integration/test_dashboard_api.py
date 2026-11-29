import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.activity import Reminder, ReminderStatus, ReminderTone
from app.models.receivables import Customer, Invoice, InvoiceStatus


def _register(
    client: TestClient, email: str = "sam@example.com", org: str = "Acme Co"
) -> tuple[dict[str, str], uuid.UUID]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org,
            "full_name": "Sam Khan",
            "email": email,
            "password": "longenough1",
        },
    )
    assert response.status_code == 201
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()
    return headers, uuid.UUID(me["organization_id"])


def _customer(db: Session, org_id: uuid.UUID) -> Customer:
    customer = Customer(organization_id=org_id, name="Northbeam Studio")
    db.add(customer)
    db.flush()
    return customer


def _invoice(
    db: Session,
    org_id: uuid.UUID,
    customer: Customer,
    number: str,
    *,
    due_in_days: int,
    amount_cents: int = 100_000,
    currency: str = "USD",
    status: InvoiceStatus = InvoiceStatus.OPEN,
    issue_days_ago: int = 120,
) -> Invoice:
    today = datetime.now(UTC).date()
    invoice = Invoice(
        organization_id=org_id,
        customer_id=customer.id,
        invoice_number=number,
        amount_cents=amount_cents,
        currency=currency,
        issue_date=today - timedelta(days=issue_days_ago),
        due_date=today + timedelta(days=due_in_days),
        status=status,
        paid_at=datetime.now(UTC) if status == InvoiceStatus.PAID else None,
    )
    db.add(invoice)
    db.flush()
    return invoice


def _summary(client: TestClient, headers: dict[str, str], query: str = "") -> dict[str, Any]:
    response = client.get(f"/api/v1/dashboard/summary{query}", headers=headers)
    assert response.status_code == 200
    return response.json()


def _aging(body: dict[str, Any]) -> dict[str, dict[str, int]]:
    return {
        bucket["key"]: {"amount": bucket["amount_cents"], "count": bucket["count"]}
        for bucket in body["aging"]
    }


def test_empty_organization_returns_zeros(client: TestClient) -> None:
    headers, _ = _register(client)

    body = _summary(client, headers)
    assert body["currency"] == "USD"
    assert body["outstanding_cents"] == 0
    assert body["overdue_count"] == 0
    assert body["recovered_cents"] == 0
    assert body["average_days_to_pay"] is None
    assert body["pending_approvals"] == 0
    assert len(body["aging"]) == 4
    assert all(bucket["amount_cents"] == 0 for bucket in body["aging"])
    assert len(body["recovered_daily"]) == 30


def test_aging_splits_unpaid_invoices_by_how_late(
    client: TestClient, db_session: Session
) -> None:
    headers, org_id = _register(client)
    customer = _customer(db_session, org_id)
    _invoice(db_session, org_id, customer, "A", due_in_days=5, amount_cents=100_000)
    _invoice(
        db_session, org_id, customer, "B", due_in_days=-10, amount_cents=200_000,
        status=InvoiceStatus.OVERDUE,
    )
    _invoice(db_session, org_id, customer, "C", due_in_days=-45, amount_cents=300_000)
    _invoice(db_session, org_id, customer, "D", due_in_days=-90, amount_cents=400_000)
    _invoice(
        db_session, org_id, customer, "E", due_in_days=-10, amount_cents=999_999,
        status=InvoiceStatus.PAID,
    )

    body = _summary(client, headers)
    aging = _aging(body)
    assert aging["not_due"]["amount"] == 100_000
    assert aging["late_1_30"]["amount"] == 200_000
    assert aging["late_31_60"]["amount"] == 300_000
    assert aging["late_60_plus"]["amount"] == 400_000
    assert body["outstanding_cents"] == 1_000_000
    assert body["overdue_cents"] == 900_000
    assert body["overdue_count"] == 3


def test_aging_bucket_boundaries(client: TestClient, db_session: Session) -> None:
    headers, org_id = _register(client)
    customer = _customer(db_session, org_id)
    for number, offset in (("N0", 0), ("L30", -30), ("L31", -31), ("L60", -60), ("L61", -61)):
        _invoice(db_session, org_id, customer, number, due_in_days=offset, amount_cents=1_000)

    counts = {key: value["count"] for key, value in _aging(_summary(client, headers)).items()}
    assert counts == {"not_due": 1, "late_1_30": 1, "late_31_60": 2, "late_60_plus": 1}


def test_recovered_cash_and_average_days_to_pay(
    client: TestClient, db_session: Session
) -> None:
    headers, org_id = _register(client)
    customer = _customer(db_session, org_id)
    _invoice(
        db_session, org_id, customer, "LATE", due_in_days=-10, amount_cents=250_000,
        status=InvoiceStatus.PAID, issue_days_ago=40,
    )
    _invoice(
        db_session, org_id, customer, "ONTIME", due_in_days=5, amount_cents=100_000,
        status=InvoiceStatus.PAID, issue_days_ago=20,
    )

    body = _summary(client, headers)
    assert body["recovered_cents"] == 250_000  # only the invoice paid after it was late
    assert body["recovered_count"] == 1
    assert body["average_days_to_pay"] == 30.0
    today = datetime.now(UTC).date().isoformat()
    assert body["recovered_daily"][-1] == {"day": today, "amount_cents": 250_000}
    assert sum(day["amount_cents"] for day in body["recovered_daily"]) == 250_000


def test_summary_is_per_currency(client: TestClient, db_session: Session) -> None:
    headers, org_id = _register(client)
    customer = _customer(db_session, org_id)
    _invoice(db_session, org_id, customer, "USD-1", due_in_days=-10, amount_cents=100_000)
    _invoice(
        db_session, org_id, customer, "EUR-1", due_in_days=-10, amount_cents=500_000,
        currency="EUR",
    )

    assert _summary(client, headers)["outstanding_cents"] == 100_000
    euro = _summary(client, headers, "?currency=eur")
    assert euro["currency"] == "EUR"
    assert euro["outstanding_cents"] == 500_000


def test_summary_is_isolated_and_counts_pending_approvals(
    client: TestClient, db_session: Session
) -> None:
    headers_a, org_a = _register(client, "a@example.com", "Org A")
    headers_b, org_b = _register(client, "b@example.com", "Org B")
    customer_a = _customer(db_session, org_a)
    customer_b = _customer(db_session, org_b)
    invoice_a = _invoice(
        db_session, org_a, customer_a, "INV-1", due_in_days=-10, amount_cents=100_000
    )
    _invoice(db_session, org_b, customer_b, "INV-1", due_in_days=-10, amount_cents=777_000)
    for status in (ReminderStatus.PENDING_APPROVAL, ReminderStatus.DRAFT):
        db_session.add(
            Reminder(
                organization_id=org_a,
                invoice_id=invoice_a.id,
                tone=ReminderTone.FIRM,
                status=status,
                subject="Reminder",
                body="Hello",
            )
        )
    db_session.flush()

    summary_a = _summary(client, headers_a)
    summary_b = _summary(client, headers_b)
    assert summary_a["outstanding_cents"] == 100_000
    assert summary_a["pending_approvals"] == 1
    assert summary_b["outstanding_cents"] == 777_000
    assert summary_b["pending_approvals"] == 0


def test_summary_requires_auth_and_valid_options(client: TestClient) -> None:
    assert client.get("/api/v1/dashboard/summary").status_code == 401

    headers, _ = _register(client)
    assert client.get("/api/v1/dashboard/summary?days=0", headers=headers).status_code == 422
    assert client.get("/api/v1/dashboard/summary?days=91", headers=headers).status_code == 422
    assert client.get("/api/v1/dashboard/summary?currency=US", headers=headers).status_code == 422