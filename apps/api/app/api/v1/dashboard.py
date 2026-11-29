from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardSummary
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    db: DbSession,
    user: CurrentUser,
    days: Annotated[int, Query(ge=1, le=90)] = 30,
    currency: Annotated[str, Query(pattern="^[A-Za-z]{3}$")] = "USD",
) -> DashboardSummary:
    return dashboard_service.build_summary(
        db, user.organization_id, currency=currency, days=days
    )