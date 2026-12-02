import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.agents.drafting import DraftEngine
from app.agents.llm_engine import build_draft_engine
from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.tenancy import User
from app.services.email_sender import EmailSender, build_email_sender

DbSession = Annotated[Session, Depends(get_db)]

bearer_scheme = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(db: DbSession, credentials: BearerCredentials) -> User:
    if credentials is None:
        raise _unauthorized()

    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise _unauthorized()

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_email_sender() -> EmailSender:
    """The configured email backend. Tests replace this with a fake."""
    return build_email_sender(get_settings())


EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]


def get_draft_engine() -> DraftEngine:
    """The configured way of writing reminders. Tests replace this with a fake."""
    return build_draft_engine(get_settings())


DraftEngineDep = Annotated[DraftEngine, Depends(get_draft_engine)]