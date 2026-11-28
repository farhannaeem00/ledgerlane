import re
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.tenancy import Organization, User, UserRole
from app.schemas.auth import RegisterRequest

# Used to keep response time similar when the email does not exist.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class EmailAlreadyRegisteredError(Exception):
    """Raised when an account with the same email already exists."""


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:80] or "org"


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    while db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        slug = f"{base}-{secrets.token_hex(3)}"
    return slug


def register_organization(db: Session, data: RegisterRequest) -> User:
    """Create a new organization together with its first user, who becomes the owner."""
    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        raise EmailAlreadyRegisteredError

    organization = Organization(
        name=data.organization_name,
        slug=_unique_slug(db, data.organization_name),
    )
    db.add(organization)
    db.flush()

    user = User(
        organization_id=organization.id,
        email=data.email,
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        role=UserRole.OWNER,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise EmailAlreadyRegisteredError from None
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or user.hashed_password is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user