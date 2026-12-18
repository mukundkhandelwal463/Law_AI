"""Phase 7 tests: licence-gated book ingestion, metadata-only mode, chapter parsing & ranking."""

from app.auth.email_service import DevOutboxEmailAdapter
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from tests.test_retrieval_benchmark import (
    _login_admin,
    _seed_benchmark_corpus,
    _signup_verify_and_login_user,
)


def test_unlicensed_books_remain_metadata_only_and_licensed_books_publish_safely(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Books without verified permission return 403 on ingest/publish and expose metadata only."""
    admin_headers = _login_admin(client, test_db_session)

    # 1. Register a restricted / copyrighted book -> defaults strictly to metadata_only & secondary
    restricted_resp = client.post(
        "/api/v1/admin/books",
        json={
            "title": "Fictional Constitutional Treatise",
            "authors": ["Prof. Fictional Scholar"],
            "publisher": "LexisFictional Press",
            "isbn": "978-81-0000-001-1",
            "subject_category": "constitutional_law",
            "edition_label": "8th Edition",
            "publication_year": 2024,
        },
        headers=admin_headers,
    )
    assert restricted_resp.status_code == 201
    book_id = restricted_resp.json()["book"]["id"]
    edition_id = restricted_resp.json()["edition"]["id"]
    assert restricted_resp.json()["book"]["authority_level"] == "secondary"
    assert restricted_resp.json()["book"]["status"] == "metadata_only"

    # Attempting to ingest chapters or publish WITHOUT licence MUST fail with 403
    blocked_ingest = client.post(
        f"/api/v1/admin/books/editions/{edition_id}/ingest",
        data={"raw_text": "[Page 1]\nChapter 1: Secret Copyrighted Chapter\nText."},
        headers=admin_headers,
    )
    assert blocked_ingest.status_code == 403
    assert blocked_ingest.json()["code"] == "licence_permission_required"

    blocked_publish = client.post(
        f"/api/v1/admin/books/editions/{edition_id}/publish",
        headers=admin_headers,
    )
    assert blocked_publish.status_code == 403

    # Uploading a publisher_licence WITHOUT permission proof file must fail with 400
    missing_proof = client.post(
        f"/api/v1/admin/books/editions/{edition_id}/licence",
        data={
            "licence_type": "publisher_licence",
            "holder_name": "LexisFictional Press",
            "approved_for_ingestion": "true",
        },
        headers=admin_headers,
    )
    assert missing_proof.status_code == 400
    assert missing_proof.json()["code"] == "permission_proof_required"

    # Public catalog shows metadata_only record cleanly, zero chapters leaked
    catalog = client.get("/api/v1/books")
    assert catalog.status_code == 200
    assert catalog.json()["total"] == 1
    assert catalog.json()["items"][0]["status"] == "metadata_only"

    detail = client.get(f"/api/v1/books/{book_id}")
    assert detail.status_code == 200
    assert detail.json()["published_chapters"] == []

    # 2. Upload signed permission proof -> unlocks chapter ingestion & publication
    proof_resp = client.post(
        f"/api/v1/admin/books/editions/{edition_id}/licence",
        data={
            "licence_type": "publisher_licence",
            "holder_name": "LexisFictional Press",
            "approved_for_ingestion": "true",
            "redistributable": "false",
            "permission_note": "Written publisher indexing agreement #2026-01",
        },
        files={
            "proof_file": (
                "permission.txt",
                b"Written permission granted for indexing Constitutional Treatise 8th Ed.",
                "text/plain",
            )
        },
        headers=admin_headers,
    )
    assert proof_resp.status_code == 201
    assert proof_resp.json()["approved_for_ingestion"] is True
    assert proof_resp.json()["permission_document_key"] is not None

    # Ingest chapter-structured text & publish immediately
    chapter_text = (
        "[Page 10]\n"
        "Chapter 1: Fundamental Rights and Article 21\n"
        "Article 21 establishes that procedure must be fair, just, and reasonable.\n"
        "[Page 25]\n"
        "Chapter 2: Basic Structure Doctrine\n"
        "Judicial review forms part of the unamendable basic structure."
    )
    ingest_ok = client.post(
        f"/api/v1/admin/books/editions/{edition_id}/ingest",
        data={"raw_text": chapter_text, "publish_immediately": "true"},
        headers=admin_headers,
    )
    assert ingest_ok.status_code == 200
    ingest_data = ingest_ok.json()
    assert ingest_data["edition"]["ingest_status"] == "published"
    assert ingest_data["edition"]["chapters_count"] == 2
    assert ingest_data["chunks_indexed"] >= 2

    # Published book chapters now appear with preserved page ranges & search works
    detail_pub = client.get(f"/api/v1/books/{book_id}")
    assert detail_pub.status_code == 200
    chapters = detail_pub.json()["published_chapters"]
    assert len(chapters) == 2
    assert chapters[0]["chapter_number"] == 1
    assert chapters[0]["page_from"] == 10
    assert chapters[1]["page_from"] == 25

    book_search = client.post(
        "/api/v1/books/search",
        json={"query": "basic structure judicial review"},
    )
    assert book_search.status_code == 200
    hits = book_search.json()["hits"]
    assert len(hits) >= 1
    assert hits[0]["authority_level"] == "secondary"
    assert "8th Edition, 2024" in hits[0]["heading_path"]


def test_primary_law_ranks_above_published_books_and_rbac_enforced(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Global search ranks primary Constitution ahead of licensed books and enforces RBAC."""
    admin_headers = _login_admin(client, test_db_session)
    docs = _seed_benchmark_corpus(test_db_session)
    for d in docs.values():
        r = client.post(f"/api/v1/admin/documents/{d.id}/reindex", headers=admin_headers)
        assert r.status_code == 200

    # Create open-access book specifically covering Article 21 wording
    book_res = client.post(
        "/api/v1/admin/books",
        json={
            "title": "Open Constitutional Commentary",
            "authors": ["Dr. Open Author"],
            "subject_category": "constitutional_law",
            "edition_label": "2nd Ed.",
            "publication_year": 2025,
        },
        headers=admin_headers,
    )
    ed_id = book_res.json()["edition"]["id"]
    assert (
        client.post(
            f"/api/v1/admin/books/editions/{ed_id}/licence",
            data={
                "licence_type": "open_access_cc",
                "holder_name": "Creative Commons BY 4.0",
                "approved_for_ingestion": "true",
            },
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/admin/books/editions/{ed_id}/ingest",
            data={
                "raw_text": (
                    "[Page 5]\nChapter 1: Article 21 Life and Personal Liberty\n"
                    "No person shall be deprived of his life or personal liberty except "
                    "according to procedure established by law under Article 21."
                ),
                "publish_immediately": "true",
            },
            headers=admin_headers,
        ).status_code
        == 200
    )

    # Academic paper permission gate check + open paper publish
    blocked_acad = client.post(
        "/api/v1/admin/academic-publications",
        data={
            "title": "Restricted Journal Paper",
            "authors_csv": "Author A",
            "journal_or_venue": "Indian Law Review",
            "publication_year": "2024",
            "licence_type": "restricted_metadata_only",
            "approved_for_ingestion": "false",
            "raw_text": "Protected copyrighted article body",
        },
        headers=admin_headers,
    )
    assert blocked_acad.status_code == 403

    ok_acad = client.post(
        "/api/v1/admin/academic-publications",
        data={
            "title": "Open Access Judicial Review Paper",
            "authors_csv": "Prof. Open Researcher",
            "journal_or_venue": "Open Jurisprudence Quarterly",
            "publication_year": "2025",
            "licence_type": "open_access_cc",
            "approved_for_ingestion": "true",
            "raw_text": "Article 21 personal liberty proportionality academic study.",
            "publish_immediately": "true",
        },
        headers=admin_headers,
    )
    assert ok_acad.status_code == 201
    assert ok_acad.json()["status"] == "published"

    # Global search must strictly prioritize Primary Constitution over Book & Academic Paper
    search_resp = client.post(
        "/api/v1/legal/search",
        json={"query": "Article 21 protection of life and personal liberty"},
    )
    assert search_resp.status_code == 200
    search_hits = search_resp.json()["hits"]
    assert search_hits[0]["authority_level"] == "primary"
    authorities = [h["authority_level"] for h in search_hits]
    assert "primary" in authorities and "secondary" in authorities
    assert max(i for i, a in enumerate(authorities) if a == "primary") < min(
        i for i, a in enumerate(authorities) if a == "secondary"
    )

    # Normal citizen user gets 403 on every /admin/books* and /admin/academic-publications route
    user_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="books_user@example.org"
    )
    assert (
        client.post(
            "/api/v1/admin/books",
            json={
                "title": "Unauthorized",
                "authors": ["User"],
                "publication_year": 2024,
            },
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/books/editions/{ed_id}/publish",
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/academic-publications",
            data={
                "title": "User Paper",
                "authors_csv": "User",
                "journal_or_venue": "Journal",
                "publication_year": "2024",
                "licence_type": "public_domain",
            },
            headers=user_headers,
        ).status_code
        == 403
    )
