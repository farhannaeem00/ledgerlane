from typing import Any

from fastapi.testclient import TestClient

HEADER = "customer_name,customer_email,invoice_number,amount,currency,issue_date,due_date\n"

CSV_OK = HEADER + (
    "Northbeam Studio,ap@northbeam.example,INV-1,4200.00,USD,2026-09-01,2026-10-01\n"
    "Northbeam Studio,ap@northbeam.example,INV-2,1850.50,USD,2026-09-15,2026-10-15\n"
    'Lumen Health,billing@lumen.example,INV-3,"1,200.00",USD,2026-10-01,2026-11-01\n'
)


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


def _upload(client: TestClient, content: str, headers: dict[str, str] | None = None) -> Any:
    return client.post(
        "/api/v1/invoices/import",
        files={"file": ("invoices.csv", content.encode("utf-8"), "text/csv")},
        headers=headers or {},
    )


def test_import_creates_customers_and_invoices(client: TestClient) -> None:
    headers = _register(client)

    response = _upload(client, CSV_OK, headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_rows"] == 3
    assert body["created"] == 3
    assert body["customers_created"] == 2
    assert body["error_count"] == 0

    invoices = client.get("/api/v1/invoices", headers=headers).json()
    assert invoices["total"] == 3
    amounts = {item["invoice_number"]: item["amount_cents"] for item in invoices["items"]}
    assert amounts == {"INV-1": 420000, "INV-2": 185050, "INV-3": 120000}


def test_reimport_skips_duplicates(client: TestClient) -> None:
    headers = _register(client)
    _upload(client, CSV_OK, headers)

    body = _upload(client, CSV_OK, headers).json()
    assert body["created"] == 0
    assert body["skipped_duplicates"] == 3
    assert body["customers_created"] == 0


def test_bad_rows_are_reported_and_good_rows_imported(client: TestClient) -> None:
    headers = _register(client)
    content = HEADER + (
        "Acme Customer,,INV-10,abc,USD,2026-09-01,2026-10-01\n"
        "Acme Customer,,INV-11,100.00,USD,not-a-date,2026-10-01\n"
        "Acme Customer,,INV-12,100.00,USD,2026-09-01,2026-10-01\n"
    )

    body = _upload(client, content, headers).json()
    assert body["created"] == 1
    assert body["customers_created"] == 1
    assert body["error_count"] == 2
    assert [error["row"] for error in body["errors"]] == [2, 3]
    assert body["errors"][0]["message"] == "amount is not a number"


def test_missing_required_column_returns_400(client: TestClient) -> None:
    headers = _register(client)

    response = _upload(client, "customer_name,invoice_number\nAcme,INV-1\n", headers)
    assert response.status_code == 400
    assert "amount" in response.json()["detail"]


def test_same_invoice_numbers_are_allowed_in_another_organization(client: TestClient) -> None:
    headers_a = _register(client, "a@example.com", "Org A")
    headers_b = _register(client, "b@example.com", "Org B")

    assert _upload(client, CSV_OK, headers_a).json()["created"] == 3
    assert _upload(client, CSV_OK, headers_b).json()["created"] == 3


def test_import_requires_authentication(client: TestClient) -> None:
    assert _upload(client, CSV_OK).status_code == 401


def test_template_download(client: TestClient) -> None:
    headers = _register(client)

    response = client.get("/api/v1/invoices/import/template", headers=headers)
    assert response.status_code == 200
    assert response.text.startswith("customer_name,customer_email,invoice_number")