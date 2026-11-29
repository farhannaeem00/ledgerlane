from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient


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


def _overdue_invoice(
    client: TestClient, headers: dict[str, str], number: str = "INV-1"
) -> dict[str, Any]:
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Northbeam Studio", "email": f"ap-{number.lower()}@northbeam.example"},
        headers=headers,
    ).json()
    today = date.today()
    response = client.post(
        "/api/v1/invoices",
        json={
            "customer_id": customer["id"],
            "invoice_number": number,
            "amount_cents": 420000,
            "issue_date": (today - timedelta(days=40)).isoformat(),
            "due_date": (today - timedelta(days=10)).isoformat(),
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


def test_run_with_no_invoices_does_nothing(client: TestClient) -> None:
    headers = _register(client)

    response = client.post("/api/v1/agents/run", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["newly_overdue"] == 0
    assert body["total_overdue"] == 0
    assert body["scored"] == 0
    assert body["drafted"] == 0


def test_run_flags_scores_and_drafts_overdue_invoices(client: TestClient) -> None:
    headers = _register(client)
    invoice = _overdue_invoice(client, headers)

    response = client.post("/api/v1/agents/run", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["newly_overdue"] == 1
    assert body["total_overdue"] == 1
    assert body["scored"] == 1
    assert body["drafted"] == 1
    assert body["ready_for_approval"] == 1
    assert body["flagged"] == 0

    updated = client.get(f"/api/v1/invoices/{invoice['id']}", headers=headers).json()
    assert updated["status"] == "overdue"
    assert updated["risk_score"] == 20  # 10 days late, plus 10 points for the amount


def test_trace_lists_each_agent_step(client: TestClient) -> None:
    headers = _register(client)
    _overdue_invoice(client, headers)
    client.post("/api/v1/agents/run", headers=headers)

    trace = client.get("/api/v1/agents/runs", headers=headers).json()
    assert trace["total"] == 4
    assert {item["agent"] for item in trace["items"]} == {
        "monitor",
        "risk",
        "writer",
        "reviewer",
    }
    risk = next(item for item in trace["items"] if item["agent"] == "risk")
    assert risk["output"]["score"] == 20
    assert "INV-1" in risk["summary"]


def test_trace_filters_by_agent_and_invoice(client: TestClient) -> None:
    headers = _register(client)
    invoice = _overdue_invoice(client, headers)
    _overdue_invoice(client, headers, number="INV-2")
    client.post("/api/v1/agents/run", headers=headers)

    only_risk = client.get("/api/v1/agents/runs?agent=risk", headers=headers).json()
    assert only_risk["total"] == 2
    assert {item["agent"] for item in only_risk["items"]} == {"risk"}

    one_invoice = client.get(
        f"/api/v1/agents/runs?invoice_id={invoice['id']}", headers=headers
    ).json()
    assert one_invoice["total"] == 4
    assert {item["invoice_id"] for item in one_invoice["items"]} == {invoice["id"]}


def test_trace_is_isolated_between_organizations(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    _overdue_invoice(client, headers_a)
    client.post("/api/v1/agents/run", headers=headers_a)

    assert client.get("/api/v1/agents/runs", headers=headers_a).json()["total"] == 4
    assert client.get("/api/v1/agents/runs", headers=headers_b).json()["total"] == 0


def test_agents_endpoints_require_authentication(client: TestClient) -> None:
    assert client.post("/api/v1/agents/run").status_code == 401
    assert client.get("/api/v1/agents/runs").status_code == 401