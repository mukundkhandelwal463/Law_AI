"""Idempotent fictional demo corpus & workspace seeder for staging/evaluation only."""

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User, UserRole, UserStatus
from app.auth.security import hash_password
from app.cases.models import CaseCategory, CaseWorkspace
from app.core.adapters import EmbeddingProvider, VectorStore
from app.core.config import Settings
from app.ingestion.models import (
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    Source,
    SourceKind,
)
from app.judgments.models import Court, CourtLevel, Judgment, JudgmentParagraph
from app.legal.models import (
    Act,
    ActKind,
    ActStatus,
    JurisdictionLevel,
    Provision,
    ProvisionKind,
    ProvisionVersion,
)
from app.rag.indexer import reindex_document


@dataclass(frozen=True)
class DemoSeedSummary:
    """Result returned by seed_fictional_demo_data."""

    created_documents: int
    created_chunks: int
    demo_user_email: str
    demo_case_title: str


def seed_fictional_demo_data(
    db: Session,
    *,
    settings: Settings,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
) -> DemoSeedSummary:
    """Populate clearly fictional Constitution/Act/Judgment/Case records (never in production)."""
    if settings.APP_ENV == "production":
        raise RuntimeError("Fictional demo seeding is blocked when APP_ENV=production.")

    source = db.execute(
        select(Source).where(Source.name == "BharatLaw Fictional Demo Authority")
    ).scalar_one_or_none()
    if source is None:
        source = Source(
            name="BharatLaw Fictional Demo Authority",
            source_kind=SourceKind.OFFICIAL.value,
            base_url="https://demo.bharatlaw.local",
            licence="Fictional Evaluation Corpus Only",
            requires_permission_record=False,
            is_active=True,
        )
        db.add(source)
        db.flush()

    created_docs = 0
    created_chunks = 0

    def _ensure_doc_and_chunks(
        doc_type: DocumentType,
        title: str,
        text: str,
        index_after: bool = True,
    ) -> Document:
        nonlocal created_docs, created_chunks
        existing_doc = db.execute(
            select(Document).where(Document.title == title)
        ).scalar_one_or_none()
        if existing_doc is not None:
            return existing_doc
        digest = hashlib.sha256(f"{title}:{text}".encode()).hexdigest()
        now_ts = datetime.now(UTC)
        doc = Document(
            source_id=source.id,
            doc_type=doc_type.value,
            authority_level=AuthorityLevel.PRIMARY.value,
            title=title,
            original_filename=f"{digest[:12]}.txt",
            mime_type="text/plain",
            file_key=f"demo/{digest[:12]}.txt",
            file_size_bytes=len(text.encode("utf-8")),
            sha256=digest,
            retrieved_at=now_ts,
            status=DocumentStatus.PUBLISHED.value,
            language="en",
            extracted_text=text,
            published_at=now_ts,
        )
        db.add(doc)
        db.commit()
        created_docs += 1
        if index_after:
            created_chunks += asyncio.run(
                reindex_document(
                    db,
                    document_id=doc.id,
                    embedder=embedder,
                    vector_store=vector_store,
                    request_id="seed-demo",
                )
            )
        return doc

    # 1. Sample Constitutional Article & BNS Provision
    art_doc = _ensure_doc_and_chunks(
        DocumentType.CONSTITUTION,
        "Constitution of India (Demo Evaluation Text)",
        "Article 21: Protection of life and personal liberty. No person shall be deprived of "
        "his life or personal liberty except according to procedure established by law.",
    )

    if (
        db.execute(
            select(Act).where(Act.short_title == "Bharatiya Nyaya Sanhita (Demo)")
        ).scalar_one_or_none()
        is None
    ):
        bns_doc = _ensure_doc_and_chunks(
            DocumentType.LEGISLATION,
            "Bharatiya Nyaya Sanhita, 2023 (Demo Sample)",
            "Section 318: Cheating. Whoever, by deceiving any person, fraudulently or "
            "dishonestly induces the person so deceived to deliver any property.",
            index_after=False,
        )
        act = Act(
            document_id=bns_doc.id,
            short_title="Bharatiya Nyaya Sanhita (Demo)",
            act_number="45 of 2023 (Demo)",
            year=2023,
            kind=ActKind.CENTRAL_ACT.value,
            jurisdiction=JurisdictionLevel.CENTRAL.value,
            status=ActStatus.PUBLISHED.value,
            commencement_date=date(2024, 7, 1),
        )
        db.add(act)
        db.flush()
        prov = Provision(
            act_id=act.id,
            kind=ProvisionKind.SECTION.value,
            number="318",
            heading="Cheating (Demo)",
            sort_order=1,
        )
        db.add(prov)
        db.flush()
        db.add(
            ProvisionVersion(
                provision_id=prov.id,
                version_number=1,
                text=(
                    "Section 318 BNS: Cheating punishable up to 3 years imprisonment, or fine, "
                    "or both under non-aggravated demo clause."
                ),
                effective_from=date(2024, 7, 1),
                status="in_force",
                penalty_metadata={
                    "max_imprisonment_months": 36,
                    "min_imprisonment_months": 0,
                    "max_fine_inr": 50000,
                    "bail_category": "non_bailable_or_conditional_demo",
                },
            )
        )
        db.commit()
        created_chunks += asyncio.run(
            reindex_document(
                db,
                document_id=bns_doc.id,
                embedder=embedder,
                vector_store=vector_store,
                request_id="seed-demo",
            )
        )

    # 2. Fictional SC Court & Judgment
    court = db.execute(select(Court).where(Court.short_code == "SC_DEMO")).scalar_one_or_none()
    if court is None:
        court = Court(
            name="Supreme Court of India (Demo Fixture)",
            short_code="SC_DEMO",
            level=CourtLevel.SUPREME_COURT.value,
            binding_scope="Fictional demo precedent fixture",
        )
        db.add(court)
        db.flush()

    if (
        db.execute(
            select(Judgment).where(Judgment.neutral_citation == "2024 DEMO 101")
        ).scalar_one_or_none()
        is None
    ):
        j1_doc = _ensure_doc_and_chunks(
            DocumentType.JUDGMENT,
            "Fictional Appellant v. Fictional State (Bail Allowed Demo)",
            "[1] Article 21 personal liberty safeguards against mechanical pre-trial detention.\n"
            "[2] Appeal allowed and anticipatory bail granted.",
            index_after=False,
        )
        j1 = Judgment(
            document_id=j1_doc.id,
            court_id=court.id,
            case_title="Fictional Appellant v. Fictional State (Demo)",
            case_number="Crl.A. DEMO 101/2024",
            neutral_citation="2024 DEMO 101",
            decision_date=date(2024, 9, 10),
            disposal="Allowed - Bail Granted",
            sections_referenced=["318"],
            articles_referenced=["21"],
            verification_status="published",
        )
        db.add(j1)
        db.flush()
        db.add(
            JudgmentParagraph(
                judgment_id=j1.id,
                para_number=1,
                text=(
                    "Article 21 requires reasoned custody necessity before refusal of bail "
                    "(Fictional Demo Judgment)."
                ),
            )
        )
        db.commit()
        created_chunks += asyncio.run(
            reindex_document(
                db,
                document_id=j1_doc.id,
                embedder=embedder,
                vector_store=vector_store,
                request_id="seed-demo",
            )
        )

    # 3. Demo verified advocate user + sample private workspace
    demo_email = "demo.advocate@bharatlaw.local"
    user = db.execute(select(User).where(User.email == demo_email)).scalar_one_or_none()
    now = datetime.now(UTC)
    if user is None:
        user = User(
            email=demo_email,
            full_name="Fictional Demo Advocate",
            password_hash=hash_password("DemoOnlyPass123!"),
            role=UserRole.ADVOCATE.value,
            status=UserStatus.ACTIVE.value,
            email_verified_at=now,
            accepted_online_notice_at=now,
        )
        db.add(user)
        db.flush()

    demo_title = "Fictional Demo Bail & Notice Workspace"
    if (
        db.execute(
            select(CaseWorkspace).where(
                CaseWorkspace.owner_id == user.id,
                CaseWorkspace.title == demo_title,
            )
        ).scalar_one_or_none()
        is None
    ):
        db.add(
            CaseWorkspace(
                owner_id=user.id,
                title=demo_title,
                category=CaseCategory.CRIMINAL.value,
                user_role="accused",
                court_name="Bombay High Court (Demo)",
                state="Maharashtra",
                incident_date=date(2024, 8, 15),
                summary=(
                    "Fictional evaluation workspace comparing Section 318 BNS bail notice timing "
                    f"against {art_doc.title}."
                ),
                relief_sought="Anticipatory Bail",
            )
        )

    db.commit()
    return DemoSeedSummary(
        created_documents=created_docs,
        created_chunks=created_chunks,
        demo_user_email=demo_email,
        demo_case_title=demo_title,
    )
