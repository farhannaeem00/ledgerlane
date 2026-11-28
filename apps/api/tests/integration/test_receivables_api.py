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


def _customer(
    client: TestClient,
    headers: dict[str, str],
    name: str = "Northbeam Studio",
    email: str = "ap@northbeam.example",
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/customers", json={"name": name, "email": email}, headers=headers
    )
    assert response.status_code == 201
    return response.json()


def _invoice_payload(customer_id: str, number: str = "INV-1042") -> dict[str, Any]:
    today = date.today()
    return {
        "customer_id": customer_id,
        "invoice_number": number,
        "amount_cents": 420000,
        "currency": "usd",
        "issue_date": (today - timedelta(days=40)).isoformat(),
        "due_date": (today - timedelta(days=10)).isoformat(),
    }


def test_create_and_list_customers(client: TestClient) -> None:
    headers = _register(client)
    _customer(client, headers)

    response = client.get("/api/v1/customers", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Northbeam Studio"


def test_customer_search(client: TestClient) -> None:
    headers = _register(client)
    _customer(client, headers, "Northbeam Studio", "ap@northbeam.example")
    _customer(client, headers, "Lumen Health", "billing@lumen.example")

    response = client.get("/api/v1/customers?search=lumen", headers=headers)
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Lumen Health"


def test_customers_are_isolated_between_organizations(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    customer = _customer(client, headers_a)

    assert client.get("/api/v1/customers", headers=headers_b).json()["total"] == 0
    other = client.get(f"/api/v1/customers/{customer['id']}", headers=headers_b)
    assert other.status_code == 404


def test_create_invoice_and_list_overdue(client: TestClient) -> None:
    headers = _register(client)
    customer = _customer(client, headers)

    created = client.post(
        "/api/v1/invoices", json=_invoice_payload(customer["id"]), headers=headers
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "open"
    assert body["currency"] == "USD"
    assert body["customer"]["name"] == "Northbeam Studio"

    overdue = client.get("/api/v1/invoices?overdue=true", headers=headers)
    assert overdue.json()["total"] == 1


def test_invoice_for_another_organizations_customer_is_rejected(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    customer = _customer(client, headers_a)

    response = client.post(
        "/api/v1/invoices", json=_invoice_payload(customer["id"]), headers=headers_b
    )
    assert response.status_code == 404


def test_duplicate_invoice_number_conflicts(client: TestClient) -> None:
    headers = _register(client)
    customer = _customer(client, headers)
    payload = _invoice_payload(customer["id"])

    assert client.post("/api/v1/invoices", json=payload, headers=headers).status_code == 201
    assert client.post("/api/v1/invoices", json=payload, headers=headers).status_code == 409


def test_due_date_before_issue_date_is_rejected(client: TestClient) -> None:
    headers = _register(client)
    customer = _customer(client, headers)
    payload = _invoice_payload(customer["id"])
    payload["due_date"] = (date.today() - timedelta(days=90)).isoformat()

    response = client.post("/api/v1/invoices", json=payload, headers=headers)
    assert response.status_code == 422


def test_mark_invoice_paid(client: TestClient) -> None:
    headers = _register(client)
    customer = _customer(client, headers)
    invoice = client.post(
        "/api/v1/invoices", json=_invoice_payload(customer["id"]), headers=headers
    ).json()

    paid = client.post(f"/api/v1/invoices/{invoice['id']}/mark-paid", headers=headers)
    assert paid.status_code == 200
    assert paid.json()["status"] == "paid"
    assert paid.json()["paid_at"] is not None

    overdue = client.get("/api/v1/invoices?overdue=true", headers=headers)
    assert overdue.json()["total"] == 0


def test_receivables_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/customers").status_code == 401
    assert client.get("/api/v1/invoices").status_code == 401