"""Administrative CLI commands for BharatLaw AI (e.g. seeding initial admin accounts)."""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.auth.models import User, UserRole, UserStatus
from app.auth.security import build_mfa_provisioning_uri, generate_mfa_secret, hash_password
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.ingestion.service import get_object_storage, get_ocr_engine
from app.judgments.importer import (
    AwsOpenDataSupremeCourtFeed,
    JudgmentArchiveFeed,
    LocalJudgmentArchiveFeed,
    run_judgment_import,
)
from app.offline.importer import import_signed_package_offline
from app.ops.backup import create_portable_backup, restore_portable_backup
from app.ops.demo_seed import seed_fictional_demo_data
from app.rag.benchmark import load_benchmark_cases, run_retrieval_benchmark
from app.rag.embeddings import get_embedding_provider
from app.rag.keyword_search import SqlKeywordSearch
from app.rag.reranker import get_rerank_provider
from app.rag.vector_store import get_vector_store
from app.updates.packages import build_signed_knowledge_package, verify_signed_package_bytes


def seed_admin_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: UserRole = UserRole.ADMIN,
    enable_mfa: bool = False,
) -> tuple[User, bool, str | None]:
    """Create or verify an administrative account idempotently.

    Returns (user, created, mfa_provisioning_uri).
    """
    if role not in (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN):
        raise ValueError("CLI seed role must be reviewer, admin, or super_admin")
    if (
        len(password) < 12
        or not any(c.isalpha() for c in password)
        or not any(c.isdigit() for c in password)
    ):
        raise ValueError("Admin password must be at least 12 characters with letters and digits")

    normalized_email = email.strip().lower()
    existing = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing is not None:
        return existing, False, None

    now = datetime.now(UTC)
    mfa_secret = generate_mfa_secret() if enable_mfa else None
    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=role.value,
        status=UserStatus.ACTIVE.value,
        email_verified_at=now,
        accepted_online_notice_at=now,
        mfa_enabled=enable_mfa,
        mfa_secret=mfa_secret,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        actor_id=user.id,
        action="cli.seed_admin",
        entity="user",
        entity_id=str(user.id),
        after={"role": user.role, "mfa_enabled": user.mfa_enabled},
        request_id="cli",
    )
    db.commit()
    db.refresh(user)

    uri = build_mfa_provisioning_uri(mfa_secret, user.email) if mfa_secret else None
    return user, True, uri


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(prog="bharatlaw-cli", description="BharatLaw AI Admin CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_parser = subparsers.add_parser("seed-admin", help="Seed an initial admin/reviewer user")
    seed_parser.add_argument("--email", required=True)
    seed_parser.add_argument("--full-name", required=True)
    seed_parser.add_argument("--password", required=True)
    seed_parser.add_argument(
        "--role",
        default=UserRole.ADMIN.value,
        choices=[UserRole.REVIEWER.value, UserRole.ADMIN.value, UserRole.SUPER_ADMIN.value],
    )
    seed_parser.add_argument("--enable-mfa", action="store_true")

    import_parser = subparsers.add_parser(
        "import-sc-judgments",
        help="Resumably and idempotently import Supreme Court judgments (AWS or local archive)",
    )
    import_parser.add_argument("--source", choices=["aws-sc", "local"], default="aws-sc")
    import_parser.add_argument("--path", default="", help="Directory path when --source local")
    import_parser.add_argument("--year", type=int, default=None)
    import_parser.add_argument("--limit", type=int, default=50)
    import_parser.add_argument("--no-resume", action="store_true")
    import_parser.add_argument("--review-only", action="store_true")

    bench_parser = subparsers.add_parser(
        "run-retrieval-benchmark",
        help="Run hybrid retrieval benchmark and print Recall@10, MRR, and failures by type",
    )
    bench_parser.add_argument(
        "--manifest",
        default=str(
            Path(__file__).resolve().parents[2] / "eval" / "benchmark" / "retrieval_eval_v1.json"
        ),
        help="Path to JSON benchmark manifest",
    )
    bench_parser.add_argument("--top-k", type=int, default=10)

    subparsers.add_parser(
        "seed-demo",
        help="Seed clearly fictional demo corpus & sample case workspace (blocked in production)",
    )

    backup_create_parser = subparsers.add_parser(
        "backup-create",
        help="Create a checksum-verified portable database & ObjectStorage backup bundle",
    )
    backup_create_parser.add_argument("--output-dir", required=True)

    backup_restore_parser = subparsers.add_parser(
        "backup-restore",
        help="Verify SHA-256 manifest integrity and restore portable backup bundle",
    )
    backup_restore_parser.add_argument("--bundle-dir", required=True)
    backup_restore_parser.add_argument("--verify-only", action="store_true")

    pkg_build_parser = subparsers.add_parser(
        "build-signed-package",
        help="Build and Ed25519-sign an offline-ready knowledge package ZIP bundle",
    )
    pkg_build_parser.add_argument("--version", required=True)
    pkg_build_parser.add_argument("--edition", default="online-v1/windows-offline-v1")

    pkg_verify_parser = subparsers.add_parser(
        "verify-signed-package",
        help="Verify Ed25519 signature and SHA-256 digests of a local package ZIP bundle",
    )
    pkg_verify_parser.add_argument("--zip-path", required=True)
    pkg_verify_parser.add_argument("--expected-sha256", required=True)
    pkg_verify_parser.add_argument("--public-key-b64", required=True)

    pkg_import_parser = subparsers.add_parser(
        "import-signed-package",
        help="Verify and import an Ed25519-signed ZIP package into local offline storage",
    )
    pkg_import_parser.add_argument("--zip-path", required=True)
    pkg_import_parser.add_argument("--expected-sha256", required=True)
    pkg_import_parser.add_argument("--public-key-b64", required=True)

    args = parser.parse_args(argv)
    if args.command == "seed-admin":
        session = get_session_factory()()
        try:
            user, created, uri = seed_admin_user(
                session,
                email=args.email,
                full_name=args.full_name,
                password=args.password,
                role=UserRole(args.role),
                enable_mfa=bool(args.enable_mfa),
            )
            action = "Created" if created else "Already exists"
            print(f"{action}: {user.email} (role={user.role}, status={user.status})")
            if uri:
                print(f"MFA Provisioning URI (store securely): {uri}")
            return 0
        finally:
            session.close()
    if args.command == "import-sc-judgments":
        session = get_session_factory()()
        try:
            settings = get_settings()
            storage = get_object_storage()
            ocr_engine = get_ocr_engine()
            feed: JudgmentArchiveFeed
            if args.source == "local":
                if not args.path:
                    print("Error: --path is required when --source local", file=sys.stderr)
                    return 2
                feed = LocalJudgmentArchiveFeed(Path(args.path))
            else:
                feed = AwsOpenDataSupremeCourtFeed()

            summary = run_judgment_import(
                session,
                storage=storage,
                ocr_engine=ocr_engine,
                settings=settings,
                feed=feed,
                actor_id=None,
                year_filter=args.year,
                limit=args.limit,
                resume=not args.no_resume,
                publish_verified=not args.review_only,
                request_id="cli-import",
            )
            print(
                f"Imported={summary.processed_count} Skipped={summary.skipped_count} "
                f"Failed={summary.failed_count} Cursor={summary.last_cursor}"
            )
            return 0 if summary.failed_count == 0 else 1
        finally:
            session.close()
    if args.command == "run-retrieval-benchmark":
        manifest_path = Path(args.manifest)
        if not manifest_path.exists():
            print(f"Error: benchmark manifest not found: {manifest_path}", file=sys.stderr)
            return 2
        session = get_session_factory()()
        try:
            settings = get_settings()
            cases = load_benchmark_cases(manifest_path)
            report = asyncio.run(
                run_retrieval_benchmark(
                    session,
                    cases=cases,
                    embedder=get_embedding_provider(settings),
                    vector_store=get_vector_store(settings),
                    keyword_search=SqlKeywordSearch(session),
                    reranker=get_rerank_provider(settings),
                    top_k=args.top_k,
                )
            )
            print(
                json.dumps(
                    {
                        "total_cases": report.total_cases,
                        "passed_cases": report.passed_cases,
                        "recall_at_10": report.recall_at_10,
                        "mrr": report.mrr,
                        "primary_authority_top1_rate": report.primary_authority_top1_rate,
                        "failures_by_type": report.failures_by_type,
                    },
                    indent=2,
                )
            )
            return 0 if report.passed_cases == report.total_cases else 1
        finally:
            session.close()
    if args.command == "seed-demo":
        session = get_session_factory()()
        try:
            settings = get_settings()
            demo = seed_fictional_demo_data(
                session,
                settings=settings,
                embedder=get_embedding_provider(settings),
                vector_store=get_vector_store(settings),
            )
            print(
                f"Demo seeded: docs={demo.created_documents} chunks={demo.created_chunks} "
                f"user={demo.demo_user_email} case={demo.demo_case_title}"
            )
            return 0
        finally:
            session.close()
    if args.command == "backup-create":
        session = get_session_factory()()
        try:
            backup_res = create_portable_backup(
                session,
                storage=get_object_storage(),
                bundle_dir=Path(args.output_dir),
            )
            print(
                f"Backup created: dir={backup_res.bundle_dir} tables={backup_res.tables_count} "
                f"rows={backup_res.rows_count} objects={backup_res.objects_count} "
                f"manifest_sha256={backup_res.manifest_sha256}"
            )
            return 0
        finally:
            session.close()
    if args.command == "backup-restore":
        session = get_session_factory()()
        try:
            restore_res = restore_portable_backup(
                session,
                storage=get_object_storage(),
                bundle_dir=Path(args.bundle_dir),
                verify_only=bool(args.verify_only),
            )
            mode = "Verified" if args.verify_only else "Restored"
            print(
                f"{mode}: dir={restore_res.bundle_dir} tables={restore_res.tables_count} "
                f"rows={restore_res.rows_count} objects={restore_res.objects_count}"
            )
            return 0
        finally:
            session.close()
    if args.command == "build-signed-package":
        session = get_session_factory()()
        try:
            pkg = build_signed_knowledge_package(
                session,
                version=args.version,
                edition_compatibility=args.edition,
                storage=get_object_storage(),
                settings=get_settings(),
                request_id="cli-package-build",
            )
            print(
                f"Signed package built: id={pkg.package_id} docs={pkg.document_count} "
                f"chunks={pkg.chunk_count} bundle_sha256={pkg.bundle_sha256} "
                f"public_key_b64={pkg.public_key_b64}"
            )
            return 0
        finally:
            session.close()
    if args.command == "verify-signed-package":
        zip_bytes = Path(args.zip_path).read_bytes()
        ver = verify_signed_package_bytes(
            zip_bytes,
            expected_bundle_sha256=args.expected_sha256,
            expected_public_key_b64=args.public_key_b64,
        )
        print(
            json.dumps(
                {
                    "valid": ver.valid,
                    "signature_valid": ver.signature_valid,
                    "manifest_hash_valid": ver.manifest_hash_valid,
                    "bundle_hash_valid": ver.bundle_hash_valid,
                    "chunks_hash_valid": ver.chunks_hash_valid,
                    "verified_documents": ver.verified_documents,
                    "errors": ver.errors,
                },
                indent=2,
            )
        )
        return 0 if ver.valid else 1
    if args.command == "import-signed-package":
        session = get_session_factory()()
        try:
            settings = get_settings()
            imp = asyncio.run(
                import_signed_package_offline(
                    session,
                    bundle_bytes=Path(args.zip_path).read_bytes(),
                    expected_bundle_sha256=args.expected_sha256,
                    expected_public_key_b64=args.public_key_b64,
                    storage=get_object_storage(),
                    embedder=get_embedding_provider(settings),
                    vector_store=get_vector_store(settings),
                    actor_id=None,
                    request_id="cli-offline-import",
                )
            )
            print(
                f"Offline package imported: id={imp.package_id} "
                f"imported_docs={imp.imported_documents} skipped={imp.skipped_documents} "
                f"imported_chunks={imp.imported_chunks}"
            )
            return 0
        finally:
            session.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
