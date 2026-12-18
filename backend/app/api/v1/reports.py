"""Phase 10 endpoints: owner-isolated PDF report generation & secure downloads."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.service import get_object_storage
from app.reports.service import (
    create_or_enqueue_case_report,
    get_owned_report_pdf_bytes,
    list_case_reports,
)
from app.schemas.reports import CaseReportResponse, CreateReportRequest

reports_router = APIRouter(prefix="/cases", tags=["case-reports"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


@reports_router.post(
    "/{case_id}/reports",
    response_model=CaseReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate one of 7 professional PDF reports for an owned private case",
)
def post_case_report(
    case_id: uuid.UUID,
    payload: CreateReportRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseReportResponse:
    """Create and render (sync or Celery async) an owner-isolated ReportLab PDF report."""
    report = create_or_enqueue_case_report(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        report_type=payload.report_type,
        language=payload.language,
        storage=storage,
        settings=settings,
        request_id=_request_id(request),
    )
    return CaseReportResponse.model_validate(report)


@reports_router.get(
    "/{case_id}/reports",
    response_model=list[CaseReportResponse],
    summary="List PDF reports generated for an owned private case",
)
def get_case_reports(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CaseReportResponse]:
    """List generated reports strictly filtered by owner_id."""
    rows = list_case_reports(db, case_id=case_id, owner_id=current_user.id)
    return [CaseReportResponse.model_validate(row) for row in rows]


@reports_router.get(
    "/{case_id}/reports/{report_id}/download",
    summary="Download generated private case PDF report (owner-only)",
)
def download_case_report(
    case_id: uuid.UUID,
    report_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> Response:
    """Stream generated PDF report after strict ownership verification."""
    report, pdf_bytes = get_owned_report_pdf_bytes(
        db,
        case_id=case_id,
        report_id=report_id,
        owner_id=current_user.id,
        storage=storage,
    )
    safe_filename = f"bharatlaw-{report.report_type}-{str(report.id)[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
