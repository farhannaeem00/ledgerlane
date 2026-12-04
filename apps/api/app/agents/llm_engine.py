import json
import logging
import re
from functools import cache
from pathlib import Path

import httpx

from app.agents.drafting import (
    Draft,
    DraftContext,
    DraftEngine,
    TemplateDraftEngine,
    format_date,
)
from app.core.config import Settings

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "writer_system.txt"
MAX_SUBJECT_LENGTH = 150
MAX_BODY_LENGTH = 3000
MAX_NAME_LENGTH = 200
# Reasoning models spend many tokens thinking before they answer, so leave plenty of room.
DEFAULT_MAX_TOKENS = 2000
FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class DraftGenerationError(Exception):
    """The AI model could not produce a usable draft."""


@cache
def load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _parse_draft(content: str) -> Draft:
    """Pull the subject and body out of the model's reply, which should be a JSON object."""
    text = FENCE_PATTERN.sub("", content.strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise DraftGenerationError("The AI reply was not valid JSON")
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        raise DraftGenerationError("The AI reply was not valid JSON") from None

    subject = data.get("subject") if isinstance(data, dict) else None
    body = data.get("body") if isinstance(data, dict) else None
    if not isinstance(subject, str) or not isinstance(body, str):
        raise DraftGenerationError("The AI reply is missing a subject or a body")

    subject, body = subject.strip(), body.strip()
    if not subject or not body:
        raise DraftGenerationError("The AI reply has an empty subject or body")
    if len(subject) > MAX_SUBJECT_LENGTH or len(body) > MAX_BODY_LENGTH:
        raise DraftGenerationError("The AI reply is too long")
    return Draft(subject=subject, body=body)


class LlmDraftEngine:
    """Drafts reminders with any OpenAI-compatible chat API (Groq, Gemini, Ollama, ...)."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 30.0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._max_tokens = max_tokens
        self._transport = transport

    def draft(self, context: DraftContext) -> Draft:
        # Everything that came from a user is sent as JSON data, never mixed into the
        # instructions, which makes prompt injection much harder.
        user_message = json.dumps(
            {
                "tone": context.tone.value,
                "customer_name": context.customer_name[:MAX_NAME_LENGTH],
                "business_name": context.organization_name[:MAX_NAME_LENGTH],
                "invoice_number": context.invoice_number,
                "amount": context.amount_display,
                "due_date": format_date(context.due_date),
                "days_overdue": context.days_late,
            }
        )
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request_body = {
            "model": self._model,
            "temperature": 0.3,
            "max_tokens": self._max_tokens,
            "messages": [
                {"role": "system", "content": load_system_prompt()},
                {"role": "user", "content": user_message},
            ],
        }

        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(
                    f"{self._base_url}/chat/completions", headers=headers, json=request_body
                )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
        ) as exc:
            # Log only the kind of error and the status. Never log the key or the response.
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            logger.warning("AI request failed: %s (status %s)", type(exc).__name__, status)
            raise DraftGenerationError("The AI provider could not be reached") from None

        if finish_reason == "length":
            raise DraftGenerationError("The AI ran out of tokens before it finished its reply")
        if not isinstance(content, str):
            raise DraftGenerationError("The AI reply was empty")
        return _parse_draft(content)


class FallbackDraftEngine:
    """Use the primary engine, and the fixed template if the primary one fails."""

    def __init__(self, primary: DraftEngine, fallback: DraftEngine) -> None:
        self._primary = primary
        self._fallback = fallback

    def draft(self, context: DraftContext) -> Draft:
        try:
            return self._primary.draft(context)
        except DraftGenerationError:
            logger.info("Using the template draft because the AI draft failed")
            return self._fallback.draft(context)


def build_draft_engine(settings: Settings) -> DraftEngine:
    template = TemplateDraftEngine()
    if settings.llm_provider == "openai_compatible":
        return FallbackDraftEngine(
            LlmDraftEngine(
                base_url=settings.llm_base_url,
                api_key=settings.llm_api_key.get_secret_value(),
                model=settings.llm_model,
                timeout=settings.llm_timeout_seconds,
            ),
            template,
        )
    return template