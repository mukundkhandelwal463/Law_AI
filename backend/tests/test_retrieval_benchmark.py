"""Phase 5 tests: structure chunking, hybrid FTS+vector RRF search, temporal & benchmark."""

import hashlib
import json
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

from app.auth.email_service import DevOutboxEmailAdapter
from app.auth.models import UserRole
from app.cli import main as cli_main
from app.cli import seed_admin_user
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
from app.rag.chunker import build_chunks_for_document
from app.rag.embeddings import get_embedding_provider
from app.rag.models import Chunk, IndexStatus
from app.rag.vector_store import _LOCAL_VECTOR_STORE_SINGLETON, InMemoryVectorStore
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker


def _login_admin(client: TestClient, db: Session) -> dict[str, str]:
    seed_admin_user(
        db,
        email="rag_admin@example.org",
        full_name="RAG Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "rag_admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def _signup_verify_and_login_user(
    client: TestClient,
    outbox: DevOutboxEmailAdapter,
    *,
    email: str = "rag_citizen@example.org",
    password: str = "CitizenStrongPass123",
) -> dict[str, str]:
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "full_name": "Rag Citizen",
            "password": password,
            "role": "user",
            "accepted_online_notice": True,
        },
    )
    assert signup.status_code == 201
    token = outbox.messages[-1].token
    verify = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify.status_code == 200
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"X-CSRF-Token": login.json()["csrf_token"]}


def _make_source(db: Session, *, name: str, kind: SourceKind) -> Source:
    src = Source(
        name=name,
        source_kind=kind.value,
        base_url="https://example.gov.in",
        licence="Government Open Legal Data",
        requires_permission_record=False,
        is_active=True,
    )
    db.add(src)
    db.flush()
    return src


def _make_document(
    db: Session,
    *,
    source: Source,
    doc_type: DocumentType,
    title: str,
    text: str,
    status: DocumentStatus = DocumentStatus.PUBLISHED,
    supersedes_document_id: uuid.UUID | None = None,
) -> Document:
    authority = (
        AuthorityLevel.SECONDARY.value
        if doc_type in (DocumentType.BOOK, DocumentType.COMMENTARY, DocumentType.ACADEMIC_PAPER)
        else AuthorityLevel.PRIMARY.value
    )
    unique_seed = f"{title}:{uuid.uuid4()}".encode()
    doc = Document(
        source_id=source.id,
        doc_type=doc_type.value,
        authority_level=authority,
        title=title,
        language="en",
        original_filename=f"{uuid.uuid4().hex[:8]}.pdf",
        mime_type="application/pdf",
        file_size_bytes=max(128, len(text.encode("utf-8"))),
        file_key=f"corpus/{uuid.uuid4().hex}.pdf",
        sha256=hashlib.sha256(unique_seed).hexdigest(),
        source_url="https://example.gov.in/doc",
        retrieved_at=datetime.now(UTC),
        status=status.value,
        extracted_text=text,
        supersedes_document_id=supersedes_document_id,
    )
    db.add(doc)
    db.flush()
    return doc


