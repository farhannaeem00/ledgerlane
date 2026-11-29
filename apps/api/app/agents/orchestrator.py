import time
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.agents.monitor import run_monitor
from app.agents.risk import run_risk


@dataclass(frozen=True)
class PipelineResult:
    newly_overdue: int
    total_overdue: int
    scored: int
    duration_ms: int


def run_pipeline(
    db: Session, organization_id: uuid.UUID, today: date | None = None
) -> PipelineResult:
    """Run the agents in order for one organization, then save everything together."""
    today = today or datetime.now(UTC).date()
    started = time.perf_counter()

    monitor = run_monitor(db, organization_id, today)
    scored = run_risk(db, organization_id, today)
    db.commit()

    return PipelineResult(
        newly_overdue=monitor.newly_overdue,
        total_overdue=monitor.total_overdue,
        scored=scored,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )