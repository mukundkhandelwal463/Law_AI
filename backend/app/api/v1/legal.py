"""Constitution, Legislation, Amendment, and Admin Structured-Parsing APIs."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.core.errors import AppError
from app.db.session import get_db
from app.legal.models import (
    VISIBLE_ACT_STATUSES,
    Act,
    ActKind,
    Amendment,
    GazetteNotification,
    JurisdictionLevel,
    Provision,
    ProvisionKind,
)
from app.legal.service import (
    add_new_provision_version,
    add_provision_and_initial_version,
    assess_criminal_code_regime,
    create_act_with_provisions,
    create_amendment_record,
    create_notification_record,
    parse_document_into_act,
    resolve_provision_version,
)
from app.schemas.legal import (
    ActCreateRequest,
    ActDetailResponse,
    ActSummaryResponse,
    ActVersionHistoryResponse,
    AmendmentCreateRequest,
    AmendmentResponse,
    ConstitutionArticleDetailResponse,
    CriminalCodeCheckResponse,
    NotificationCreateRequest,
    NotificationResponse,
    PaginatedActsResponse,
    PaginatedAmendmentsResponse,
    ParseDocumentToActRequest,
    ParseDocumentToActResponse,
    ProvisionComparisonResponse,
    ProvisionCreateRequest,
    ProvisionHistoryResponse,
    ProvisionVersionCreateRequest,
    ProvisionVersionResponse,
    ResolvedProvisionResponse,
)

legal_public_router = APIRouter(tags=["constitution-and-legislation"])
legal_admin_router = APIRouter(prefix="/admin/legislation", tags=["admin-legislation"])

REVIEWER_ROLES = (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _to_resolved(prov: Provision, as_of_date: date | None) -> ResolvedProvisionResponse:
    res = resolve_provision_version(prov.versions, as_of_date)
    return ResolvedProvisionResponse(
        id=prov.id,
        act_id=prov.act_id,
        kind=ProvisionKind(prov.kind),
        number=prov.number,
        heading=prov.heading,
        parent_id=prov.parent_id,
        sort_order=prov.sort_order,
        historical_status=res.historical_status,
        date_warning=res.warning,
        resolved_version=(
            ProvisionVersionResponse.model_validate(res.version)
            if res.version is not None
            else None
        ),
    )


@legal_public_router.get(
    "/constitution",
    response_model=ActDetailResponse,
    summary="Explore published Constitution of India provisions",
)
def get_constitution(
    db: Annotated[Session, Depends(get_db)],
    as_of: date | None = Query(default=None),
    q: str | None = Query(default=None),
) -> ActDetailResponse:
    """Return Constitution of India with provisions resolved at optional as_of date."""
    act = (
        db.execute(
            select(Act)
            .where(Act.kind == ActKind.CONSTITUTION.value, Act.status.in_(VISIBLE_ACT_STATUSES))
            .order_by(Act.created_at.desc())
        )
        .scalars()
        .first()
    )
    if act is None:
        raise AppError(
            code="constitution_not_populated",
            message="No published Constitution record is populated in the database yet.",
            status_code=404,
        )

    provisions = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(Provision.act_id == act.id)
            .order_by(Provision.sort_order.asc(), Provision.number.asc())
        )
        .unique()
        .scalars()
        .all()
    )

    resolved = [_to_resolved(p, as_of) for p in provisions]
    if q and q.strip():
        needle = q.strip().lower()
        resolved = [
            item
            for item in resolved
            if needle in item.number.lower()
            or needle in item.heading.lower()
            or (item.resolved_version is not None and needle in item.resolved_version.text.lower())
        ]

    amendments = (
        db.execute(
            select(Amendment)
            .where(Amendment.target_act_id == act.id)
            .order_by(Amendment.commencement_date.desc())
        )
        .scalars()
        .all()
    )
    notifications = (
        db.execute(
            select(GazetteNotification)
            .where(GazetteNotification.act_id == act.id)
            .order_by(GazetteNotification.effective_date.desc())
        )
        .scalars()
        .all()
    )
    return ActDetailResponse(
        act=ActSummaryResponse.model_validate(act),
        as_of_date=as_of,
        provisions=resolved,
        amendments=[AmendmentResponse.model_validate(a) for a in amendments],
        notifications=[NotificationResponse.model_validate(n) for n in notifications],
    )


@legal_public_router.get(
    "/constitution/{article_number}",
    response_model=ConstitutionArticleDetailResponse,
    summary="Lookup a specific Constitutional Article with version history",
)
def get_constitution_article(
    article_number: str,
    db: Annotated[Session, Depends(get_db)],
    as_of: date | None = Query(default=None),
) -> ConstitutionArticleDetailResponse:
    """Lookup an Article (e.g. '21', '14', '21A') with date resolution and version history."""
    act = (
        db.execute(
            select(Act)
            .where(Act.kind == ActKind.CONSTITUTION.value, Act.status.in_(VISIBLE_ACT_STATUSES))
            .order_by(Act.created_at.desc())
        )
        .scalars()
        .first()
    )
    if act is None:
        raise AppError(
            code="constitution_not_populated",
            message="No published Constitution record is populated yet.",
            status_code=404,
        )

    normalized = article_number.strip().upper()
    if normalized.startswith("ARTICLE "):
        normalized = normalized.removeprefix("ARTICLE ").strip()

    prov = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(
                Provision.act_id == act.id,
                Provision.kind == ProvisionKind.ARTICLE.value,
                func.upper(Provision.number) == normalized,
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if prov is None:
        raise AppError(
            code="article_not_found",
            message=(
                f"Article {article_number} is not present in the published Constitution corpus."
            ),
            status_code=404,
        )

    amendments = (
        db.execute(
            select(Amendment)
            .where(Amendment.target_act_id == act.id)
            .order_by(Amendment.commencement_date.desc())
        )
        .scalars()
        .all()
    )
    ordered_versions = sorted(prov.versions, key=lambda v: v.version_number)
    return ConstitutionArticleDetailResponse(
        act=ActSummaryResponse.model_validate(act),
        as_of_date=as_of,
        article=_to_resolved(prov, as_of),
        all_versions=[ProvisionVersionResponse.model_validate(v) for v in ordered_versions],
        amendments=[AmendmentResponse.model_validate(a) for a in amendments],
    )


@legal_public_router.get(
    "/legislation",
    response_model=PaginatedActsResponse,
    summary="List published Central and State legislation",
)
def list_legislation(
    db: Annotated[Session, Depends(get_db)],
    kind: ActKind | None = Query(default=None),
    jurisdiction: JurisdictionLevel | None = Query(default=None),
    state: str | None = Query(default=None),
    year: int | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedActsResponse:
    """List verified Acts/Rules/Ordinances excluding unapproved drafts."""
    stmt = select(Act).where(Act.status.in_(VISIBLE_ACT_STATUSES))
    if kind is not None:
        stmt = stmt.where(Act.kind == kind.value)
    if jurisdiction is not None:
        stmt = stmt.where(Act.jurisdiction == jurisdiction.value)
    if state and state.strip():
        stmt = stmt.where(Act.state.ilike(f"%{state.strip()}%"))
    if year is not None:
        stmt = stmt.where(Act.year == year)
    if q and q.strip():
        stmt = stmt.where(Act.short_title.ilike(f"%{q.strip()}%"))

    matching = db.execute(stmt.order_by(Act.year.desc(), Act.short_title.asc())).scalars().all()
    total = len(matching)
    start = (page - 1) * page_size
    return PaginatedActsResponse(
        items=[ActSummaryResponse.model_validate(a) for a in matching[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
    )


@legal_public_router.get(
    "/legislation/{act_id}",
    response_model=ActDetailResponse,
    summary="Get an Act with provisions resolved for optional as_of date",
)
def get_legislation_detail(
    act_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    as_of: date | None = Query(default=None),
    q: str | None = Query(default=None),
) -> ActDetailResponse:
    """Retrieve Act metadata, date-resolved provisions, amendments, and notifications."""
    act = db.execute(
        select(Act).where(Act.id == act_id, Act.status.in_(VISIBLE_ACT_STATUSES))
    ).scalar_one_or_none()
    if act is None:
        raise AppError(code="act_not_found", message="Published Act not found.", status_code=404)

    provisions = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(Provision.act_id == act.id)
            .order_by(Provision.sort_order.asc(), Provision.number.asc())
        )
        .unique()
        .scalars()
        .all()
    )
    resolved = [_to_resolved(p, as_of) for p in provisions]
    if q and q.strip():
        needle = q.strip().lower()
        resolved = [
            item
            for item in resolved
            if needle in item.number.lower()
            or needle in item.heading.lower()
            or (item.resolved_version is not None and needle in item.resolved_version.text.lower())
        ]

    amendments = (
        db.execute(
            select(Amendment)
            .where(Amendment.target_act_id == act.id)
            .order_by(Amendment.commencement_date.desc())
        )
        .scalars()
        .all()
    )
    notifications = (
        db.execute(
            select(GazetteNotification)
            .where(GazetteNotification.act_id == act.id)
            .order_by(GazetteNotification.effective_date.desc())
        )
        .scalars()
        .all()
    )
    return ActDetailResponse(
        act=ActSummaryResponse.model_validate(act),
        as_of_date=as_of,
        provisions=resolved,
        amendments=[AmendmentResponse.model_validate(a) for a in amendments],
        notifications=[NotificationResponse.model_validate(n) for n in notifications],
    )


@legal_public_router.get(
    "/legislation/{act_id}/versions",
    response_model=ActVersionHistoryResponse,
    summary="Inspect complete historical versions across all provisions of an Act",
)
def get_legislation_versions(
    act_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> ActVersionHistoryResponse:
    """Return every provision's full version history and recorded amendments."""
    act = db.execute(
        select(Act).where(Act.id == act_id, Act.status.in_(VISIBLE_ACT_STATUSES))
    ).scalar_one_or_none()
    if act is None:
        raise AppError(code="act_not_found", message="Published Act not found.", status_code=404)

    provisions = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(Provision.act_id == act.id)
            .order_by(Provision.sort_order.asc())
        )
        .unique()
        .scalars()
        .all()
    )
    amendments = (
        db.execute(
            select(Amendment)
            .where(Amendment.target_act_id == act.id)
            .order_by(Amendment.commencement_date.desc())
        )
        .scalars()
        .all()
    )

    history = [
        ProvisionHistoryResponse(
            id=p.id,
            act_id=p.act_id,
            kind=ProvisionKind(p.kind),
            number=p.number,
            heading=p.heading,
            versions=[
                ProvisionVersionResponse.model_validate(v)
                for v in sorted(p.versions, key=lambda ver: ver.version_number)
            ],
        )
        for p in provisions
    ]
    return ActVersionHistoryResponse(
        act=ActSummaryResponse.model_validate(act),
        provisions=history,
        amendments=[AmendmentResponse.model_validate(a) for a in amendments],
    )