def _seed_benchmark_corpus(db: Session) -> dict[str, Document]:
    """Seed approved corpus covering retrieval_eval_v1.json plus secondary commentary."""
    official_src = _make_source(db, name="Official Corpus Registry", kind=SourceKind.OFFICIAL)
    book_src = _make_source(db, name="Licensed Legal Treatise", kind=SourceKind.LICENSED_BOOK)

    # 1. Constitution of India — Article 21
    const_doc = _make_document(
        db,
        source=official_src,
        doc_type=DocumentType.CONSTITUTION,
        title="Constitution of India (Official Text)",
        text="Article 21. Protection of life and personal liberty.",
    )
    const_act = Act(
        document_id=const_doc.id,
        short_title="Constitution of India",
        year=1950,
        kind=ActKind.CONSTITUTION.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        commencement_date=date(1950, 1, 26),
        status=ActStatus.PUBLISHED.value,
    )
    db.add(const_act)
    db.flush()

    art21 = Provision(
        act_id=const_act.id,
        kind=ProvisionKind.ARTICLE.value,
        number="21",
        heading="Protection of life and personal liberty",
        sort_order=1,
    )
    db.add(art21)
    db.flush()
    db.add(
        ProvisionVersion(
            provision_id=art21.id,
            version_number=1,
            text=(
                "No person shall be deprived of his life or personal liberty "
                "except according to procedure established by law."
            ),
            effective_from=date(1950, 1, 26),
            effective_to=None,
            status="published",
        )
    )

    # Secondary Commentary discussing Article 21 (must always rank AFTER primary authority)
    commentary_doc = _make_document(
        db,
        source=book_src,
        doc_type=DocumentType.COMMENTARY,
        title="Textbook Commentary on Constitutional Liberties",
        text=(
            "[Page 12]\n"
            "Article 21 protection of life and personal liberty is explained by commentators as "
            "a foundational guarantee against arbitrary deprivation of life or personal liberty "
            "without fair procedure established by law."
        ),
    )

    # 2. Sample Central Act with historical 1980 -> 2015 amendment versions of Section 10
    hist_doc = _make_document(
        db,
        source=official_src,
        doc_type=DocumentType.LEGISLATION,
        title="Sample Regulatory Penalty Act, 1980",
        text="Section 10. Penalty for breach.",
    )
    hist_act = Act(
        document_id=hist_doc.id,
        short_title="Sample Regulatory Penalty Act, 1980",
        year=1980,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        commencement_date=date(1980, 1, 1),
        status=ActStatus.PUBLISHED.value,
    )
    db.add(hist_act)
    db.flush()

    sec10 = Provision(
        act_id=hist_act.id,
        kind=ProvisionKind.SECTION.value,
        number="10",
        heading="Penalty for breach",
        sort_order=1,
    )
    db.add(sec10)
    db.flush()
    db.add_all(
        [
            ProvisionVersion(
                provision_id=sec10.id,
                version_number=1,
                text=(
                    "Section 10 penalty for breach: Whoever contravenes any statutory order "
                    "shall be punishable with fine extending to five hundred rupees."
                ),
                effective_from=date(1980, 1, 1),
                effective_to=date(2015, 5, 1),
                status="published",
            ),
            ProvisionVersion(
                provision_id=sec10.id,
                version_number=2,
                text=(
                    "Section 10 penalty for breach: Whoever contravenes any statutory order "
                    "shall be punishable with fine extending to ten thousand rupees."
                ),
                effective_from=date(2015, 5, 1),
                effective_to=None,
                status="published",
            ),
        ]
    )

    # 3. IPC Section 420 (pre-2024-07-01) and BNS Section 318 (on/after 2024-07-01)
    ipc_doc = _make_document(
        db,
        source=official_src,
        doc_type=DocumentType.LEGISLATION,
        title="Indian Penal Code, 1860",
        text="Section 420. Cheating and dishonestly inducing delivery of property.",
    )
    ipc_act = Act(
        document_id=ipc_doc.id,
        short_title="Indian Penal Code, 1860",
        year=1860,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        commencement_date=date(1862, 1, 1),
        repeal_date=date(2024, 7, 1),
        status=ActStatus.REPEALED.value,
    )
    db.add(ipc_act)
    db.flush()
    ipc_420 = Provision(
        act_id=ipc_act.id,
        kind=ProvisionKind.SECTION.value,
        number="420",
        heading="Cheating and dishonestly inducing delivery of property",
        sort_order=1,
    )
    db.add(ipc_420)
    db.flush()
    db.add(
        ProvisionVersion(
            provision_id=ipc_420.id,
            version_number=1,
            text=(
                "Section 420 IPC: Whoever cheats and thereby dishonestly induces the person "
                "deceived to deliver any property faces imprisonment up to seven years."
            ),
            effective_from=date(1862, 1, 1),
            effective_to=date(2024, 7, 1),
            status="published",
        )
    )

    bns_doc = _make_document(
        db,
        source=official_src,
        doc_type=DocumentType.LEGISLATION,
        title="Bharatiya Nyaya Sanhita, 2023",
        text="Section 318. Cheating and dishonestly inducing delivery of property.",
    )
    bns_act = Act(
        document_id=bns_doc.id,
        short_title="Bharatiya Nyaya Sanhita, 2023",
        year=2023,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        commencement_date=date(2024, 7, 1),
        status=ActStatus.PUBLISHED.value,
    )
    db.add(bns_act)
    db.flush()
    bns_318 = Provision(
        act_id=bns_act.id,
        kind=ProvisionKind.SECTION.value,
        number="318",
        heading="Cheating and dishonestly inducing delivery of property",
        sort_order=1,
    )
    db.add(bns_318)
    db.flush()
    db.add(
        ProvisionVersion(
            provision_id=bns_318.id,
            version_number=1,
            text=(
                "Section 318 BNS: Cheating and dishonestly inducing delivery of property under "
                "Bharatiya Nyaya Sanhita, effective 1 July 2024."
            ),
            effective_from=date(2024, 7, 1),
            effective_to=None,
            status="published",
        )
    )

    # 4. Supreme Court Judgment covering proportionality & informational privacy
    sc_court = Court(
        name="Supreme Court of India",
        short_code="SC",
        level=CourtLevel.SUPREME_COURT.value,
        binding_scope="All courts within the territory of India",
    )
    db.add(sc_court)
    db.flush()

    jud_doc = _make_document(
        db,
        source=official_src,
        doc_type=DocumentType.JUDGMENT,
        title="Fictional Constitutional Bench Judgment on Informational Privacy",
        text="Proportionality test under Article 21.",
    )
    jud = Judgment(
        document_id=jud_doc.id,
        court_id=sc_court.id,
        case_title="State Benchmark Appeal (Fictional Privacy Precedent)",
        case_number="WP (Civil) No. 494 of 2012",
        neutral_citation="2017 INSC 801",
        decision_date=date(2017, 8, 24),
        disposal="Allowed",
        verification_status="published",
    )
    db.add(jud)
    db.flush()
    db.add_all(
        [
            JudgmentParagraph(
                judgment_id=jud.id,
                para_number=1,
                page_number=1,
                text="Privacy is constitutionally protected within Article 21 personal liberty.",
            ),
            JudgmentParagraph(
                judgment_id=jud.id,
                para_number=2,
                page_number=2,
                text=(
                    "Any state intrusion into informational privacy must satisfy legality, "
                    "legitimate state aim, reasonable nexus, and proportionality."
                ),
            ),
        ]
    )

    db.commit()
    return {
        "constitution": const_doc,
        "commentary": commentary_doc,
        "historical_act": hist_doc,
        "ipc": ipc_doc,
        "bns": bns_doc,
        "judgment": jud_doc,
    }


