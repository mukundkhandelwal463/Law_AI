"""Judgment search, viewer, citations, verified treatments, and SC archive import APIs."""

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.ingestion.ocr import OCREngine
from app.ingestion.service import get_object_storage, get_ocr_engine
from app.judgments.importer import (
    AwsOpenDataSupremeCourtFeed,
    JudgmentArchiveFeed,
    LocalJudgmentArchiveFeed,
    run_judgment_import,
)
from app.judgments.models import (
    Court,
    Judgment,
    JudgmentRecordType,
    LegalCitation,
    PrecedentTreatment,
    TreatmentRelation,
)
from app.judgments.service import (
    add_verified_treatment,
    create_court_record,
    find_similar_judgments_by_metadata,
    register_judgment_for_document,
    search_published_judgments,
)
from app.schemas.judgments import (
    BatchImportRequest,
    BatchImportResponse,
    CitationResponse,
    CourtCreateRequest,
    CourtResponse,
    JudgmentCitationsResponse,
    JudgmentCreateRequest,
    JudgmentDetailResponse,
    JudgmentParagraphResponse,
    JudgmentSearchRequest,
    JudgmentSummaryResponse,
    PaginatedJudgmentsResponse,
    SimilarJudgmentItem,
    SimilarJudgmentsRequest,
    SimilarJudgmentsResponse,
    TreatmentCreateRequest,
    TreatmentResponse,
)

judgments_public_router = APIRouter(tags=["judgments"])
judgments_admin_router = APIRouter(prefix="/admin", tags=["admin-judgments"])

