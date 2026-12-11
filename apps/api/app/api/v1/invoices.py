import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.receivables import Invoice, InvoiceStatus
from app.schemas.receivables import InvoiceCreate, InvoicePage, InvoiceRead
from app.services import receivables_service as service

router = APIRouter(prefix="/invoices", tags=["invoices"])


def _get_or_404(db: DbSession, user: CurrentUser, invoice_id: uuid.UUID) -> Invoice:
    invoice = service.get_invoice(db, user.organization_id, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


@router.get("", response_model=InvoicePage)
def list_invoices(
    db: DbSession,
    user: CurrentUser,
    status_filter: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
    customer_id: uuid.UUID | None = None,
    overdue: bool = False,
    search: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> InvoicePage:
    items, total = service.list_invoices(
        db,
        user.organization_id,
        status=status_filter,
        customer_id=customer_id,
        overdue=overdue,
        search=search,
        limit=limit,
        offset=offset,
    )
    return InvoicePage(
        items=[InvoiceRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=InvoiceRead, status_code=status.HTTP_201_CREATED)
def create_invoice(data: InvoiceCreate, db: DbSession, user: CurrentUser) -> Invoice:
    try:
        return service.create_invoice(db, user.organization_id, data)
    except service.NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except service.ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None


@router.get("/{invoice_id}", response_model=InvoiceRead)
def get_invoice(invoice_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Invoice:
    return _get_or_404(db, user, invoice_id)


@router.post("/{invoice_id}/mark-paid", response_model=InvoiceRead)
def mark_invoice_paid(invoice_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Invoice:
    invoice = _get_or_404(db, user, invoice_id)
    try:
        return service.mark_invoice_paid(db, invoice)
    except service.ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None