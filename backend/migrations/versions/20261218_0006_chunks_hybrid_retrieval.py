"""Add chunks table for structure-aware hybrid legal retrieval.

Revision ID: 0006_chunks_hybrid_retrieval
Revises: 0005_courts_judgments_citations
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_chunks_hybrid_retrieval"
down_revision: str | Sequence[str] | None = "0005_courts_judgments_citations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("provision_version_id", sa.Uuid(), nullable=True),
        sa.Column("judgment_id", sa.Uuid(), nullable=True),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("authority_level", sa.String(length=16), nullable=False),
        sa.Column("court_level", sa.String(length=32), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("decision_date", sa.Date(), nullable=True),
        sa.Column("heading_path", sa.String(length=500), nullable=False),
        sa.Column("provision_number", sa.String(length=64), nullable=True),
        sa.Column("page_from", sa.Integer(), nullable=True),
        sa.Column("page_to", sa.Integer(), nullable=True),
        sa.Column("para_from", sa.Integer(), nullable=True),
        sa.Column("para_to", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding_model", sa.String(length=128), nullable=False),
        sa.Column("index_status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_chunks_judgment_id_judgments"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["provision_version_id"],
            ["provision_versions.id"],
            name=op.f("fk_chunks_provision_version_id_provision_versions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
    )
    op.create_index(op.f("ix_chunks_authority_level"), "chunks", ["authority_level"])
    op.create_index(op.f("ix_chunks_court_level"), "chunks", ["court_level"])
    op.create_index(op.f("ix_chunks_decision_date"), "chunks", ["decision_date"])
    op.create_index(op.f("ix_chunks_document_id"), "chunks", ["document_id"])
    op.create_index(op.f("ix_chunks_effective_from"), "chunks", ["effective_from"])
    op.create_index(op.f("ix_chunks_effective_to"), "chunks", ["effective_to"])
    op.create_index(op.f("ix_chunks_index_status"), "chunks", ["index_status"])
    op.create_index(op.f("ix_chunks_judgment_id"), "chunks", ["judgment_id"])
    op.create_index(op.f("ix_chunks_provision_number"), "chunks", ["provision_number"])
    op.create_index(
        op.f("ix_chunks_provision_version_id"),
        "chunks",
        ["provision_version_id"],
    )
    op.create_index(op.f("ix_chunks_source_type"), "chunks", ["source_type"])
    op.create_index(op.f("ix_chunks_state"), "chunks", ["state"])


def downgrade() -> None:
    op.drop_index(op.f("ix_chunks_state"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_source_type"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_provision_version_id"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_provision_number"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_judgment_id"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_index_status"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_effective_to"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_effective_from"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_document_id"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_decision_date"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_court_level"), table_name="chunks")
    op.drop_index(op.f("ix_chunks_authority_level"), table_name="chunks")
    op.drop_table("chunks")
