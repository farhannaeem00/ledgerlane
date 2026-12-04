import json
from datetime import date
from typing import Any

import httpx
import pytest

from app.agents.drafting import DraftContext
from app.agents.llm_engine import DraftGenerationError, LlmDraftEngine
from app.models.activity import ReminderTone

CONTEXT = DraftContext(
    tone=ReminderTone.FIRM,
    customer_name="Northbeam Studio",
    organization_name="Acme Co",
    invoice_number="INV-1",
    amount_display="$4,200.00",
    due_date=date(2026, 10, 3),
    days_late=34,
)


def _engine(handler: Any) -> LlmDraftEngine:
    return LlmDraftEngine(
        base_url="https://api.example.com/v1",
        api_key="test-key",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )


def test_a_reply_cut_off_by_the_token_limit_is_rejected_clearly() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        message = {"content": '{"subject": "Hi'}
        reply = {"choices": [{"finish_reason": "length", "message": message}]}
        return httpx.Response(200, json=reply)

    with pytest.raises(DraftGenerationError, match="ran out of tokens"):
        _engine(handler).draft(CONTEXT)


def test_the_token_limit_leaves_room_for_reasoning_models() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["max_tokens"] = json.loads(request.content)["max_tokens"]
        content = json.dumps({"subject": "Reminder for INV-1", "body": "INV-1 for $4,200.00"})
        reply = {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        return httpx.Response(200, json=reply)

    _engine(handler).draft(CONTEXT)

    assert seen["max_tokens"] >= 1500