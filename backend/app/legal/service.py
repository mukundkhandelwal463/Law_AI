"""Legislation and Constitution business logic, date-aware lookup, and criminal code rules."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.core.errors import AppError
from app.ingestion.models import Document
from app.legal.models import (
    VISIBLE_ACT_STATUSES,
    Act,
    ActKind,
    ActStatus,
    Amendment,
    GazetteNotification,
    JurisdictionLevel,
    Provision,
    ProvisionKind,
    ProvisionVersion,
)
from app.legal.parser import ParsedProvision, parse_legal_structure

NEW_CRIMINAL_CODES_COMMENCEMENT = date(2024, 7, 1)


@dataclass(frozen=True)
class VersionResolution:
    """Result of resolving a provision's text for an optional query date."""

    version: ProvisionVersion | None
    historical_status: str
    warning: str | None


@dataclass(frozen=True)
class CriminalCodeRegimeAssessment:
    """Deterministic assessment of legacy IPC/CrPC/IEA vs BNS/BNSS/BSA 2023."""

    event_date: date | None
    regime: str
    applicable_codes: list[str]
    superseded_codes: list[str]
    transition_date: date
    guidance: str
    requires_event_date: bool


def assess_criminal_code_regime(event_date: date | None) -> CriminalCodeRegimeAssessment:
    """Determine applicable criminal law regime based on the 1 July 2024 commencement date."""
    if event_date is None:
        return CriminalCodeRegimeAssessment(
            event_date=None,
            regime="date_required",
            applicable_codes=[],
            superseded_codes=[],
            transition_date=NEW_CRIMINAL_CODES_COMMENCEMENT,
            guidance=(
                "Event/offence date is required because Bharatiya Nyaya Sanhita (BNS), "
                "BNSS, and BSA took effect on 2024-07-01. Supply event_date to choose "
                "between legacy codes (IPC/CrPC/IEA) and new codes."
            ),
            requires_event_date=True,
        )

    if event_date < NEW_CRIMINAL_CODES_COMMENCEMENT:
        return CriminalCodeRegimeAssessment(
            event_date=event_date,
            regime="legacy_codes",
            applicable_codes=[
                "Indian Penal Code, 1860 (IPC)",
                "Code of Criminal Procedure, 1973 (CrPC)",
                "Indian Evidence Act, 1872 (IEA)",
            ],
            superseded_codes=[
                "Bharatiya Nyaya Sanhita, 2023 (BNS)",
                "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
                "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
            ],
            transition_date=NEW_CRIMINAL_CODES_COMMENCEMENT,
            guidance=(
                f"For events prior to 2024-07-01 ({event_date.isoformat()}), substantive criminal "
                "liability generally follows IPC 1860, while procedural transition may depend on "
                "savings provisions under BNSS Section 531."
            ),
            requires_event_date=False,
        )

    return CriminalCodeRegimeAssessment(
        event_date=event_date,
        regime="new_codes",
        applicable_codes=[
            "Bharatiya Nyaya Sanhita, 2023 (BNS)",
            "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
            "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
        ],
        superseded_codes=[
            "Indian Penal Code, 1860 (IPC)",
            "Code of Criminal Procedure, 1973 (CrPC)",
            "Indian Evidence Act, 1872 (IEA)",
        ],
        transition_date=NEW_CRIMINAL_CODES_COMMENCEMENT,
        guidance=(
            f"For events on or after 2024-07-01 ({event_date.isoformat()}), the new criminal "
            "codes (BNS, BNSS, BSA 2023) apply."
        ),
        requires_event_date=False,
    )


