"""Add courts, judgments, judgment_paragraphs, citations, treatments, and import_checkpoints.

Revision ID: 0005_courts_judgments_citations
Revises: 0004_constitution_legislation
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_courts_judgments_citations"
down_revision: str | Sequence[str] | None = "0004_constitution_legislation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "courts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_code", sa.String(length=32), nullable=False),
        sa.Column("level", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("official_url", sa.String(length=500), nullable=True),
        sa.Column("binding_scope", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courts")),
        sa.UniqueConstraint("short_code", name=op.f("uq_courts_short_code")),
    )
    op.create_index(op.f("ix_courts_level"), "courts", ["level"])
    op.create_index(op.f("ix_courts_name"), "courts", ["name"], unique=True)
    op.create_index(op.f("ix_courts_state"), "courts", ["state"])

    op.create_table(
        "judgments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("court_id", sa.Uuid(), nullable=False),
        sa.Column("record_type", sa.String(length=32), nullable=False),
        sa.Column("case_title", sa.String(length=500), nullable=False),
        sa.Column("case_number", sa.String(length=200), nullable=False),
        sa.Column("neutral_citation", sa.String(length=128), nullable=True),
        sa.Column("reported_citation", sa.String(length=255), nullable=True),
        sa.Column("bench", sa.String(length=255), nullable=True),
        sa.Column("judges", sa.JSON(), nullable=True),
        sa.Column("decision_date", sa.Date(), nullable=True),
        sa.Column("disposal", sa.String(length=128), nullable=True),
        sa.Column("acts_referenced", sa.JSON(), nullable=True),
        sa.Column("sections_referenced", sa.JSON(), nullable=True),
        sa.Column("articles_referenced", sa.JSON(), nullable=True),
        sa.Column("external_record_key", sa.String(length=500), nullable=True),
        sa.Column("attribution", sa.String(length=500), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["court_id"],
            ["courts.id"],
            name=op.f("fk_judgments_court_id_courts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_judgments_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_judgments")),
    )
    op.create_index(op.f("ix_judgments_case_number"), "judgments", ["case_number"])
    op.create_index(op.f("ix_judgments_case_title"), "judgments", ["case_title"])
    op.create_index(op.f("ix_judgments_court_id"), "judgments", ["court_id"])
    op.create_index(op.f("ix_judgments_decision_date"), "judgments", ["decision_date"])
    op.create_index(op.f("ix_judgments_disposal"), "judgments", ["disposal"])
    op.create_index(op.f("ix_judgments_document_id"), "judgments", ["document_id"], unique=True)
    op.create_index(
        op.f("ix_judgments_external_record_key"),
        "judgments",
        ["external_record_key"],
        unique=True,
    )
    op.create_index(op.f("ix_judgments_neutral_citation"), "judgments", ["neutral_citation"])
    op.create_index(op.f("ix_judgments_record_type"), "judgments", ["record_type"])
    op.create_index(op.f("ix_judgments_reported_citation"), "judgments", ["reported_citation"])
    op.create_index(op.f("ix_judgments_verification_status"), "judgments", ["verification_status"])

    op.create_table(
        "judgment_paragraphs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("judgment_id", sa.Uuid(), nullable=False),
        sa.Column("para_number", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_judgment_paragraphs_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_judgment_paragraphs")),
    )
    op.create_index(
        op.f("ix_judgment_paragraphs_judgment_id"),
        "judgment_paragraphs",
        ["judgment_id"],
    )
    op.create_index(
        op.f("ix_judgment_paragraphs_para_number"),
        "judgment_paragraphs",
        ["para_number"],
    )

    op.create_table(
        "citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("from_document_id", sa.Uuid(), nullable=False),
        sa.Column("to_document_id", sa.Uuid(), nullable=True),
        sa.Column("to_provision_id", sa.Uuid(), nullable=True),
        sa.Column("cited_label", sa.String(length=300), nullable=False),
        sa.Column("para_number", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["from_document_id"],
            ["documents.id"],
            name=op.f("fk_citations_from_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_document_id"],
            ["documents.id"],
            name=op.f("fk_citations_to_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_provision_id"],
            ["provisions.id"],
            name=op.f("fk_citations_to_provision_id_provisions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_citations")),
    )
    op.create_index(op.f("ix_citations_from_document_id"), "citations", ["from_document_id"])
    op.create_index(op.f("ix_citations_to_document_id"), "citations", ["to_document_id"])
    op.create_index(op.f("ix_citations_to_provision_id"), "citations", ["to_provision_id"])

    op.create_table(
        "treatments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("judgment_id", sa.Uuid(), nullable=False),
        sa.Column("earlier_judgment_id", sa.Uuid(), nullable=False),
        sa.Column("relation", sa.String(length=64), nullable=False),
        sa.Column("evidence_para", sa.Integer(), nullable=False),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column("verified_by_id", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["earlier_judgment_id"],
            ["judgments.id"],
            name=op.f("fk_treatments_earlier_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_treatments_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_id"],
            ["users.id"],
            name=op.f("fk_treatments_verified_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_treatments")),
    )
    op.create_index(
        op.f("ix_treatments_earlier_judgment_id"),
        "treatments",
        ["earlier_judgment_id"],
    )
    op.create_index(op.f("ix_treatments_judgment_id"), "treatments", ["judgment_id"])
    op.create_index(op.f("ix_treatments_relation"), "treatments", ["relation"])

    op.create_table(
        "import_checkpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("year_filter", sa.Integer(), nullable=True),
        sa.Column("last_cursor", sa.String(length=500), nullable=True),
        sa.Column("processed_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_checkpoints")),
    )
    op.create_index(
        op.f("ix_import_checkpoints_source_name"),
        "import_checkpoints",
        ["source_name"],
    )
    op.create_index(
        op.f("ix_import_checkpoints_year_filter"),
        "import_checkpoints",
        ["year_filter"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_import_checkpoints_year_filter"), table_name="import_checkpoints")
    op.drop_index(op.f("ix_import_checkpoints_source_name"), table_name="import_checkpoints")
    op.drop_table("import_checkpoints")

    op.drop_index(op.f("ix_treatments_relation"), table_name="treatments")
    op.drop_index(op.f("ix_treatments_judgment_id"), table_name="treatments")
    op.drop_index(op.f("ix_treatments_earlier_judgment_id"), table_name="treatments")
    op.drop_table("treatments")

    op.drop_index(op.f("ix_citations_to_provision_id"), table_name="citations")
    op.drop_index(op.f("ix_citations_to_document_id"), table_name="citations")
    op.drop_index(op.f("ix_citations_from_document_id"), table_name="citations")
    op.drop_table("citations")

    op.drop_index(op.f("ix_judgment_paragraphs_para_number"), table_name="judgment_paragraphs")
    op.drop_index(op.f("ix_judgment_paragraphs_judgment_id"), table_name="judgment_paragraphs")
    op.drop_table("judgment_paragraphs")

    op.drop_index(op.f("ix_judgments_verification_status"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_reported_citation"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_record_type"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_neutral_citation"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_external_record_key"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_document_id"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_disposal"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_decision_date"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_court_id"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_case_title"), table_name="judgments")
    op.drop_index(op.f("ix_judgments_case_number"), table_name="judgments")
    op.drop_table("judgments")

    op.drop_index(op.f("ix_courts_state"), table_name="courts")
    op.drop_index(op.f("ix_courts_name"), table_name="courts")
    op.drop_index(op.f("ix_courts_level"), table_name="courts")
    op.drop_table("courts")
