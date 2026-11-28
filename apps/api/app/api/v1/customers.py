import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.receivables import Customer
from app.schemas.receivables import (
    CustomerCreate,
    CustomerPage,
    CustomerRead,
    CustomerUpdate,
)
from app.services import receivables_service as service

router = APIRouter(prefix="/customers", tags=["customers"])


def _get_or_404(db: DbSession, user: CurrentUser, customer_id: uuid.UUID) -> Customer:
    customer = service.get_customer(db, user.organization_id, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return customer


@router.get("", response_model=CustomerPage)
def list_customers(
    db: DbSession,
    user: CurrentUser,
    search: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CustomerPage:
    items, total = service.list_customers(db, user.organization_id, search, limit, offset)
    return CustomerPage(
        items=[CustomerRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(data: CustomerCreate, db: DbSession, user: CurrentUser) -> Customer:
    try:
        return service.create_customer(db, user.organization_id, data)
    except service.ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Customer:
    return _get_or_404(db, user, customer_id)


@router.patch("/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: uuid.UUID, data: CustomerUpdate, db: DbSession, user: CurrentUser
) -> Customer:
    customer = _get_or_404(db, user, customer_id)
    try:
        return service.update_customer(db, customer, data)
    except service.ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None