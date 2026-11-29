import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.activity import AgentName, AgentRun, AgentRunStatus


def record_run(
    db: Session,
    *,
    organization_id: uuid.UUID,
    agent: AgentName,
    summary: str,
    invoice_id: uuid.UUID | None = None,
    reminder_id: uuid.UUID | None = None,
    status: AgentRunStatus = AgentRunStatus.SUCCESS,
    output: dict[str, Any] | None = None,
    duration_ms: int | None = None,
) -> AgentRun:
    """Add one row to the agent trace. The caller is responsible for committing."""
    run = AgentRun(
        organization_id=organization_id,
        invoice_id=invoice_id,
        reminder_id=reminder_id,
        agent=agent,
        status=status,
        summary=summary,
        output=output,
        duration_ms=duration_ms,
    )
    db.add(run)
    return run