def test_structure_aware_chunking_constitution_act_and_judgment(
    test_db_session: Session,
) -> None:
    """Chunker preserves Articles, repeats split section headings, & groups judgment paras."""
    src = _make_source(test_db_session, name="Chunker Test Source", kind=SourceKind.OFFICIAL)

    # A. Constitution & oversized statutory section
    act_doc = _make_document(
        test_db_session,
        source=src,
        doc_type=DocumentType.LEGISLATION,
        title="Oversized Procedural Act, 2024",
        text="Section 99",
    )
    act = Act(
        document_id=act_doc.id,
        short_title="Oversized Procedural Act, 2024",
        year=2024,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        status=ActStatus.PUBLISHED.value,
    )
    test_db_session.add(act)
    test_db_session.flush()

    subsections = [
        f"({i}) Every statutory officer shall maintain electronic records and verify compliance "
        f"for schedule item {i} across all state tribunals, ensuring reasoned written orders are "
        f"issued within thirty working days with certified copies provided free of charge to "
        f"every affected litigant or authorized advocate on record without delay."
        for i in range(1, 22)
    ]
    prov = Provision(
        act_id=act.id,
        kind=ProvisionKind.SECTION.value,
        number="99",
        heading="Electronic Compliance and Reasoned Orders",
        sort_order=1,
    )
    test_db_session.add(prov)
    test_db_session.flush()
    test_db_session.add(
        ProvisionVersion(
            provision_id=prov.id,
            version_number=1,
            text="\n".join(subsections),
            effective_from=date(2024, 1, 1),
            status="published",
        )
    )

    # B. Multi-paragraph judgment (~135 words per para => ~168 estimated tokens per para)
    court = Court(
        name="Delhi High Court Test",
        short_code="DLHC_TEST",
        level=CourtLevel.HIGH_COURT.value,
        state="Delhi",
        binding_scope="NCT of Delhi",
    )
    test_db_session.add(court)
    test_db_session.flush()

    j_doc = _make_document(
        test_db_session,
        source=src,
        doc_type=DocumentType.JUDGMENT,
        title="Chunker Judgment Test",
        text="Judgment body",
    )
    jud = Judgment(
        document_id=j_doc.id,
        court_id=court.id,
        case_title="Fictional Petitioner v. State",
        case_number="CRL.A. 101/2025",
        neutral_citation="2025 DLHC 101",
        decision_date=date(2025, 2, 10),
        verification_status="published",
    )
    test_db_session.add(jud)
    test_db_session.flush()

    sample_sentence = " ".join(["judicial precedent analysis on procedural fairness"] * 22)
    for idx in range(1, 13):
        test_db_session.add(
            JudgmentParagraph(
                judgment_id=jud.id,
                para_number=idx,
                page_number=(idx + 1) // 2,
                text=f"Paragraph {idx}: {sample_sentence}",
            )
        )
    test_db_session.commit()

    act_chunks = build_chunks_for_document(test_db_session, act_doc)
    assert len(act_chunks) >= 2
    for chunk in act_chunks:
        assert chunk.provision_number == "99"
        assert chunk.authority_level == "primary"
        assert chunk.text.startswith("Section 99: Electronic Compliance and Reasoned Orders")

    jud_chunks = build_chunks_for_document(test_db_session, j_doc)
    assert len(jud_chunks) >= 3
    covered_paras: list[int] = []
    for chunk in jud_chunks:
        assert chunk.para_from is not None and chunk.para_to is not None
        assert chunk.para_from <= chunk.para_to
        assert chunk.page_from is not None and chunk.page_to is not None
        assert 450 <= chunk.token_count <= 850 or chunk == jud_chunks[-1]
        covered_paras.extend(range(chunk.para_from, chunk.para_to + 1))
    assert covered_paras == list(range(1, 13))


