import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.agents.delivery import run_delivery
from app.agents.orchestrator import run_pipeline
from app.api.deps import CurrentUser, DbSession, DraftEngineDep, EmailSenderDep
from app.models.activity import AgentName, AgentRun
from app.schemas.agents import AgentRunPage, AgentRunRead, PipelineResponse
from app.schemas.approvals import DeliveryResponse

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/run", response_model=PipelineResponse)
def run_agents(db: DbSession, user: CurrentUser, engine: DraftEngineDep) -> PipelineResponse:
    """Run the Monitor, Risk, Writer and Reviewer agents for the current organization."""
    result = run_pipeline(db, user.organization_id, engine=engine)
    return PipelineResponse.model_validate(result)


@router.post("/deliver", response_model=DeliveryResponse)
def deliver_approved(
    db: DbSession, user: CurrentUser, sender: EmailSenderDep
) -> DeliveryResponse:
    """Send every reminder that has been approved."""
    result = run_delivery(db, user.organization_id, sender)
    return DeliveryResponse(sent=result.sent, failed=result.failed, skipped=result.skipped)


@router.get("/runs", response_model=AgentRunPage)
def list_agent_runs(
    db: DbSession,
    user: CurrentUser,
    agent: AgentName | None = None,
    invoice_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AgentRunPage:
    """The agent trace, newest first."""
    base = select(AgentRun).where(AgentRun.organization_id == user.organization_id)
    if agent is not None:
        base = base.where(AgentRun.agent == agent)
    if invoice_id is not None:
        base = base.where(AgentRun.invoice_id == invoice_id)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.order_by(AgentRun.created_at.desc(), AgentRun.id).limit(limit).offset(offset)
        )
    )
    return AgentRunPage(
        items=[AgentRunRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )