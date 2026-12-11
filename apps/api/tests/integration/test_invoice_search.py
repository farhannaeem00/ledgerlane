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


def _invoice(
    client: TestClient, headers: dict[str, str], customer_name: str, number: str
) -> dict[str, Any]:
    customer = client.post(
        "/api/v1/customers",
        json={"name": customer_name, "email": f"{number.lower()}@example.com"},
        headers=headers,
    ).json()
    today = date.today()
    response = client.post(
        "/api/v1/invoices",
        json={
            "customer_id": customer["id"],
            "invoice_number": number,
            "amount_cents": 100000,
            "issue_date": (today - timedelta(days=40)).isoformat(),
            "due_date": (today - timedelta(days=10)).isoformat(),
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


def _search(client: TestClient, headers: dict[str, str], query: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/invoices?{query}", headers=headers)
    assert response.status_code == 200
    return response.json()


def test_search_matches_part_of_an_invoice_number(client: TestClient) -> None:
    headers = _register(client)
    _invoice(client, headers, "Northbeam Studio", "INV-1042")
    _invoice(client, headers, "Lumen Health", "INV-2001")

    page = _search(client, headers, "search=1042")
    assert page["total"] == 1
    assert page["items"][0]["invoice_number"] == "INV-1042"


def test_search_matches_a_customer_name_ignoring_case(client: TestClient) -> None:
    headers = _register(client)
    _invoice(client, headers, "Northbeam Studio", "INV-1")
    _invoice(client, headers, "Lumen Health", "INV-2")

    page = _search(client, headers, "search=NORTH")
    assert page["total"] == 1
    assert page["items"][0]["customer"]["name"] == "Northbeam Studio"


def test_search_with_no_match_returns_nothing(client: TestClient) -> None:
    headers = _register(client)
    _invoice(client, headers, "Northbeam Studio", "INV-1")

    page = _search(client, headers, "search=zzz")
    assert page["total"] == 0
    assert page["items"] == []


def test_search_combines_with_the_status_filter(client: TestClient) -> None:
    headers = _register(client)
    paid = _invoice(client, headers, "Northbeam Studio", "INV-1")
    _invoice(client, headers, "Northbeam Studio Two", "INV-2")
    client.post(f"/api/v1/invoices/{paid['id']}/mark-paid", headers=headers)

    both = _search(client, headers, "search=northbeam")
    assert both["total"] == 2

    only_paid = _search(client, headers, "search=northbeam&status=paid")
    assert only_paid["total"] == 1
    assert only_paid["items"][0]["invoice_number"] == "INV-1"


def test_percent_sign_is_treated_as_plain_text(client: TestClient) -> None:
    headers = _register(client)
    _invoice(client, headers, "Northbeam Studio", "INV-1")
    _invoice(client, headers, "Lumen Health", "INV-2")

    assert _search(client, headers, "search=%25")["total"] == 0


def test_search_only_sees_its_own_organization(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")
    _invoice(client, headers_a, "Northbeam Studio", "INV-1")

    assert _search(client, headers_a, "search=northbeam")["total"] == 1
    assert _search(client, headers_b, "search=northbeam")["total"] == 0


def test_overlong_search_is_rejected(client: TestClient) -> None:
    headers = _register(client)

    response = client.get(f"/api/v1/invoices?search={'a' * 101}", headers=headers)
    assert response.status_code == 422