def test_hybrid_search_ranking_temporal_versions_and_status_exclusion(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Hybrid search ranks primary authority first, filters dates, and excludes unapproved docs."""
    headers = _login_admin(client, test_db_session)
    docs = _seed_benchmark_corpus(test_db_session)

    # Index all seeded approved/published documents via API
    for doc in docs.values():
        resp = client.post(f"/api/v1/admin/documents/{doc.id}/reindex", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["chunks_indexed"] >= 1

    # Unapproved / rejected documents must refuse indexing (0 chunks) and never appear in search
    extra_src = test_db_session.execute(select(Source)).scalars().first()
    assert extra_src is not None
    in_review_doc = _make_document(
        test_db_session,
        source=extra_src,
        doc_type=DocumentType.LEGISLATION,
        title="Unapproved Draft Secret Legislation",
        text="Secret unapproved quantum privacy clause zzzsecret999.",
        status=DocumentStatus.IN_REVIEW,
    )
    rejected_doc = _make_document(
        test_db_session,
        source=extra_src,
        doc_type=DocumentType.LEGISLATION,
        title="Rejected Draft Legislation",
        text="Rejected draft clause zzzrejected999.",
        status=DocumentStatus.REJECTED,
    )
    test_db_session.commit()

    for unsearchable in (in_review_doc, rejected_doc):
        r_idx = client.post(f"/api/v1/admin/documents/{unsearchable.id}/reindex", headers=headers)
        assert r_idx.status_code == 200
        assert r_idx.json()["chunks_indexed"] == 0

    unapproved_search = client.post(
        "/api/v1/legal/search",
        json={"query": "zzzsecret999 zzzrejected999"},
    )
    assert unapproved_search.status_code == 200
    returned_doc_ids = {hit["document_id"] for hit in unapproved_search.json()["hits"]}
    assert str(in_review_doc.id) not in returned_doc_ids
    assert str(rejected_doc.id) not in returned_doc_ids

    # Primary authority ranks strictly above Secondary Commentary on Article 21
    art21_resp = client.post(
        "/api/v1/legal/search",
        json={"query": "Article 21 protection of life and personal liberty"},
    )
    assert art21_resp.status_code == 200
    art21_hits = art21_resp.json()["hits"]
    assert len(art21_hits) >= 2
    assert art21_hits[0]["authority_level"] == "primary"
    assert art21_hits[0]["document_id"] == str(docs["constitution"].id)
    assert "exact" in art21_hits[0]["match_sources"]
    authorities = [h["authority_level"] for h in art21_hits]
    assert "secondary" in authorities
    first_secondary_idx = authorities.index("secondary")
    last_primary_idx = len(authorities) - 1 - authorities[::-1].index("primary")
    assert last_primary_idx < first_secondary_idx

    # Historical resolution: 2000-01-01 -> five hundred rupees; 2018-01-01 -> ten thousand rupees
    pre_2015 = client.post(
        "/api/v1/legal/search",
        json={"query": "Section 10 penalty for breach", "as_of_date": "2000-01-01"},
    )
    assert pre_2015.status_code == 200
    pre_texts = " ".join(h["text"].lower() for h in pre_2015.json()["hits"])
    assert "five hundred rupees" in pre_texts
    assert "ten thousand rupees" not in pre_texts

    post_2015 = client.post(
        "/api/v1/legal/search",
        json={"query": "Section 10 penalty for breach", "as_of_date": "2018-01-01"},
    )
    assert post_2015.status_code == 200
    post_texts = " ".join(h["text"].lower() for h in post_2015.json()["hits"])
    assert "ten thousand rupees" in post_texts
    assert "five hundred rupees" not in post_texts

    # 1 July 2024 Criminal regime switch + missing date transition warning
    no_date_crim = client.post(
        "/api/v1/legal/search",
        json={"query": "cheating and dishonestly inducing delivery of property"},
    )
    assert no_date_crim.status_code == 200
    assert no_date_crim.json()["analysis"]["is_criminal_query"] is True
    assert any("2024-07-01" in w for w in no_date_crim.json()["warnings"])

    pre_july = client.post(
        "/api/v1/legal/search",
        json={
            "query": "cheating and dishonestly inducing delivery of property",
            "as_of_date": "2024-06-15",
        },
    )
    assert pre_july.status_code == 200
    assert "section 420" in pre_july.json()["hits"][0]["text"].lower()

    post_july = client.post(
        "/api/v1/legal/search",
        json={
            "query": "cheating and dishonestly inducing delivery of property",
            "as_of_date": "2024-08-15",
        },
    )
    assert post_july.status_code == 200
    assert "section 318" in post_july.json()["hits"][0]["text"].lower()

    # Withdrawing a published indexed document immediately marks chunks REMOVED and hides it
    withdraw_resp = client.post(
        f"/api/v1/admin/documents/{docs['commentary'].id}/withdraw",
        json={"notes": "Withdrawing outdated commentary edition from search."},
        headers=headers,
    )
    assert withdraw_resp.status_code == 200
    remaining_chunks = (
        test_db_session.execute(select(Chunk).where(Chunk.document_id == docs["commentary"].id))
        .scalars()
        .all()
    )
    assert remaining_chunks and all(
        c.index_status == IndexStatus.REMOVED.value for c in remaining_chunks
    )

    after_withdraw = client.post(
        "/api/v1/legal/search",
        json={"query": "Article 21 protection of life and personal liberty"},
    )
    assert str(docs["commentary"].id) not in {
        h["document_id"] for h in after_withdraw.json()["hits"]
    }


def test_benchmark_endpoint_and_failure_classification_plus_rbac(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Benchmark endpoint passes eval_v1 corpus, classifies failure modes, and enforces RBAC."""
    admin_headers = _login_admin(client, test_db_session)
    docs = _seed_benchmark_corpus(test_db_session)
    for doc in docs.values():
        r = client.post(f"/api/v1/admin/documents/{doc.id}/reindex", headers=admin_headers)
        assert r.status_code == 200

    # Full default benchmark manifest eval/benchmark/retrieval_eval_v1.json
    bench_resp = client.post("/api/v1/admin/rag/benchmark", json={}, headers=admin_headers)
    assert bench_resp.status_code == 200
    report = bench_resp.json()
    assert report["total_cases"] == 7
    assert report["passed_cases"] == 7
    assert report["recall_at_10"] == 1.0
    assert report["primary_authority_top1_rate"] == 1.0
    assert report["failures_by_type"] == {}

    # Inline adversarial failure test verifying failures_by_type metrics
    fail_resp = client.post(
        "/api/v1/admin/rag/benchmark",
        json={
            "cases": [
                {
                    "case_id": "missing_passage",
                    "category": "legislation",
                    "query": "Article 21 protection of life",
                    "expected_substrings": ["totally_nonexistent_phrase_xyz"],
                    "expect_unanswerable": False,
                },
                {
                    "case_id": "wrong_hist",
                    "category": "historical_version",
                    "query": "Section 10 penalty for breach",
                    "as_of_date": "2000-01-01",
                    "expected_substrings": ["ten thousand rupees"],
                    "expect_unanswerable": False,
                },
                {
                    "case_id": "unexpected_hit",
                    "category": "unanswerable",
                    "query": "Article 21 protection of life and personal liberty",
                    "expected_substrings": [],
                    "expect_unanswerable": True,
                },
            ]
        },
        headers=admin_headers,
    )
    assert fail_resp.status_code == 200
    fail_report = fail_resp.json()
    assert fail_report["passed_cases"] == 0
    assert fail_report["recall_at_10"] == 0.0
    assert fail_report["failures_by_type"] == {
        "missing_expected_passage": 1,
        "wrong_historical_version": 1,
        "unexpected_hit_on_unanswerable": 1,
    }

    # Normal user cannot call admin reindex or benchmark, can call public search
    user_headers = _signup_verify_and_login_user(client, dev_email_outbox)
    assert (
        client.post(
            f"/api/v1/admin/documents/{docs['constitution'].id}/reindex",
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/admin/rag/benchmark", json={}, headers=user_headers).status_code == 403
    )
    assert client.post("/api/v1/legal/search", json={"query": "Article 21"}).status_code == 200


def test_cli_run_retrieval_benchmark(
    test_db_session: Session,
    monkeypatch: object,
    tmp_path: Path,
    capsys: object,
) -> None:
    """CLI run-retrieval-benchmark prints JSON report with recall_at_10 and failures_by_type."""
    import app.cli as cli_module
    from app.core.config import get_settings
    from app.rag.indexer import reindex_document

    docs = _seed_benchmark_corpus(test_db_session)
    _LOCAL_VECTOR_STORE_SINGLETON.clear()
    settings = get_settings()
    embedder = get_embedding_provider(settings)
    vec_store = InMemoryVectorStore()

    import asyncio

    for doc in docs.values():
        asyncio.run(
            reindex_document(
                test_db_session,
                document_id=doc.id,
                embedder=embedder,
                vector_store=vec_store,
            )
        )

    db_url = str(test_db_session.bind.url)  # type: ignore[union-attr]
    from sqlalchemy import create_engine

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    local_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(cli_module, "get_session_factory", lambda: local_factory)  # type: ignore[attr-defined]
    monkeypatch.setattr(cli_module, "get_vector_store", lambda _s: vec_store)  # type: ignore[attr-defined]

    manifest = Path(__file__).resolve().parents[2] / "eval" / "benchmark" / "retrieval_eval_v1.json"
    code = cli_main(["run-retrieval-benchmark", "--manifest", str(manifest)])
    assert code == 0

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    payload = json.loads(captured.out)
    assert payload["total_cases"] == 7
    assert payload["recall_at_10"] == 1.0
    assert payload["failures_by_type"] == {}

    bad_manifest = tmp_path / "failing.json"
    bad_manifest.write_text(
        json.dumps(
            [
                {
                    "case_id": "cli_fail",
                    "category": "legislation",
                    "query": "Article 21",
                    "expected_substrings": ["absent_clause_xyz"],
                    "expect_unanswerable": False,
                }
            ]
        ),
        encoding="utf-8",
    )
    fail_code = cli_main(["run-retrieval-benchmark", "--manifest", str(bad_manifest)])
    assert fail_code == 1
    engine.dispose()
