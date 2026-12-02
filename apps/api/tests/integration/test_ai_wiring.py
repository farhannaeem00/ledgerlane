from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.agents.drafting import Draft, DraftContext
from app.api.deps import get_draft_engine
from app.main import app


class FakeAiEngine:
    """Stands in for a real AI model."""

    def draft(self, context: DraftContext) -> Draft:
        return Draft(
            subject=f"AI subject for {context.invoice_number}",
            body=(
                f"Hi {context.customer_name}, invoice {context.invoice_number} "
                f"for {context.amount_display} is overdue."
            ),
        )


def test_agents_run_uses_the_configured_draft_engine(client: TestClient) -> None:
    app.dependency_overrides[get_draft_engine] = lambda: FakeAiEngine()

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Acme Co",
            "full_name": "Sam Khan",
            "email": "sam@example.com",
            "password": "longenough1",
        },
    )
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Northbeam Studio", "email": "ap@northbeam.example"},
        headers=headers,
    ).json()
    today = date.today()
    client.post(
        "/api/v1/invoices",
        json={
            "customer_id": customer["id"],
            "invoice_number": "INV-1",
            "amount_cents": 420000,
            "issue_date": (today - timedelta(days=40)).isoformat(),
            "due_date": (today - timedelta(days=10)).isoformat(),
        },
        headers=headers,
    )

    run = client.post("/api/v1/agents/run", headers=headers)
    assert run.status_code == 200
    assert run.json()["ready_for_approval"] == 1

    item = client.get("/api/v1/approvals", headers=headers).json()["items"][0]
    assert item["subject"] == "AI subject for INV-1"
    assert "Hi Northbeam Studio" in item["body"]