"""Fill an account with realistic demo data, so the dashboard has something to show.

Run it from the apps/api folder, so the .env file is found:

    python ../../scripts/seed_demo.py demo@example.com

It adds customers, unpaid invoices and some recently paid ones, then runs the agents
(with the fixed templates, so no AI calls are made). It only runs on an account that
has no invoices yet.
"""

import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from sqlalchemy import select  # noqa: E402

from app.agents.orchestrator import run_pipeline  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.receivables import Customer, Invoice, InvoiceStatus  # noqa: E402
from app.models.tenancy import User  # noqa: E402

CUSTOMERS = [
    ("Northbeam Studio", "ap@northbeam.example"),
    ("Arcadia Retail", "billing@arcadia.example"),
    ("Lumen Health Co.", "accounts@lumen.example"),
    ("Quillon Digital", None),  # no email, so its reminder gets flagged for review
    ("Fieldstone Labs", "finance@fieldstone.example"),
    ("Harlow and Pine", "ap@harlowpine.example"),
    ("Brightwave Media", "billing@brightwave.example"),
    ("Cedar and Oak Dental", "office@cedaroak.example"),
]

# (invoice number, customer, amount in cents, due date in days from today)
UNPAID = [
    ("INV-1042", "Northbeam Studio", 420_000, -34),
    ("INV-0987", "Arcadia Retail", 730_000, -45),
    ("INV-1033", "Fieldstone Labs", 264_000, -21),
    ("INV-1051", "Lumen Health Co.", 185_000, -12),
    ("INV-1060", "Quillon Digital", 96_000, -5),
    ("INV-0912", "Brightwave Media", 510_000, -75),
    ("INV-1075", "Cedar and Oak Dental", 330_000, 14),
    ("INV-1080", "Harlow and Pine", 210_000, 21),
    ("INV-1081", "Northbeam Studio", 150_000, 30),
]

# (invoice number, customer, amount in cents, due date in days from today, paid N days ago)
PAID = [
    ("INV-0951", "Harlow and Pine", 210_000, -34, 25),
    ("INV-0960", "Cedar and Oak Dental", 120_000, -22, 19),
    ("INV-0968", "Brightwave Media", 310_000, -28, 14),
    ("INV-0975", "Fieldstone Labs", 64_000, -15, 9),
    ("INV-0981", "Lumen Health Co.", 180_000, -18, 6),
    ("INV-0990", "Northbeam Studio", 95_000, -9, 3),
    ("INV-0994", "Arcadia Retail", 135_000, -6, 1),
    ("INV-0985", "Harlow and Pine", 85_000, -2, 5),  # paid on time
    ("INV-0986", "Cedar and Oak Dental", 42_000, -1, 8),  # paid on time
]


def main() -> int:
    email = (sys.argv[1] if len(sys.argv) > 1 else "demo@example.com").strip().lower()
    today = datetime.now(UTC).date()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            print(f"No account found for {email}. Create it first.")
            return 1

        org_id = user.organization_id
        if db.scalar(select(Invoice.id).where(Invoice.organization_id == org_id).limit(1)):
            print("This account already has invoices, so nothing was added.")
            return 1

        customers: dict[str, Customer] = {}
        for name, customer_email in CUSTOMERS:
            customer = Customer(organization_id=org_id, name=name, email=customer_email)
            db.add(customer)
            customers[name] = customer
        db.flush()

        for number, name, cents, due_offset in UNPAID:
            due = today + timedelta(days=due_offset)
            db.add(
                Invoice(
                    organization_id=org_id,
                    customer_id=customers[name].id,
                    invoice_number=number,
                    amount_cents=cents,
                    issue_date=due - timedelta(days=30),
                    due_date=due,
                    status=InvoiceStatus.OPEN,
                )
            )

        for number, name, cents, due_offset, paid_days_ago in PAID:
            due = today + timedelta(days=due_offset)
            paid_on = today - timedelta(days=paid_days_ago)
            db.add(
                Invoice(
                    organization_id=org_id,
                    customer_id=customers[name].id,
                    invoice_number=number,
                    amount_cents=cents,
                    issue_date=due - timedelta(days=30),
                    due_date=due,
                    status=InvoiceStatus.PAID,
                    paid_at=datetime.combine(paid_on, time(12, 0), tzinfo=UTC),
                )
            )
        db.commit()

        result = run_pipeline(db, org_id)

    print(f"Added {len(UNPAID)} unpaid and {len(PAID)} paid invoices for {email}.")
    print(
        f"Agents: {result.newly_overdue} marked overdue, {result.drafted} drafted, "
        f"{result.ready_for_approval} ready for approval, {result.flagged} flagged."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())