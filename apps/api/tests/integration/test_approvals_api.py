import uuid
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient

EMAIL = "ap@northbeam.example"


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
    client: TestClient, headers: dict[str, str], *, email: str | None = EMAIL
) -> dict[str, Any]:
    """Create an overdue invoice and run the agents, so a draft reminder exists."""
    customer_payload: dict[str, Any] = {"name": "Northbeam Studio"}
    if email:
        customer_payload["email"] = email
    customer = client.post("/api/v1/customers", json=customer_payload, headers=headers).json()
    today = date.today()
    invoice = client.post(
        "/api/v1/invoices",
        json={
            "customer_id": customer["id"],
            "invoice_number": "INV-1",
            "amount_cents": 420000,
            "issue_date": (today - timedelta(days=40)).isoformat(),
            "due_date": (today - timedelta(days=10)).isoformat(),
        },
        headers=headers,
    ).json()
    assert client.post("/api/v1/agents/run", headers=headers).status_code == 200
    return invoice


def _first(
    client: TestClient, headers: dict[str, str], status: str = "pending_approval"
) -> dict[str, Any]:
    page = client.get(f"/api/v1/approvals?status={status}", headers=headers).json()
    return page["items"][0]


def _pending_total(client: TestClient, headers: dict[str, str]) -> int:
    return client.get("/api/v1/approvals", headers=headers).json()["total"]


def test_pending_drafts_are_listed_with_invoice_details(client: TestClient) -> None:
    headers = _register(client)
    invoice = _setup_draft(client, headers)

    page = client.get("/api/v1/approvals", headers=headers).json()
    assert page["total"] == 1
    item = page["items"][0]
    assert item["invoice_id"] == invoice["id"]
    assert item["invoice_number"] == "INV-1"
    assert item["customer_name"] == "Northbeam Studio"
    assert item["customer_email"] == EMAIL
    assert item["amount_cents"] == 420000
    assert item["days_late"] == 10
    assert item["risk_score"] == 20
    assert item["tone"] == "friendly"
    assert item["status"] == "pending_approval"
    assert "INV-1" in item["subject"]


def test_flagged_drafts_are_listed_separately(client: TestClient) -> None:
    headers = _register(client)
    _setup_draft(client, headers, email=None)

    assert _pending_total(client, headers) == 0
    flagged = _first(client, headers, status="draft")
    assert flagged["status"] == "draft"
    assert flagged["customer_email"] is None


def test_editing_a_draft_keeps_it_pending_when_it_still_passes(client: TestClient) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first(client, headers)

    response = client.patch(
        f"/api/v1/approvals/{reminder['id']}",
        json={"subject": "Following up on INV-1"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["subject"] == "Following up on INV-1"
    assert body["status"] == "pending_approval"
    assert body["issues"] == []


def test_editing_in_forbidden_wording_sends_it_back_to_draft(client: TestClient) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first(client, headers)

    response = client.patch(
        f"/api/v1/approvals/{reminder['id']}",
        json={"body": reminder["body"] + "\n\nWe may take legal action."},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "draft"
    assert any("not allowed" in issue for issue in body["issues"])
    assert _pending_total(client, headers) == 0


def test_recheck_after_adding_a_missing_email(client: TestClient) -> None:
    headers = _register(client)
    invoice = _setup_draft(client, headers, email=None)
    reminder = _first(client, headers, status="draft")

    still_flagged = client.post(f"/api/v1/approvals/{reminder['id']}/recheck", headers=headers)
    assert still_flagged.json()["status"] == "draft"

    fixed = client.patch(
        f"/api/v1/customers/{invoice['customer_id']}", json={"email": EMAIL}, headers=headers
    )
    assert fixed.status_code == 200

    rechecked = client.post(f"/api/v1/approvals/{reminder['id']}/recheck", headers=headers)
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "pending_approval"
    assert rechecked.json()["issues"] == []


def test_approve_marks_the_reminder_approved(client: TestClient) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first(client, headers)

    response = client.post(f"/api/v1/approvals/{reminder['id']}/approve", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["approved_at"] is not None

    again = client.post(f"/api/v1/approvals/{reminder['id']}/approve", headers=headers)
    assert again.status_code == 409
    assert _pending_total(client, headers) == 0


def test_cannot_approve_when_the_invoice_is_no_longer_overdue(client: TestClient) -> None:
    headers = _register(client)
    invoice = _setup_draft(client, headers)
    reminder = _first(client, headers)
    paid = client.post(f"/api/v1/invoices/{invoice['id']}/mark-paid", headers=headers)
    assert paid.status_code == 200

    response = client.post(f"/api/v1/approvals/{reminder['id']}/approve", headers=headers)
    assert response.status_code == 409
    assert "no longer overdue" in response.json()["detail"]


def test_skip_removes_it_from_the_queue(client: TestClient) -> None:
    headers = _register(client)
    _setup_draft(client, headers)
    reminder = _first(client, headers)

    response = client.post(f"/api/v1/approvals/{reminder['id']}/skip", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "skipped"
    assert _pending_total(client, headers) == 0

    approve = client.post(f"/api/v1/approvals/{reminder['id']}/approve", headers=headers)
    assert approve.status_code == 409


def test_approvals_are_isolated_between_organizations(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    _setup_draft(client, headers_a)
    reminder = _first(client, headers_a)

    assert _pending_total(client, headers_b) == 0
    url = f"/api/v1/approvals/{reminder['id']}"
    assert client.get(url, headers=headers_b).status_code == 404
    assert client.post(f"{url}/approve", headers=headers_b).status_code == 404
    assert client.get(url, headers=headers_a).status_code == 200


def test_approvals_require_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/approvals").status_code == 401
    assert client.post(f"/api/v1/approvals/{uuid.uuid4()}/approve").status_code == 401