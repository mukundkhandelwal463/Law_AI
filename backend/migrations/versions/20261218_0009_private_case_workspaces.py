"""Add private owner-isolated case workspace tables with PostgreSQL RLS policies.

Revision ID: 0009_private_case_workspaces
Revises: 0008_books_licences_academic
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_private_case_workspaces"
down_revision: str | Sequence[str] | None = "0008_books_licences_academic"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "cases",
    "case_parties",
    "case_documents",
    "case_facts",
    "case_issues",
    "case_events",
    "case_evidence",
    "analyses",
)


def upgrade() -> None:
    op.create_table(
        "cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("user_role", sa.String(length=64), nullable=False),
        sa.Column("court_name", sa.String(length=255), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("case_number", sa.String(length=200), nullable=True),
        sa.Column("current_stage", sa.String(length=128), nullable=True),
        sa.Column("incident_date", sa.Date(), nullable=True),
        sa.Column("filing_date", sa.Date(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("relief_sought", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cases_owner_id", "cases", ["owner_id"], unique=False)
    op.create_index("ix_cases_category", "cases", ["category"], unique=False)
    op.create_index("ix_cases_incident_date", "cases", ["incident_date"], unique=False)
    op.create_index("ix_cases_status", "cases", ["status"], unique=False)

    op.create_table(
        "case_parties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_parties_owner_id", "case_parties", ["owner_id"], unique=False)
    op.create_index("ix_case_parties_case_id", "case_parties", ["case_id"], unique=False)

    op.create_table(
        "case_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("case_doc_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("file_key", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("ocr_used", sa.Boolean(), nullable=False),
        sa.Column("ocr_confidence", sa.Float(), nullable=True),
        sa.Column("extraction_warnings", sa.JSON(), nullable=True),
        sa.Column("document_date", sa.Date(), nullable=True),
        sa.Column("source_label", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "sha256", name="uq_case_doc_sha256"),
    )
    op.create_index("ix_case_documents_owner_id", "case_documents", ["owner_id"], unique=False)
    op.create_index("ix_case_documents_case_id", "case_documents", ["case_id"], unique=False)
    op.create_index(
        "ix_case_documents_case_doc_type", "case_documents", ["case_doc_type"], unique=False
    )
    op.create_index("ix_case_documents_sha256", "case_documents", ["sha256"], unique=False)

    op.create_table(
        "case_facts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("fact_category", sa.String(length=32), nullable=False),
        sa.Column("fact_text", sa.Text(), nullable=False),
        sa.Column("source_quote", sa.Text(), nullable=True),
        sa.Column("verified_by_user", sa.Boolean(), nullable=False),
        sa.Column("user_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_document_id"], ["case_documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_facts_owner_id", "case_facts", ["owner_id"], unique=False)
    op.create_index("ix_case_facts_case_id", "case_facts", ["case_id"], unique=False)
    op.create_index(
        "ix_case_facts_source_document_id", "case_facts", ["source_document_id"], unique=False
    )
    op.create_index("ix_case_facts_fact_category", "case_facts", ["fact_category"], unique=False)

    op.create_table(
        "case_issues",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=True),
        sa.Column("issue_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("applicable_provisions", sa.JSON(), nullable=True),
        sa.Column("missing_facts", sa.JSON(), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_document_id"], ["case_documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_issues_owner_id", "case_issues", ["owner_id"], unique=False)
    op.create_index("ix_case_issues_case_id", "case_issues", ["case_id"], unique=False)
    op.create_index("ix_case_issues_issue_type", "case_issues", ["issue_type"], unique=False)

    op.create_table(
        "case_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("date_label", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_document_id"], ["case_documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_events_owner_id", "case_events", ["owner_id"], unique=False)
    op.create_index("ix_case_events_case_id", "case_events", ["case_id"], unique=False)
    op.create_index("ix_case_events_event_date", "case_events", ["event_date"], unique=False)
    op.create_index("ix_case_events_event_type", "case_events", ["event_type"], unique=False)
    op.create_index(
        "ix_case_events_verification_status", "case_events", ["verification_status"], unique=False
    )

    op.create_table(
        "case_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("case_document_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("evidence_type", sa.String(length=64), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=True),
        sa.Column("source_party", sa.String(length=255), nullable=True),
        sa.Column("relevant_pages", sa.String(length=64), nullable=True),
        sa.Column("legal_issue_supported", sa.String(length=300), nullable=True),
        sa.Column("evidence_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["case_document_id"], ["case_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_evidence_owner_id", "case_evidence", ["owner_id"], unique=False)
    op.create_index("ix_case_evidence_case_id", "case_evidence", ["case_id"], unique=False)
    op.create_index(
        "ix_case_evidence_evidence_status", "case_evidence", ["evidence_status"], unique=False
    )

    op.create_table(
        "analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("criminal_regime", sa.String(length=64), nullable=True),
        sa.Column("applicable_codes_json", sa.JSON(), nullable=True),
        sa.Column("claims_json", sa.JSON(), nullable=True),
        sa.Column("defences_json", sa.JSON(), nullable=True),
        sa.Column("relief_requested_json", sa.JSON(), nullable=True),
        sa.Column("missing_information_json", sa.JSON(), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("analysis_warnings_json", sa.JSON(), nullable=True),
        sa.Column("extra_metadata_json", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analyses_owner_id", "analyses", ["owner_id"], unique=False)
    op.create_index("ix_analyses_case_id", "analyses", ["case_id"], unique=False)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in _RLS_TABLES:
            op.execute(sa.text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY"))
            op.execute(
                sa.text(
                    f"CREATE POLICY owner_isolation_{tbl} ON {tbl} "
                    "USING (owner_id::text = current_setting('app.current_user_id', true)) "
                    "WITH CHECK (owner_id::text = current_setting('app.current_user_id', true))"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in _RLS_TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS owner_isolation_{tbl} ON {tbl}"))
            op.execute(sa.text(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY"))

    op.drop_index("ix_analyses_case_id", table_name="analyses")
    op.drop_index("ix_analyses_owner_id", table_name="analyses")
    op.drop_table("analyses")

    op.drop_index("ix_case_evidence_evidence_status", table_name="case_evidence")
    op.drop_index("ix_case_evidence_case_id", table_name="case_evidence")
    op.drop_index("ix_case_evidence_owner_id", table_name="case_evidence")
    op.drop_table("case_evidence")

    op.drop_index("ix_case_events_verification_status", table_name="case_events")
    op.drop_index("ix_case_events_event_type", table_name="case_events")
    op.drop_index("ix_case_events_event_date", table_name="case_events")
    op.drop_index("ix_case_events_case_id", table_name="case_events")
    op.drop_index("ix_case_events_owner_id", table_name="case_events")
    op.drop_table("case_events")

    op.drop_index("ix_case_issues_issue_type", table_name="case_issues")
    op.drop_index("ix_case_issues_case_id", table_name="case_issues")
    op.drop_index("ix_case_issues_owner_id", table_name="case_issues")
    op.drop_table("case_issues")

    op.drop_index("ix_case_facts_fact_category", table_name="case_facts")
    op.drop_index("ix_case_facts_source_document_id", table_name="case_facts")
    op.drop_index("ix_case_facts_case_id", table_name="case_facts")
    op.drop_index("ix_case_facts_owner_id", table_name="case_facts")
    op.drop_table("case_facts")

    op.drop_index("ix_case_documents_sha256", table_name="case_documents")
    op.drop_index("ix_case_documents_case_doc_type", table_name="case_documents")
    op.drop_index("ix_case_documents_case_id", table_name="case_documents")
    op.drop_index("ix_case_documents_owner_id", table_name="case_documents")
    op.drop_table("case_documents")

    op.drop_index("ix_case_parties_case_id", table_name="case_parties")
    op.drop_index("ix_case_parties_owner_id", table_name="case_parties")
    op.drop_table("case_parties")

    op.drop_index("ix_cases_status", table_name="cases")
    op.drop_index("ix_cases_incident_date", table_name="cases")
    op.drop_index("ix_cases_category", table_name="cases")
    op.drop_index("ix_cases_owner_id", table_name="cases")
    op.drop_table("cases")
