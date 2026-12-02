import time
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.agents.drafting import DraftEngine
from app.agents.monitor import run_monitor
from app.agents.reviewer import run_reviewer
from app.agents.risk import run_risk
from app.agents.writer import run_writer


@dataclass(frozen=True)
class PipelineResult:
    newly_overdue: int
    total_overdue: int
    scored: int
    drafted: int
    ready_for_approval: int
    flagged: int
    duration_ms: int


def run_pipeline(
    db: Session,
    organization_id: uuid.UUID,
    today: date | None = None,
    engine: DraftEngine | None = None,
) -> PipelineResult:
    """Run the agents in order for one organization, then save everything together.

    The engine decides how reminders are written. Without one, fixed templates are used.
    """
    today = today or datetime.now(UTC).date()
    started = time.perf_counter()

    monitor = run_monitor(db, organization_id, today)
    scored = run_risk(db, organization_id, today)
    drafts = run_writer(db, organization_id, today, engine)
    review = run_reviewer(db, organization_id, drafts)
    db.commit()

    return PipelineResult(
        newly_overdue=monitor.newly_overdue,
        total_overdue=monitor.total_overdue,
        scored=scored,
        drafted=len(drafts),
        ready_for_approval=review.passed,
        flagged=review.flagged,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )