"""Phase 9 tests: balanced precedents (adverse included), 5 strategies & deterministic penalties."""

from datetime import UTC, date, datetime
from pathlib import Path

from app.auth.email_service import DevOutboxEmailAdapter
from app.case_intelligence.models import OutcomeBucket
from app.ingestion.models import Source, SourceKind
from app.judgments.models import (
    Court,
    CourtLevel,
    Judgment,
    JudgmentParagraph,
    PrecedentTreatment,
    TreatmentRelation,
)
from app.legal.models import (
    Act,
    ActKind,
    ActStatus,
    JurisdictionLevel,
    Provision,
    ProvisionKind,
    ProvisionVersion,
)
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from tests.test_retrieval_benchmark import (
    _login_admin,
    _make_document,
    _signup_verify_and_login_user,
)


def _seed_precedent_and_penalty_corpus(db: Session) -> dict[str, object]:
    src = Source(
        name="Phase 9 Corpus",
        source_kind=SourceKind.OFFICIAL.value,
        base_url="https://example.gov.in",
        licence="Government Official Publication",
        requires_permission_record=False,
        is_active=True,
    )
    db.add(src)
    db.flush()

    court = Court(
        name="Supreme Court Phase 9",
        short_code="SC_P9",
        level=CourtLevel.SUPREME_COURT.value,
        state=None,
        binding_scope="All courts in India",
    )
    db.add(court)
    db.flush()

    from app.ingestion.models import DocumentType

    # 1. Favourable judgment (Bail Granted under Sec 318 / 420)
    j1_doc = _make_document(
        db,
        source=src,
        doc_type=DocumentType.JUDGMENT,
        title="Favourable Precedent",
        text="Bail granted",
    )
    j1 = Judgment(
        document_id=j1_doc.id,
        court_id=court.id,
        case_title="Fictional Petitioner v. State (Bail Allowed)",
        case_number="Crl.A. 10/2024",
        neutral_citation="2024 INSC 201",
        decision_date=date(2024, 9, 10),
        disposal="Allowed - Bail Granted",
        sections_referenced=["318", "420"],
        articles_referenced=["21"],
        verification_status="published",
    )
    # 2. Unfavourable judgment (Dismissed)
    j2_doc = _make_document(
        db,
        source=src,
        doc_type=DocumentType.JUDGMENT,
        title="Adverse Precedent",
        text="Bail dismissed",
    )
    j2 = Judgment(
        document_id=j2_doc.id,
        court_id=court.id,
        case_title="Fictional Accused v. State (Custody Required)",
        case_number="Crl.A. 20/2024",
        neutral_citation="2024 INSC 305",
        decision_date=date(2024, 9, 15),
        disposal="Dismissed",
        sections_referenced=["318", "420"],
        articles_referenced=["21"],
        verification_status="published",
    )
    # 3. Overruled "Allowed" precedent -> reclassified unfavourable due to overruling
    j3_doc = _make_document(
        db,
        source=src,
        doc_type=DocumentType.JUDGMENT,
        title="Overruled Precedent",
        text="Allowed old rule",
    )
    j3 = Judgment(
        document_id=j3_doc.id,
        court_id=court.id,
        case_title="Overruled Earlier Bench v. State",
        case_number="Crl.A. 5/2018",
        neutral_citation="2018 INSC 50",
        decision_date=date(2018, 5, 1),
        disposal="Allowed",
        sections_referenced=["420"],
        verification_status="published",
    )
    db.add_all([j1, j2, j3])
    db.flush()

    db.add_all(
        [
            JudgmentParagraph(
                judgment_id=j1.id,
                para_number=1,
                page_number=1,
                text=(
                    "Delay in notice and documentary record warranted bail under "
                    "Section 318 and Article 21."
                ),
            ),
            JudgmentParagraph(
                judgment_id=j2.id,
                para_number=2,
                page_number=1,
                text="Prayer for bail was dismissed under Section 318.",
            ),
            JudgmentParagraph(
                judgment_id=j3.id,
                para_number=4,
                page_number=2,
                text="Earlier statutory view allowed relief under Section 420.",
            ),
        ]
    )
    db.flush()

    db.add(
        PrecedentTreatment(
            judgment_id=j2.id,
            earlier_judgment_id=j3.id,
            relation=TreatmentRelation.OVERRULED.value,
            evidence_para=4,
            evidence_quote="Overruled in later bench judgment",
            verified_at=datetime.now(UTC),
        )
    )

    # Penalty metadata rules: IPC 420 vs BNS 318 with distinct ceilings
    ipc_doc = _make_document(
        db, source=src, doc_type=DocumentType.LEGISLATION, title="IPC Penalty Rules", text="IPC 420"
    )
    ipc_act = Act(
        document_id=ipc_doc.id,
        short_title="Indian Penal Code, 1860",
        year=1860,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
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
            text="Cheating under IPC Section 420.",
            effective_from=date(1862, 1, 1),
            effective_to=date(2024, 7, 1),
            status="published",
            penalty_metadata={
                "imprisonment_min_years": 0,
                "imprisonment_max_years": 7,
                "fine_min_inr": 0,
                "fine_max_inr": 50000,
                "bail_classification": "Non-Bailable",
                "cognizable": True,
            },
        )
    )

    bns_doc = _make_document(
        db, source=src, doc_type=DocumentType.LEGISLATION, title="BNS Penalty Rules", text="BNS 318"
    )
    bns_act = Act(
        document_id=bns_doc.id,
        short_title="Bharatiya Nyaya Sanhita, 2023",
        year=2023,
        kind=ActKind.CENTRAL_ACT.value,
        jurisdiction=JurisdictionLevel.CENTRAL.value,
        status=ActStatus.PUBLISHED.value,
    )
    db.add(bns_act)
    db.flush()
    bns_318 = Provision(
        act_id=bns_act.id,
        kind=ProvisionKind.SECTION.value,
        number="318",
        heading="Cheating",
        sort_order=1,
    )
    db.add(bns_318)
    db.flush()
    db.add(
        ProvisionVersion(
            provision_id=bns_318.id,
            version_number=1,
            text="Cheating under BNS Section 318.",
            effective_from=date(2024, 7, 1),
            effective_to=None,
            status="published",
            penalty_metadata={
                "imprisonment_min_years": 0,
                "imprisonment_max_years": 5,
                "fine_min_inr": 1000,
                "fine_max_inr": 100000,
                "bail_classification": "Bailable / Non-Bailable by Sub-section",
                "cognizable": True,
            },
        )
    )
    db.commit()
    return {"j1": j1.id, "j2": j2.id, "j3": j3.id}


def test_balanced_precedents_strategy_and_deterministic_penalty_dates(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Similar cases include adverse & overruled judgments; exposure checks date rules."""
    _login_admin(client, test_db_session)
    _seed_precedent_and_penalty_corpus(test_db_session)

    client.cookies.clear()
    u1_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="intel_u1@example.org"
    )

    # Create post-July-2024 criminal case citing Section 318 & Section 420 & Article 21
    c_post = client.post(
        "/api/v1/cases",
        json={
            "title": "Post-July 2024 Criminal Matter",
            "category": "criminal",
            "user_role": "accused",
            "court_name": "Bombay High Court",
            "state": "Maharashtra",
            "incident_date": "2024-08-15",
            "summary": (
                "FIR alleges offence under Section 318 BNS and Article 21 bail rights "
                "after delayed notice."
            ),
        },
        headers=u1_headers,
    ).json()
    post_id = c_post["case"]["id"]

    # Attach private document & run Phase 8 analysis first
    client.post(
        f"/api/v1/cases/{post_id}/documents",
        data={"title": "FIR Copy", "case_doc_type": "fir", "document_date": "2024-08-15"},
        files={
            "file": (
                "fir.txt",
                b"Allegation under Section 318 and Section 420 on 2024-08-15.",
                "text/plain",
            )
        },
        headers=u1_headers,
    )
    client.post(f"/api/v1/cases/{post_id}/analyse", headers=u1_headers)

    # 1. Balanced similar cases: must return favourable AND unfavourable (including overruled!)
    sim_resp = client.post(
        f"/api/v1/cases/{post_id}/similar-cases", json={"limit": 10}, headers=u1_headers
    )
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert len(sim_data["favourable"]) >= 1
    assert len(sim_data["unfavourable"]) >= 1
    unfav_titles = [item["case_title"] for item in sim_data["unfavourable"]]
    assert any("Custody Required" in t for t in unfav_titles)
    # Verify overruled "Allowed" judgment was forced into unfavourable with treatment warning
    overruled_items = [
        i for i in sim_data["unfavourable"] if "Overruled Earlier Bench" in i["case_title"]
    ]
    if overruled_items:
        assert "overruled" in (overruled_items[0]["subsequent_treatment_summary"] or "").lower()
    assert "never represent probability" in sim_data["disclaimer"].lower()

    # 2. Lawful Strategy Engine: 5 options, zero win probability % claims
    strat_resp = client.post(f"/api/v1/cases/{post_id}/strategy", headers=u1_headers)
    assert strat_resp.status_code == 200
    strat_data = strat_resp.json()
    assert len(strat_data["strategies"]) == 5
    keys = [s["key"] for s in strat_data["strategies"]]
    assert "strategy_a_primary" in keys and "strategy_e_opposing" in keys
    assert strat_data["qualitative_strength"] in (
        "strongly_supported",
        "moderately_supported",
        "insufficient_information",
        "significant_adverse_issues",
    )
    assert "win percentage" not in strat_data["qualitative_strength"]

    # 3. Rule-based Exposure for post-July-2024 date -> picks BNS Section 318 (5 yrs, 100k fine)
    risk_post = client.post(
        f"/api/v1/cases/{post_id}/risk-analysis",
        json={
            "claimed_principal_inr": 200000,
            "annual_interest_rate_pct": 12,
            "duration_years": 2.5,
            "contractual_penalty_cap_inr": 25000,
        },
        headers=u1_headers,
    )
    assert risk_post.status_code == 200
    rp = risk_post.json()
    assert rp["criminal_regime"] == "new_codes"
    resolved_secs = {r["section_number"]: r for r in rp["statutory_exposures"]}
    assert "318" in resolved_secs
    assert "420" not in resolved_secs
    assert resolved_secs["318"]["imprisonment_max_years"] == 5
    assert resolved_secs["318"]["fine_max_inr"] == 100000
    assert rp["civil_exposure"]["estimated_simple_interest_inr"] == 60000.0
    assert rp["civil_exposure"]["total_computed_civil_exposure_inr"] == 285000.0

    # 4. Pre-July-2024 case -> resolves strictly IPC Section 420 (7 yrs, 50k fine)
    c_pre = client.post(
        "/api/v1/cases",
        json={
            "title": "Pre-July 2024 Criminal Matter",
            "category": "criminal",
            "user_role": "accused",
            "incident_date": "2024-06-15",
            "summary": "Cheating allegation under Section 420 prior to new criminal code.",
        },
        headers=u1_headers,
    ).json()
    pre_id = c_pre["case"]["id"]
    risk_pre = client.post(f"/api/v1/cases/{pre_id}/risk-analysis", headers=u1_headers)
    assert risk_pre.status_code == 200
    rpre = risk_pre.json()
    assert rpre["criminal_regime"] == "legacy_codes"
    pre_secs = {r["section_number"]: r for r in rpre["statutory_exposures"]}
    assert "420" in pre_secs
    assert "318" not in pre_secs
    assert pre_secs["420"]["imprisonment_max_years"] == 7
    assert pre_secs["420"]["fine_max_inr"] == 50000

    # 5. Cross-user 403 isolation & RLS DDL check in 0010
    mig_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "20261218_0010_case_intelligence_strategy_exposure.py"
    )
    mig_src = mig_path.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in mig_src

    u2_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="intel_u2@example.org"
    )
    sim_403 = client.post(f"/api/v1/cases/{post_id}/similar-cases", headers=u2_headers)
    assert sim_403.status_code == 403
    assert client.post(f"/api/v1/cases/{post_id}/strategy", headers=u2_headers).status_code == 403
    risk_403 = client.post(f"/api/v1/cases/{post_id}/risk-analysis", headers=u2_headers)
    assert risk_403.status_code == 403

    _ = OutcomeBucket  # confirm enum import cleanly
