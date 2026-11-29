import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.activity import Reminder, ReminderStatus
from app.schemas.approvals import (
    ApprovalEditResult,
    ApprovalPage,
    ApprovalRead,
    ReminderEdit,
)
from app.services import approval_service as service
from app.services.receivables_service import ConflictError

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _today() -> date:
    return datetime.now(UTC).date()


def _get_or_404(db: DbSession, user: CurrentUser, reminder_id: uuid.UUID) -> Reminder:
    reminder = service.get_reminder(db, user.organization_id, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    return reminder


def _conflict(exc: ConflictError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _edit_result(reminder: Reminder, issues: list[str]) -> ApprovalEditResult:
    read = ApprovalRead.from_reminder(reminder, _today())
    return ApprovalEditResult(**read.model_dump(), issues=issues)


@router.get("", response_model=ApprovalPage)
def list_approvals(
    db: DbSession,
    user: CurrentUser,
    status_filter: Annotated[ReminderStatus, Query(alias="status")] = (
        ReminderStatus.PENDING_APPROVAL
    ),
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApprovalPage:
    items, total = service.list_reminders(db, user.organization_id, status_filter, limit, offset)
    today = _today()
    return ApprovalPage(
        items=[ApprovalRead.from_reminder(item, today) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{reminder_id}", response_model=ApprovalRead)
def get_approval(reminder_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ApprovalRead:
    return ApprovalRead.from_reminder(_get_or_404(db, user, reminder_id), _today())


@router.patch("/{reminder_id}", response_model=ApprovalEditResult)
def edit_approval(
    reminder_id: uuid.UUID, data: ReminderEdit, db: DbSession, user: CurrentUser
) -> ApprovalEditResult:
    reminder = _get_or_404(db, user, reminder_id)
    try:
        issues = service.edit_reminder(db, reminder, data)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return _edit_result(reminder, issues)


@router.post("/{reminder_id}/recheck", response_model=ApprovalEditResult)
def recheck_approval(
    reminder_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> ApprovalEditResult:
    reminder = _get_or_404(db, user, reminder_id)
    try:
        issues = service.recheck_reminder(db, reminder)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return _edit_result(reminder, issues)


@router.post("/{reminder_id}/approve", response_model=ApprovalRead)
def approve_approval(reminder_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ApprovalRead:
    reminder = _get_or_404(db, user, reminder_id)
    try:
        service.approve_reminder(db, reminder, user.id)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return ApprovalRead.from_reminder(reminder, _today())


@router.post("/{reminder_id}/skip", response_model=ApprovalRead)
def skip_approval(reminder_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ApprovalRead:
    reminder = _get_or_404(db, user, reminder_id)
    try:
        service.skip_reminder(db, reminder)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return ApprovalRead.from_reminder(reminder, _today())