def resolve_provision_version(
    versions: list[ProvisionVersion],
    as_of_date: date | None,
) -> VersionResolution:
    """Resolve the active ProvisionVersion for as_of_date using [effective_from, effective_to)."""
    if not versions:
        return VersionResolution(
            version=None,
            historical_status="missing_historical_version",
            warning="No verified text versions are recorded for this provision.",
        )

    ordered = sorted(versions, key=lambda v: v.version_number)
    if as_of_date is None:
        current = ordered[-1]
        return VersionResolution(
            version=current,
            historical_status="current_unfiltered",
            warning=(
                "No query/event date provided; displaying latest recorded version. "
                "Specify as_of date to verify historical law."
            ),
        )

    matches: list[ProvisionVersion] = []
    for ver in ordered:
        from_ok = ver.effective_from is None or ver.effective_from <= as_of_date
        to_ok = ver.effective_to is None or as_of_date < ver.effective_to
        if from_ok and to_ok:
            matches.append(ver)

    if matches:
        selected = matches[-1]
        return VersionResolution(
            version=selected,
            historical_status="resolved_as_of_date",
            warning=None,
        )

    dated_starts = [v.effective_from for v in ordered if v.effective_from is not None]
    earliest = min(dated_starts).isoformat() if dated_starts else "unknown"
    return VersionResolution(
        version=None,
        historical_status="missing_historical_version",
        warning=(
            f"No verified version exists for {as_of_date.isoformat()} "
            f"(earliest recorded effective_from: {earliest})."
        ),
    )


def create_act_with_provisions(
    db: Session,
    *,
    actor_id: uuid.UUID,
    short_title: str,
    act_number: str | None,
    year: int,
    kind: ActKind,
    jurisdiction: JurisdictionLevel,
    state: str | None,
    enactment_date: date | None,
    assent_date: date | None,
    publication_date: date | None,
    commencement_date: date | None,
    repeal_date: date | None,
    official_source_url: str | None,
    status: ActStatus,
    document_id: uuid.UUID | None = None,
    request_id: str = "unknown",
) -> Act:
    """Create a structured Constitution or Legislation record."""
    if document_id is not None:
        doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
        if doc is None:
            raise AppError(
                code="document_not_found",
                message="Source document not found.",
                status_code=404,
            )

    act = Act(
        document_id=document_id,
        short_title=short_title.strip(),
        act_number=act_number.strip() if act_number else None,
        year=year,
        kind=kind.value,
        jurisdiction=jurisdiction.value,
        state=state.strip() if state else None,
        enactment_date=enactment_date,
        assent_date=assent_date,
        publication_date=publication_date,
        commencement_date=commencement_date,
        repeal_date=repeal_date,
        official_source_url=official_source_url.strip() if official_source_url else None,
        status=status.value,
    )
    db.add(act)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.act_created",
        entity="act",
        entity_id=str(act.id),
        after={"short_title": act.short_title, "kind": act.kind, "status": act.status},
        request_id=request_id,
    )
    db.commit()
    db.refresh(act)
    return act


def _persist_parsed_nodes(
    db: Session,
    *,
    act: Act,
    parsed_nodes: list[ParsedProvision],
    effective_from: date | None,
    effective_to: date | None,
    source_document_id: uuid.UUID | None,
) -> int:
    container_ids: dict[str, uuid.UUID] = {}
    created_count = 0

    for node in parsed_nodes:
        parent_id = container_ids.get(node.parent_key) if node.parent_key else None
        prov = Provision(
            act_id=act.id,
            kind=node.kind.value,
            number=node.number,
            heading=node.heading,
            parent_id=parent_id,
            sort_order=node.sort_order,
        )
        db.add(prov)
        db.flush()
        created_count += 1

        if node.kind == ProvisionKind.PART:
            container_ids[f"part:{node.number}"] = prov.id
        elif node.kind == ProvisionKind.CHAPTER:
            container_ids[f"chapter:{node.number}"] = prov.id

        db.add(
            ProvisionVersion(
                provision_id=prov.id,
                version_number=1,
                text=node.text,
                effective_from=effective_from,
                effective_to=effective_to,
                amended_by_document_id=source_document_id,
                change_note="Initial structured parse",
                status="published" if act.status in VISIBLE_ACT_STATUSES else "in_review",
            )
        )

        for child in node.children:
            child_prov = Provision(
                act_id=act.id,
                kind=child.kind.value,
                number=child.number,
                heading=child.heading,
                parent_id=prov.id,
                sort_order=child.sort_order,
            )
            db.add(child_prov)
            db.flush()
            created_count += 1
            db.add(
                ProvisionVersion(
                    provision_id=child_prov.id,
                    version_number=1,
                    text=child.text,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    amended_by_document_id=source_document_id,
                    change_note="Initial structured child node",
                    status="published" if act.status in VISIBLE_ACT_STATUSES else "in_review",
                )
            )

    return created_count


