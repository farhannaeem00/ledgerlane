"""Try the AI drafting engine with your real settings. No database is needed.

Run it from the apps/api folder, so the .env file is found:

    python ../../scripts/try_llm_draft.py
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.agents.drafting import DraftContext, format_amount  # noqa: E402
from app.agents.llm_engine import DraftGenerationError, LlmDraftEngine  # noqa: E402
from app.agents.reviewer import review_draft  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.models.activity import ReminderTone  # noqa: E402


def main() -> int:
    settings = get_settings()
    if settings.llm_provider != "openai_compatible":
        print("LLM_PROVIDER is not set to openai_compatible in apps/api/.env.")
        print("With the current settings, the fixed templates would be used.")
        return 1

    engine = LlmDraftEngine(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
    )
    amount_display = format_amount(420_000, "USD")
    context = DraftContext(
        tone=ReminderTone.FIRM,
        customer_name="Northbeam Studio",
        organization_name="Acme Co",
        invoice_number="INV-1042",
        amount_display=amount_display,
        due_date=date(2026, 10, 3),
        days_late=34,
    )

    print(f"Asking {settings.llm_base_url} (model {settings.llm_model}) ...\n")
    try:
        draft = engine.draft(context)
    except DraftGenerationError as exc:
        print(f"The AI draft failed: {exc}")
        print("Check LLM_BASE_URL, LLM_MODEL and LLM_API_KEY, and your provider's rate limits.")
        return 1

    print(f"SUBJECT: {draft.subject}\n")
    print(draft.body)
    print()

    issues = review_draft(
        subject=draft.subject,
        body=draft.body,
        invoice_number="INV-1042",
        amount_display=amount_display,
        recipient_email="ap@northbeam.example",
    )
    print("Reviewer: passed" if not issues else "Reviewer flagged: " + "; ".join(issues))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())