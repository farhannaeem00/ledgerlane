from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, DbSession
from app.schemas.imports import ImportResult
from app.services import import_service

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("/import/template", response_class=PlainTextResponse)
def download_template(user: CurrentUser) -> str:
    return import_service.TEMPLATE_CSV


@router.post("/import", response_model=ImportResult)
def import_invoices(
    file: Annotated[UploadFile, File()], db: DbSession, user: CurrentUser
) -> ImportResult:
    content = file.file.read(import_service.MAX_FILE_BYTES + 1)
    try:
        return import_service.import_invoices_csv(db, user.organization_id, content)
    except import_service.ImportFileError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None