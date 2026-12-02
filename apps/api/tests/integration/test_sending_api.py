import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_email_sender
from app.main import app
from app.services.email_sender import EmailSendError, OutgoingEmail

EMAIL = "ap@northbeam.example"


class RecordingSender:
    """A fake mail server for tests."""

    def __init__(self) -> None:
        self.fail = False
        self.sent: list[OutgoingEmail] = []

    def send(self, email: OutgoingEmail) -> None:
        if self.fail:
            raise EmailSendError("The mail server rejected the email")
        self.sent.append(email)


@pytest.fixture
def sender(client: TestClient) -> RecordingSender:
    fake = RecordingSender()
    app.dependency_overrides[get_email_sender] = lambda: fake
    return fake


def _register(
    client: TestClient, email: str = "sam@example.com", org: str = "Acme Co"
) -> dict[str, str]:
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
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _setup_draft(
    client: TestClient,
    headers: dict[str, str],
    *,
    number: str = "INV-1",
    email: str = EMAIL,
    name: str = "Northbeam Studio",
) -> dict[str, Any]:
    """Create an overdue invoice and run the agents, so a draft reminder exists."""
    customer = client.post(
        "/api/v1/customers", json={"name": name, "email": email}, headers=headers
    ).json()
    today = date.today()
    invoice = client.post(
        "/api/v1/invoices",
        json={
            "customer_id": customer["id"],
            "invoice_number": number,
            "amount_cents": 420000,
            "issue_date": (today - timedelta(days=40)).isoformat(),
            "due_date": (today - timedelta(days=10)).isoformat(),
        },
        headers=headers,
    ).json()
    assert client.post("/api/v1/agents/run", headers=headers).status_code == 200
    return invoice


def _first_pending(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    return client.get("/api/v1/approvals", headers=headers).json()["items"][0]


def _count(client: TestClient, headers: dict[str, str], status: str) -> int:
    return client.get(f"/api/v1/approvals?status={status}", headers=headers).json()["total"]


def test_approve_and_send_delivers_the_email(client: TestClient, sender: RecordingSender) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first_pending(client, headers)

    response = client.post(f"/api/v1/approvals/{reminder['id']}/approve-and-send", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "sent"
    assert body["status"] == "sent"
    assert body["sent_at"] is not None
    assert EMAIL in body["message"]

    assert len(sender.sent) == 1
    assert sender.sent[0].to == EMAIL
    assert sender.sent[0].subject == reminder["subject"]
    assert sender.sent[0].reply_to == "sam@example.com"
    assert _count(client, headers, "pending_approval") == 0


def test_send_works_after_a_separate_approval(client: TestClient, sender: RecordingSender) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first_pending(client, headers)
    url = f"/api/v1/approvals/{reminder['id']}"

    assert client.post(f"{url}/approve", headers=headers).status_code == 200
    response = client.post(f"{url}/send", headers=headers)
    assert response.status_code == 200
    assert response.json()["outcome"] == "sent"
    assert len(sender.sent) == 1


def test_send_requires_an_approved_reminder(client: TestClient, sender: RecordingSender) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first_pending(client, headers)

    response = client.post(f"/api/v1/approvals/{reminder['id']}/send", headers=headers)
    assert response.status_code == 409
    assert sender.sent == []


def test_failed_send_can_be_retried(client: TestClient, sender: RecordingSender) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first_pending(client, headers)
    url = f"/api/v1/approvals/{reminder['id']}"

    sender.fail = True
    failed = client.post(f"{url}/approve-and-send", headers=headers)
    assert failed.status_code == 200
    assert failed.json()["outcome"] == "failed"
    assert failed.json()["status"] == "failed"
    assert _count(client, headers, "failed") == 1

    sender.fail = False
    retried = client.post(f"{url}/retry", headers=headers)
    assert retried.status_code == 200
    assert retried.json()["outcome"] == "sent"
    assert len(sender.sent) == 1
    assert _count(client, headers, "failed") == 0


def test_a_paid_invoice_is_not_sent(client: TestClient, sender: RecordingSender) -> None:
    headers = _register(client)
    invoice = _setup_draft(client, headers)
    reminder = _first_pending(client, headers)
    url = f"/api/v1/approvals/{reminder['id']}"
    assert client.post(f"{url}/approve", headers=headers).status_code == 200
    paid = client.post(f"/api/v1/invoices/{invoice['id']}/mark-paid", headers=headers)
    assert paid.status_code == 200

    response = client.post(f"{url}/send", headers=headers)
    assert response.status_code == 200
    assert response.json()["outcome"] == "skipped"
    assert response.json()["status"] == "skipped"
    assert sender.sent == []


def test_deliver_sends_every_approved_reminder(
    client: TestClient, sender: RecordingSender
) -> None:
    headers = _register(client)
    _setup_draft(client, headers, number="INV-1", email="a@northbeam.example")
    _setup_draft(client, headers, number="INV-2", email="b@lumen.example", name="Lumen Health")
    pending = client.get("/api/v1/approvals", headers=headers).json()["items"]
    assert len(pending) == 2
    for item in pending:
        approved = client.post(f"/api/v1/approvals/{item['id']}/approve", headers=headers)
        assert approved.status_code == 200

    response = client.post("/api/v1/agents/deliver", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"sent": 2, "failed": 0, "skipped": 0}
    assert {email.to for email in sender.sent} == {"a@northbeam.example", "b@lumen.example"}
    assert _count(client, headers, "approved") == 0
    assert _count(client, headers, "sent") == 2


def test_deliver_with_nothing_approved_does_nothing(
    client: TestClient, sender: RecordingSender
) -> None:
    headers = _register(client)

    response = client.post("/api/v1/agents/deliver", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"sent": 0, "failed": 0, "skipped": 0}
    assert sender.sent == []


def test_sending_is_isolated_between_organizations(
    client: TestClient, sender: RecordingSender
) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    _setup_draft(client, headers_a)
    reminder = _first_pending(client, headers_a)
    url = f"/api/v1/approvals/{reminder['id']}"

    assert client.post(f"{url}/approve-and-send", headers=headers_b).status_code == 404
    assert client.post(f"{url}/send", headers=headers_b).status_code == 404
    assert client.post(f"{url}/retry", headers=headers_b).status_code == 404
    assert sender.sent == []


def test_sending_endpoints_require_authentication(client: TestClient) -> None:
    some_id = uuid.uuid4()
    assert client.post(f"/api/v1/approvals/{some_id}/send").status_code == 401
    assert client.post(f"/api/v1/approvals/{some_id}/approve-and-send").status_code == 401
    assert client.post(f"/api/v1/approvals/{some_id}/retry").status_code == 401
    assert client.post("/api/v1/agents/deliver").status_code == 401