REVIEWER_ROLES = (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _to_summary(
    judgment: Judgment,
    court: Court,
    snippet: str = "",
    matching_para: int | None = None,
) -> JudgmentSummaryResponse:
    return JudgmentSummaryResponse(
        id=judgment.id,
        document_id=judgment.document_id,
        court=CourtResponse.model_validate(court),
        record_type=JudgmentRecordType(judgment.record_type),
        case_title=judgment.case_title,
        case_number=judgment.case_number,
        neutral_citation=judgment.neutral_citation,
        reported_citation=judgment.reported_citation,
        bench=judgment.bench,
        judges=list(judgment.judges or []),
        decision_date=judgment.decision_date,
        disposal=judgment.disposal,
        acts_referenced=list(judgment.acts_referenced or []),
        sections_referenced=list(judgment.sections_referenced or []),
        articles_referenced=list(judgment.articles_referenced or []),
        attribution=judgment.attribution,
        verification_status=judgment.verification_status,
        snippet=snippet,
        matching_para=matching_para,
    )


def _load_published_judgment_or_404(
    db: Session, judgment_id: uuid.UUID
) -> tuple[Judgment, Document, Court]:
    row = (
        db.execute(
            select(Judgment, Document, Court)
            .join(Document, Document.id == Judgment.document_id)
            .join(Court, Court.id == Judgment.court_id)
            .options(joinedload(Judgment.paragraphs))
            .where(Judgment.id == judgment_id)
        )
        .unique()
        .first()
    )
    if row is None:
        raise AppError(code="judgment_not_found", message="Judgment not found.", status_code=404)
    judgment, doc, court = row
    if doc.status not in SEARCHABLE_DOCUMENT_STATUSES or judgment.verification_status not in (
        "approved",
        "published",
    ):
        raise AppError(
            code="judgment_not_found",
            message="Published judgment not found.",
            status_code=404,
        )
    return judgment, doc, court


def _build_treatment_responses(
    db: Session, judgment_id: uuid.UUID
) -> tuple[list[TreatmentResponse], list[TreatmentResponse]]:
    given_rows = db.execute(
        select(PrecedentTreatment, Judgment)
        .join(Judgment, Judgment.id == PrecedentTreatment.earlier_judgment_id)
        .where(PrecedentTreatment.judgment_id == judgment_id)
    ).all()
    received_rows = db.execute(
        select(PrecedentTreatment, Judgment)
        .join(Judgment, Judgment.id == PrecedentTreatment.judgment_id)
        .where(PrecedentTreatment.earlier_judgment_id == judgment_id)
    ).all()

    given = [
        TreatmentResponse(
            id=t.id,
            judgment_id=t.judgment_id,
            earlier_judgment_id=t.earlier_judgment_id,
            relation=TreatmentRelation(t.relation),
            evidence_para=t.evidence_para,
            evidence_quote=t.evidence_quote,
            verified_by_id=t.verified_by_id,
            verified_at=t.verified_at,
            related_case_title=other.case_title,
            related_citation=other.neutral_citation or other.reported_citation,
        )
        for t, other in given_rows
    ]
    received = [
        TreatmentResponse(
            id=t.id,
            judgment_id=t.judgment_id,
            earlier_judgment_id=t.earlier_judgment_id,
            relation=TreatmentRelation(t.relation),
            evidence_para=t.evidence_para,
            evidence_quote=t.evidence_quote,
            verified_by_id=t.verified_by_id,
            verified_at=t.verified_at,
            related_case_title=other.case_title,
            related_citation=other.neutral_citation or other.reported_citation,
        )
        for t, other in received_rows
    ]
    return given, received


@judgments_public_router.get(
    "/courts",
    response_model=list[CourtResponse],
    summary="List registered Indian courts and tribunals",
)
def list_public_courts(db: Annotated[Session, Depends(get_db)]) -> list[CourtResponse]:
    """List courts ordered by name."""
    courts = db.execute(select(Court).order_by(Court.name.asc())).scalars().all()
    return [CourtResponse.model_validate(c) for c in courts]


@judgments_public_router.post(
    "/judgments/search",
    response_model=PaginatedJudgmentsResponse,
    summary="Search published judgments across courts, citations, dates, and statutes",
)
def search_judgments_endpoint(
    payload: JudgmentSearchRequest,
    db: Annotated[Session, Depends(get_db)],
) -> PaginatedJudgmentsResponse:
    """Search published judgments with exact phrase, Boolean, and metadata filters."""
    matches, total = search_published_judgments(
        db,
        q=payload.q,
        court_id=payload.court_id,
        court_level=payload.court_level,
        state=payload.state,
        date_from=payload.date_from,
        date_to=payload.date_to,
        judge=payload.judge,
        case_number=payload.case_number,
        citation=payload.citation,
        act=payload.act,
        section=payload.section,
        article=payload.article,
        disposal=payload.disposal,
        record_type=payload.record_type,
        page=payload.page,
        page_size=payload.page_size,
    )
    return PaginatedJudgmentsResponse(
        items=[_to_summary(j, c, snippet, para_num) for j, c, snippet, para_num in matches],
        total=total,
        page=payload.page,
        page_size=payload.page_size,
    )


@judgments_public_router.post(
    "/judgments/similar",
    response_model=SimilarJudgmentsResponse,
    summary="Find comparable judgments via shared provisions and keywords",
)
def similar_judgments_endpoint(
    payload: SimilarJudgmentsRequest,
    db: Annotated[Session, Depends(get_db)],
) -> SimilarJudgmentsResponse:
    """Return comparable judgments with explicit matching factors (no win probabilities)."""
    if payload.judgment_id is None and not (payload.query_text and payload.query_text.strip()):
        raise AppError(
            code="missing_similarity_input",
            message="Provide either judgment_id or query_text.",
            status_code=400,
        )
    matches = find_similar_judgments_by_metadata(
        db,
        judgment_id=payload.judgment_id,
        query_text=payload.query_text,
        limit=payload.limit,
    )
    return SimilarJudgmentsResponse(
        items=[
            SimilarJudgmentItem(
                judgment=_to_summary(j, c, snippet, para_num),
                comparison_factors=factors,
            )
            for j, c, factors, snippet, para_num in matches
        ]
    )


@judgments_public_router.get(
    "/judgments/{judgment_id}",
    response_model=JudgmentDetailResponse,
    summary="Get published judgment metadata, numbered paragraphs, and verified treatment",
)
def get_judgment_detail(
    judgment_id: uuid.UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> JudgmentDetailResponse:
    """Return full judgment viewer payload for a published judgment."""
    judgment, doc, court = _load_published_judgment_or_404(db, judgment_id)
    paragraphs = sorted(judgment.paragraphs, key=lambda p: p.para_number)
    citations = (
        db.execute(select(LegalCitation).where(LegalCitation.from_document_id == doc.id))
        .scalars()
        .all()
    )
    given, received = _build_treatment_responses(db, judgment.id)

    summary = _to_summary(judgment, court)
    return JudgmentDetailResponse(
        **summary.model_dump(),
        source_url=doc.source_url,
        sha256=doc.sha256,
        pdf_url=f"{settings.API_V1_PREFIX}/judgments/{judgment.id}/pdf",
        ai_summary=judgment.ai_summary,
        paragraphs=[JudgmentParagraphResponse.model_validate(p) for p in paragraphs],
        citations=[CitationResponse.model_validate(c) for c in citations],
        treatments_given=given,
        treatments_received=received,
    )


@judgments_public_router.get(
    "/judgments/{judgment_id}/pdf",
    summary="Stream original PDF of a published judgment",
)
def get_judgment_pdf(
    judgment_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> Response:
    """Serve stored original judgment PDF safely."""
    _judgment, doc, _court = _load_published_judgment_or_404(db, judgment_id)
    raw_bytes = storage.get_bytes(doc.file_key)
    return Response(
        content=raw_bytes,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@judgments_public_router.get(
    "/judgments/{judgment_id}/citations",
    response_model=JudgmentCitationsResponse,
    summary="Get cited references and verified precedent treatment for a judgment",
)
def get_judgment_citations(
    judgment_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> JudgmentCitationsResponse:
    """Return outgoing citations and verified precedent treatments."""
    judgment, doc, _court = _load_published_judgment_or_404(db, judgment_id)
    citations = (
        db.execute(select(LegalCitation).where(LegalCitation.from_document_id == doc.id))
        .scalars()
        .all()
    )
    given, received = _build_treatment_responses(db, judgment.id)
    return JudgmentCitationsResponse(
        judgment_id=judgment.id,
        citations=[CitationResponse.model_validate(c) for c in citations],
        treatments_given=given,
        treatments_received=received,
    )


@judgments_admin_router.post(
    "/courts",
    response_model=CourtResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a court or tribunal entry (admin only)",
)
def admin_create_court(
    payload: CourtCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> CourtResponse:
    """Register a court with its Article 141 / territorial binding scope."""
    court = create_court_record(
        db,
        actor_id=actor.id,
        name=payload.name,
        short_code=payload.short_code,
        level=payload.level,
        state=payload.state,
        official_url=payload.official_url,
        binding_scope=payload.binding_scope,
        request_id=_request_id(request),
    )
    return CourtResponse.model_validate(court)


@judgments_admin_router.post(
    "/judgments",
    response_model=JudgmentSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register structured judgment metadata from an ingested Document",
)
def admin_register_judgment(
    payload: JudgmentCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> JudgmentSummaryResponse:
    """Register judgment metadata and extract numbered paragraph anchors."""
    judgment = register_judgment_for_document(
        db,
        actor_id=actor.id,
        document_id=payload.document_id,
        court_id=payload.court_id,
        record_type=payload.record_type,
        case_title=payload.case_title,
        case_number=payload.case_number,
        neutral_citation=payload.neutral_citation,
        reported_citation=payload.reported_citation,
        bench=payload.bench,
        judges=payload.judges,
        decision_date=payload.decision_date,
        disposal=payload.disposal,
        attribution=payload.attribution,
        request_id=_request_id(request),
    )
    court = db.execute(select(Court).where(Court.id == judgment.court_id)).scalar_one()
    return _to_summary(judgment, court)


@judgments_admin_router.post(
    "/judgments/{judgment_id}/treatments",
    response_model=TreatmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a verified precedent treatment relationship",
)
def admin_add_treatment(
    judgment_id: uuid.UUID,
    payload: TreatmentCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> TreatmentResponse:
    """Store a reviewer-verified treatment relation backed by a specific paragraph."""
    treatment = add_verified_treatment(
        db,
        actor_id=actor.id,
        judgment_id=judgment_id,
        earlier_judgment_id=payload.earlier_judgment_id,
        relation=payload.relation,
        evidence_para=payload.evidence_para,
        evidence_quote=payload.evidence_quote,
        request_id=_request_id(request),
    )
    return TreatmentResponse.model_validate(treatment)


@judgments_admin_router.post(
    "/judgments/import-batch",
    response_model=BatchImportResponse,
    summary="Run resumable, idempotent SC judgment archive import",
)
def admin_import_judgments_batch(
    payload: BatchImportRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    ocr_engine: Annotated[OCREngine, Depends(get_ocr_engine)],
) -> BatchImportResponse:
    """Import judgments from AWS Open Data SC S3 or a verified local archive folder."""
    feed: JudgmentArchiveFeed
    if payload.feed_type == "aws_sc":
        feed = AwsOpenDataSupremeCourtFeed()
    else:
        if not payload.local_directory:
            raise AppError(
                code="missing_local_directory",
                message="Provide local_directory when feed_type is local_dir.",
                status_code=400,
            )
        base_dir = Path(payload.local_directory).resolve()
        feed = LocalJudgmentArchiveFeed(base_dir)

    summary = run_judgment_import(
        db,
        storage=storage,
        ocr_engine=ocr_engine,
        settings=settings,
        feed=feed,
        actor_id=actor.id,
        year_filter=payload.year_filter,
        limit=payload.limit,
        resume=payload.resume,
        publish_verified=payload.publish_verified,
        request_id=_request_id(request),
    )
    return BatchImportResponse(
        source_name=summary.source_name,
        year_filter=summary.year_filter,
        processed_count=summary.processed_count,
        skipped_count=summary.skipped_count,
        failed_count=summary.failed_count,
        last_cursor=summary.last_cursor,
        checkpoint_id=summary.checkpoint_id,
        errors=summary.errors,
    )