@legal_public_router.get(
    "/legislation/{act_id}/provisions/{provision_id}/compare",
    response_model=ProvisionComparisonResponse,
    summary="Compare a provision as it stood on two different dates",
)
def compare_provision_across_dates(
    act_id: uuid.UUID,
    provision_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    from_date: date = Query(...),
    to_date: date = Query(...),
) -> ProvisionComparisonResponse:
    """Compare resolved text of a provision between from_date and to_date."""
    prov = (
        db.execute(
            select(Provision)
            .join(Act, Act.id == Provision.act_id)
            .options(joinedload(Provision.versions))
            .where(
                Provision.id == provision_id,
                Provision.act_id == act_id,
                Act.status.in_(VISIBLE_ACT_STATUSES),
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if prov is None:
        raise AppError(
            code="provision_not_found",
            message="Published provision not found.",
            status_code=404,
        )

    res_from = _to_resolved(prov, from_date)
    res_to = _to_resolved(prov, to_date)
    txt_from = res_from.resolved_version.text if res_from.resolved_version else None
    txt_to = res_to.resolved_version.text if res_to.resolved_version else None
    return ProvisionComparisonResponse(
        provision_id=prov.id,
        number=prov.number,
        heading=prov.heading,
        from_date=from_date,
        to_date=to_date,
        from_resolution=res_from,
        to_resolution=res_to,
        text_changed=txt_from != txt_to,
    )


@legal_public_router.get(
    "/amendments",
    response_model=PaginatedAmendmentsResponse,
    summary="List recorded statutory and constitutional amendments",
)
def list_amendments(
    db: Annotated[Session, Depends(get_db)],
    act_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedAmendmentsResponse:
    """Return amendments attached to published Acts."""
    stmt = (
        select(Amendment)
        .join(Act, Act.id == Amendment.target_act_id)
        .where(Act.status.in_(VISIBLE_ACT_STATUSES))
    )
    if act_id is not None:
        stmt = stmt.where(Amendment.target_act_id == act_id)

    rows = db.execute(stmt.order_by(Amendment.commencement_date.desc())).scalars().all()
    total = len(rows)
    start = (page - 1) * page_size
    return PaginatedAmendmentsResponse(
        items=[AmendmentResponse.model_validate(a) for a in rows[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
    )


@legal_public_router.get(
    "/legal/criminal-code-check",
    response_model=CriminalCodeCheckResponse,
    summary="Check applicable criminal code regime around the 1 July 2024 transition",
)
def check_criminal_code_regime(
    event_date: date | None = Query(default=None),
) -> CriminalCodeCheckResponse:
    """Select IPC/CrPC/IEA vs BNS/BNSS/BSA using event_date; prompts if omitted."""
    assessment = assess_criminal_code_regime(event_date)
    return CriminalCodeCheckResponse(
        event_date=assessment.event_date,
        regime=assessment.regime,
        applicable_codes=assessment.applicable_codes,
        superseded_codes=assessment.superseded_codes,
        transition_date=assessment.transition_date,
        guidance=assessment.guidance,
        requires_event_date=assessment.requires_event_date,
    )


@legal_admin_router.post(
    "/acts",
    response_model=ActSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a Constitution or Legislation Act record (admin only)",
)
def admin_create_act(
    payload: ActCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> ActSummaryResponse:
    """Create a structured Act record with separate enactment/assent/commencement/repeal dates."""
    act = create_act_with_provisions(
        db,
        actor_id=actor.id,
        short_title=payload.short_title,
        act_number=payload.act_number,
        year=payload.year,
        kind=payload.kind,
        jurisdiction=payload.jurisdiction,
        state=payload.state,
        enactment_date=payload.enactment_date,
        assent_date=payload.assent_date,
        publication_date=payload.publication_date,
        commencement_date=payload.commencement_date,
        repeal_date=payload.repeal_date,
        official_source_url=payload.official_source_url,
        status=payload.status,
        document_id=payload.document_id,
        request_id=_request_id(request),
    )
    return ActSummaryResponse.model_validate(act)


@legal_admin_router.post(
    "/parse-document/{document_id}",
    response_model=ParseDocumentToActResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Parse an approved ingested document into structured Articles or Sections",
)
def admin_parse_document_to_act(
    document_id: uuid.UUID,
    payload: ParseDocumentToActRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> ParseDocumentToActResponse:
    """Parse an approved Document into Act, Provision, and ProvisionVersion records."""
    act, count, warnings = parse_document_into_act(
        db,
        actor_id=actor.id,
        document_id=document_id,
        short_title=payload.short_title,
        act_number=payload.act_number,
        year=payload.year,
        kind=payload.kind,
        jurisdiction=payload.jurisdiction,
        state=payload.state,
        commencement_date=payload.commencement_date,
        repeal_date=payload.repeal_date,
        official_source_url=payload.official_source_url,
        publish=payload.publish,
        request_id=_request_id(request),
    )
    return ParseDocumentToActResponse(
        act=ActSummaryResponse.model_validate(act),
        provisions_created=count,
        warnings=warnings,
    )


@legal_admin_router.post(
    "/acts/{act_id}/provisions",
    response_model=ResolvedProvisionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a structured Article/Section/Proviso with its initial version",
)
def admin_add_provision(
    act_id: uuid.UUID,
    payload: ProvisionCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> ResolvedProvisionResponse:
    """Add a provision node and initial version to an Act."""
    prov, ver = add_provision_and_initial_version(
        db,
        actor_id=actor.id,
        act_id=act_id,
        kind=payload.kind,
        number=payload.number,
        heading=payload.heading,
        text=payload.text,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        parent_id=payload.parent_id,
        sort_order=payload.sort_order,
        change_note=payload.change_note,
        penalty_metadata=payload.penalty_metadata,
        request_id=_request_id(request),
    )
    return ResolvedProvisionResponse(
        id=prov.id,
        act_id=prov.act_id,
        kind=ProvisionKind(prov.kind),
        number=prov.number,
        heading=prov.heading,
        parent_id=prov.parent_id,
        sort_order=prov.sort_order,
        historical_status="initial_version",
        date_warning=None,
        resolved_version=ProvisionVersionResponse.model_validate(ver),
    )


@legal_admin_router.post(
    "/provisions/{provision_id}/versions",
    response_model=ProvisionVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Append a new historical/amending version without overwriting prior text",
)
def admin_add_provision_version(
    provision_id: uuid.UUID,
    payload: ProvisionVersionCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> ProvisionVersionResponse:
    """Append a dated ProvisionVersion and close prior open-ended version intervals."""
    ver = add_new_provision_version(
        db,
        actor_id=actor.id,
        provision_id=provision_id,
        text=payload.text,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        amended_by_document_id=payload.amended_by_document_id,
        change_note=payload.change_note,
        penalty_metadata=payload.penalty_metadata,
        request_id=_request_id(request),
    )
    return ProvisionVersionResponse.model_validate(ver)


@legal_admin_router.post(
    "/amendments",
    response_model=AmendmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a constitutional or statutory amendment",
)
def admin_create_amendment(
    payload: AmendmentCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> AmendmentResponse:
    """Record an amendment linked to a target Act."""
    amendment = create_amendment_record(
        db,
        actor_id=actor.id,
        target_act_id=payload.target_act_id,
        title=payload.title,
        amending_act_number=payload.amending_act_number,
        enactment_date=payload.enactment_date,
        commencement_date=payload.commencement_date,
        summary=payload.summary,
        affected_provisions=payload.affected_provisions,
        amending_document_id=payload.amending_document_id,
        request_id=_request_id(request),
    )
    return AmendmentResponse.model_validate(amendment)


@legal_admin_router.post(
    "/notifications",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a Gazette notification",
)
def admin_create_notification(
    payload: NotificationCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> NotificationResponse:
    """Record a Gazette notification establishing commencement or rules."""
    notif = create_notification_record(
        db,
        actor_id=actor.id,
        act_id=payload.act_id,
        document_id=payload.document_id,
        notification_number=payload.notification_number,
        title=payload.title,
        issued_by=payload.issued_by,
        publication_date=payload.publication_date,
        effective_date=payload.effective_date,
        summary=payload.summary,
        official_url=payload.official_url,
        request_id=_request_id(request),
    )
    return NotificationResponse.model_validate(notif)
