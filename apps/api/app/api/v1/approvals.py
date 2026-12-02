import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.agents.delivery import DeliveryOutcome, send_reminder
from app.api.deps import CurrentUser, DbSession, EmailSenderDep
from app.models.activity import Reminder, ReminderStatus
from app.schemas.approvals import (
    ApprovalEditResult,
    ApprovalPage,
    ApprovalRead,
    ApprovalSendResult,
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


def _message(outcome: DeliveryOutcome, email: str | None) -> str:
    if outcome == DeliveryOutcome.SENT:
        return f"The reminder was sent to {email}"
    if outcome == DeliveryOutcome.SKIPPED:
        return "The invoice is no longer overdue, so nothing was sent"
    return "The reminder could not be sent. You can retry it."


def _send_result(reminder: Reminder, outcome: DeliveryOutcome) -> ApprovalSendResult:
    read = ApprovalRead.from_reminder(reminder, _today())
    return ApprovalSendResult(
        **read.model_dump(),
        outcome=outcome.value,
        message=_message(outcome, read.customer_email),
    )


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


@router.post("/{reminder_id}/send", response_model=ApprovalSendResult)
def send_approval(
    reminder_id: uuid.UUID, db: DbSession, user: CurrentUser, sender: EmailSenderDep
) -> ApprovalSendResult:
    """Send a reminder that has already been approved."""
    reminder = _get_or_404(db, user, reminder_id)
    try:
        outcome = send_reminder(db, reminder, sender)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return _send_result(reminder, outcome)


@router.post("/{reminder_id}/approve-and-send", response_model=ApprovalSendResult)
def approve_and_send_approval(
    reminder_id: uuid.UUID, db: DbSession, user: CurrentUser, sender: EmailSenderDep
) -> ApprovalSendResult:
    """Approve a draft and send it straight away."""
    reminder = _get_or_404(db, user, reminder_id)
    try:
        service.approve_reminder(db, reminder, user.id)
        outcome = send_reminder(db, reminder, sender)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return _send_result(reminder, outcome)


@router.post("/{reminder_id}/retry", response_model=ApprovalSendResult)
def retry_approval(
    reminder_id: uuid.UUID, db: DbSession, user: CurrentUser, sender: EmailSenderDep
) -> ApprovalSendResult:
    """Try again to send a reminder that failed."""
    reminder = _get_or_404(db, user, reminder_id)
    try:
        service.retry_reminder(db, reminder)
        outcome = send_reminder(db, reminder, sender)
    except ConflictError as exc:
        raise _conflict(exc) from None
    return _send_result(reminder, outcome)