def parse_document_into_act(
    db: Session,
    *,
    actor_id: uuid.UUID,
    document_id: uuid.UUID,
    short_title: str,
    act_number: str | None,
    year: int,
    kind: ActKind,
    jurisdiction: JurisdictionLevel,
    state: str | None,
    commencement_date: date | None,
    repeal_date: date | None,
    official_source_url: str | None,
    publish: bool,
    request_id: str = "unknown",
) -> tuple[Act, int, list[str]]:
    """Parse an approved Document's extracted text into structured Act & Provisions."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)
    if doc.status not in ("approved", "published"):
        raise AppError(
            code="document_not_approved",
            message="Only approved or published documents may be structured into legislation.",
            status_code=409,
        )
    if not (doc.extracted_text and doc.extracted_text.strip()):
        raise AppError(
            code="missing_extracted_text",
            message="Document has no extracted text to parse.",
            status_code=400,
        )

    parsed = parse_legal_structure(doc.extracted_text, kind)
    act_status = ActStatus.PUBLISHED if publish else ActStatus.IN_REVIEW
    if repeal_date is not None and publish:
        act_status = ActStatus.REPEALED

    act = Act(
        document_id=doc.id,
        short_title=short_title.strip(),
        act_number=act_number.strip() if act_number else None,
        year=year,
        kind=kind.value,
        jurisdiction=jurisdiction.value,
        state=state.strip() if state else None,
        commencement_date=commencement_date,
        repeal_date=repeal_date,
        official_source_url=official_source_url or doc.source_url,
        status=act_status.value,
    )
    db.add(act)
    db.flush()

    created_count = _persist_parsed_nodes(
        db,
        act=act,
        parsed_nodes=parsed.provisions,
        effective_from=commencement_date,
        effective_to=repeal_date,
        source_document_id=doc.id,
    )
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.document_parsed_to_act",
        entity="act",
        entity_id=str(act.id),
        after={
            "document_id": str(doc.id),
            "provisions_created": created_count,
            "warnings": parsed.warnings,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(act)
    return act, created_count, parsed.warnings


def add_provision_and_initial_version(
    db: Session,
    *,
    actor_id: uuid.UUID,
    act_id: uuid.UUID,
    kind: ProvisionKind,
    number: str,
    heading: str,
    text: str,
    effective_from: date | None,
    effective_to: date | None,
    parent_id: uuid.UUID | None = None,
    sort_order: int = 0,
    change_note: str | None = None,
    penalty_metadata: dict[str, Any] | None = None,
    request_id: str = "unknown",
) -> tuple[Provision, ProvisionVersion]:
    """Create a Provision with its first ProvisionVersion on an existing Act."""
    act = db.execute(select(Act).where(Act.id == act_id)).scalar_one_or_none()
    if act is None:
        raise AppError(code="act_not_found", message="Act not found.", status_code=404)

    prov = Provision(
        act_id=act.id,
        kind=kind.value,
        number=number.strip(),
        heading=heading.strip(),
        parent_id=parent_id,
        sort_order=sort_order,
    )
    db.add(prov)
    db.flush()

    ver = ProvisionVersion(
        provision_id=prov.id,
        version_number=1,
        text=text.strip(),
        effective_from=effective_from,
        effective_to=effective_to,
        change_note=change_note,
        status="published" if act.status in VISIBLE_ACT_STATUSES else "in_review",
        penalty_metadata=penalty_metadata,
    )
    db.add(ver)
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.provision_created",
        entity="provision",
        entity_id=str(prov.id),
        after={"act_id": str(act.id), "kind": prov.kind, "number": prov.number},
        request_id=request_id,
    )
    db.commit()
    db.refresh(prov)
    db.refresh(ver)
    return prov, ver


def add_new_provision_version(
    db: Session,
    *,
    actor_id: uuid.UUID,
    provision_id: uuid.UUID,
    text: str,
    effective_from: date,
    effective_to: date | None = None,
    amended_by_document_id: uuid.UUID | None = None,
    change_note: str | None = None,
    penalty_metadata: dict[str, Any] | None = None,
    request_id: str = "unknown",
) -> ProvisionVersion:
    """Append a new historical/amending version without overwriting prior versions."""
    prov = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(Provision.id == provision_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if prov is None:
        raise AppError(code="provision_not_found", message="Provision not found.", status_code=404)

    existing_versions = sorted(prov.versions, key=lambda v: v.version_number)
    next_num = (existing_versions[-1].version_number + 1) if existing_versions else 1

    # Close any prior open-ended version strictly before effective_from to preserve [from, to).
    for prior in existing_versions:
        if prior.effective_to is None and (
            prior.effective_from is None or prior.effective_from < effective_from
        ):
            prior.effective_to = effective_from

    new_ver = ProvisionVersion(
        provision_id=prov.id,
        version_number=next_num,
        text=text.strip(),
        effective_from=effective_from,
        effective_to=effective_to,
        amended_by_document_id=amended_by_document_id,
        change_note=change_note,
        status="published",
        penalty_metadata=penalty_metadata,
    )
    db.add(new_ver)
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.provision_version_added",
        entity="provision_version",
        entity_id=str(prov.id),
        after={
            "version_number": next_num,
            "effective_from": effective_from.isoformat(),
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(new_ver)
    return new_ver


def create_amendment_record(
    db: Session,
    *,
    actor_id: uuid.UUID,
    target_act_id: uuid.UUID,
    title: str,
    amending_act_number: str | None,
    enactment_date: date | None,
    commencement_date: date | None,
    summary: str | None,
    affected_provisions: list[str] | None,
    amending_document_id: uuid.UUID | None = None,
    request_id: str = "unknown",
) -> Amendment:
    """Record a constitutional or statutory amendment."""
    act = db.execute(select(Act).where(Act.id == target_act_id)).scalar_one_or_none()
    if act is None:
        raise AppError(code="act_not_found", message="Target Act not found.", status_code=404)

    amendment = Amendment(
        target_act_id=act.id,
        amending_document_id=amending_document_id,
        title=title.strip(),
        amending_act_number=amending_act_number.strip() if amending_act_number else None,
        enactment_date=enactment_date,
        commencement_date=commencement_date,
        summary=summary.strip() if summary else None,
        affected_provisions=affected_provisions,
    )
    db.add(amendment)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.amendment_created",
        entity="amendment",
        entity_id=str(amendment.id),
        after={"target_act_id": str(act.id), "title": amendment.title},
        request_id=request_id,
    )
    db.commit()
    db.refresh(amendment)
    return amendment


def create_notification_record(
    db: Session,
    *,
    actor_id: uuid.UUID,
    act_id: uuid.UUID | None,
    document_id: uuid.UUID | None,
    notification_number: str,
    title: str,
    issued_by: str,
    publication_date: date | None,
    effective_date: date | None,
    summary: str | None,
    official_url: str | None,
    request_id: str = "unknown",
) -> GazetteNotification:
    """Record an official Gazette notification."""
    notification = GazetteNotification(
        act_id=act_id,
        document_id=document_id,
        notification_number=notification_number.strip(),
        title=title.strip(),
        issued_by=issued_by.strip(),
        publication_date=publication_date,
        effective_date=effective_date,
        summary=summary.strip() if summary else None,
        official_url=official_url.strip() if official_url else None,
    )
    db.add(notification)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.notification_created",
        entity="notification",
        entity_id=str(notification.id),
        after={"notification_number": notification.notification_number},
        request_id=request_id,
    )
    db.commit()
    db.refresh(notification)
    return notification
