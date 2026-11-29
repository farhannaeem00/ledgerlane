import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.activity import AgentName, AgentRunStatus


class PipelineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    newly_overdue: int
    total_overdue: int
    scored: int
    drafted: int
    ready_for_approval: int
    flagged: int
    duration_ms: int


class AgentRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent: AgentName
    status: AgentRunStatus
    summary: str
    invoice_id: uuid.UUID | None
    reminder_id: uuid.UUID | None
    output: dict[str, Any] | None
    duration_ms: int | None
    created_at: datetime


class AgentRunPage(BaseModel):
    items: list[AgentRunRead]
    total: int
    limit: int
    offset: int