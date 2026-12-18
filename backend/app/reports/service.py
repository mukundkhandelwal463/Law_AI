"""Owner-isolated PDF report generation service and Celery worker task."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.case_intelligence.models import (
    CaseExposureAssessment,
    CaseStrategyAssessment,
    SimilarCaseResult,
)
from app.cases.service import apply_postgresql_rls_user, get_owned_case
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.core.errors import AppError
from app.db.session import get_session_factory
from app.ingestion.service import get_object_storage
from app.reports.models import CaseReport, ReportStatus, ReportType
from app.reports.pdf_generator import REPORT_TITLES, build_case_pdf_report
from app.workers.celery_app import celery_app


def _render_report_record(
    db: Session,
    *,
    report: CaseReport,
    owner_id: uuid.UUID,
    storage: ObjectStorage,
    request_id: str = "report",
) -> CaseReport:
    """Build PDF bytes, save inside isolated owner report prefix, and update metadata."""
    try:
        report.status = ReportStatus.GENERATING.value
        db.flush()

        case = get_owned_case(db, case_id=report.case_id, owner_id=owner_id, load_children=True)
        sim_cases = list(
            db.execute(
                select(SimilarCaseResult)
                .options(joinedload(SimilarCaseResult.judgment))
                .where(
                    SimilarCaseResult.case_id == case.id,
                    SimilarCaseResult.owner_id == owner_id,
                )
            )
            .unique()
            .scalars()
            .all()
        )
        strategy = (
            db.execute(
                select(CaseStrategyAssessment)
                .where(
                    CaseStrategyAssessment.case_id == case.id,
                    CaseStrategyAssessment.owner_id == owner_id,
                )
                .order_by(CaseStrategyAssessment.created_at.desc())
            )
            .scalars()
            .first()
        )
        exposure = (
            db.execute(
                select(CaseExposureAssessment)
                .where(
                    CaseExposureAssessment.case_id == case.id,
                    CaseExposureAssessment.owner_id == owner_id,
                )
                .order_by(CaseExposureAssessment.created_at.desc())
            )
            .scalars()
            .first()
        )

        rendered = build_case_pdf_report(
            report_type=ReportType(report.report_type),
            case=case,
            similar_cases=sim_cases,
            strategy=strategy,
            exposure=exposure,
            language=report.language,
        )
        file_key = f"private/reports/{owner_id}/{case.id}/{report.id}.pdf"
        storage.put_bytes(file_key, rendered.pdf_bytes, "application/pdf")

        report.file_key = file_key
        report.sha256 = rendered.sha256
        report.file_size_bytes = len(rendered.pdf_bytes)
        report.page_count = rendered.page_count
        report.status = ReportStatus.COMPLETED.value
        report.error_message = None

        record_audit_log(
            db,
            actor_id=owner_id,
            action="case.report_generated",
            entity="case_report",
            entity_id=str(report.id),
            after={
                "report_type": report.report_type,
                "page_count": rendered.page_count,
                "status": report.status,
            },
            request_id=request_id,
        )
        db.commit()
        db.expire_all()
        db.refresh(report)
        return report
    except Exception as exc:
        report.status = ReportStatus.FAILED.value
        report.error_message = type(exc).__name__
        db.commit()
        raise


@celery_app.task(name="reports.generate_case_pdf")  # type: ignore[untyped-decorator]
def generate_case_pdf_task(report_id_str: str, owner_id_str: str) -> str:
    """Celery async background worker generating private case PDF report."""
    session = get_session_factory()()
    try:
        report_id = uuid.UUID(report_id_str)
        owner_id = uuid.UUID(owner_id_str)
        apply_postgresql_rls_user(session, owner_id)
        report = session.execute(
            select(CaseReport).where(
                CaseReport.id == report_id,
                CaseReport.owner_id == owner_id,
            )
        ).scalar_one_or_none()
        if report is None:
            return "not_found"
        _render_report_record(
            session,
            report=report,
            owner_id=owner_id,
            storage=get_object_storage(),
            request_id="celery-worker",
        )
        return "completed"
    finally:
        session.close()


def create_or_enqueue_case_report(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    report_type: ReportType,
    language: str,
    storage: ObjectStorage,
    settings: Settings,
    request_id: str = "unknown",
) -> CaseReport:
    """Create CaseReport record owned by user and build immediately or dispatch to Celery."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    report = CaseReport(
        owner_id=owner_id,
        case_id=case.id,
        report_type=report_type.value,
        title=f"{REPORT_TITLES[report_type.value]} — {case.title}"[:290],
        language=language.strip().lower() or "en",
        status=ReportStatus.QUEUED.value,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    if settings.INGESTION_RUN_SYNC:
        return _render_report_record(
            db,
            report=report,
            owner_id=owner_id,
            storage=storage,
            request_id=request_id,
        )

    generate_case_pdf_task.delay(str(report.id), str(owner_id))
    return report


def list_case_reports(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> list[CaseReport]:
    """List generated reports strictly for an owned case workspace."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    rows = (
        db.execute(
            select(CaseReport)
            .where(CaseReport.case_id == case_id, CaseReport.owner_id == owner_id)
            .order_by(CaseReport.created_at.desc())
        )
        .scalars()
        .all()
    )
    return list(rows)


def get_owned_report_pdf_bytes(
    db: Session,
    *,
    case_id: uuid.UUID,
    report_id: uuid.UUID,
    owner_id: uuid.UUID,
    storage: ObjectStorage,
) -> tuple[CaseReport, bytes]:
    """Verify ownership strictly (403 across users) and retrieve generated PDF bytes."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    report = db.execute(
        select(CaseReport).where(
            CaseReport.id == report_id,
            CaseReport.case_id == case_id,
            CaseReport.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if report is None:
        raise AppError(code="report_not_found", message="Case report not found.", status_code=404)
    if report.status != ReportStatus.COMPLETED.value or not report.file_key:
        raise AppError(
            code="report_not_ready",
            message=f"Report is not ready for download (status: {report.status}).",
            status_code=409,
        )
    return report, storage.get_bytes(report.file_key)
