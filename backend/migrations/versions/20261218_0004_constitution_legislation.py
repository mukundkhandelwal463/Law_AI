"""Add acts, provisions, provision_versions, amendments, and notifications tables.

Revision ID: 0004_constitution_legislation
Revises: 0003_ingestion_sources_review
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_constitution_legislation"
down_revision: str | Sequence[str] | None = "0003_ingestion_sources_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "acts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("short_title", sa.String(length=300), nullable=False),
        sa.Column("act_number", sa.String(length=64), nullable=True),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("jurisdiction", sa.String(length=16), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("enactment_date", sa.Date(), nullable=True),
        sa.Column("assent_date", sa.Date(), nullable=True),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("commencement_date", sa.Date(), nullable=True),
        sa.Column("repeal_date", sa.Date(), nullable=True),
        sa.Column("superseded_by_act_id", sa.Uuid(), nullable=True),
        sa.Column("official_source_url", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_acts_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["superseded_by_act_id"],
            ["acts.id"],
            name=op.f("fk_acts_superseded_by_act_id_acts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acts")),
    )
    op.create_index(op.f("ix_acts_commencement_date"), "acts", ["commencement_date"])
    op.create_index(op.f("ix_acts_document_id"), "acts", ["document_id"])
    op.create_index(op.f("ix_acts_jurisdiction"), "acts", ["jurisdiction"])
    op.create_index(op.f("ix_acts_kind"), "acts", ["kind"])
    op.create_index(op.f("ix_acts_repeal_date"), "acts", ["repeal_date"])
    op.create_index(op.f("ix_acts_short_title"), "acts", ["short_title"])
    op.create_index(op.f("ix_acts_state"), "acts", ["state"])
    op.create_index(op.f("ix_acts_status"), "acts", ["status"])
    op.create_index(op.f("ix_acts_year"), "acts", ["year"])

    op.create_table(
        "provisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("act_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("number", sa.String(length=64), nullable=False),
        sa.Column("heading", sa.String(length=500), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["act_id"],
            ["acts.id"],
            name=op.f("fk_provisions_act_id_acts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["provisions.id"],
            name=op.f("fk_provisions_parent_id_provisions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provisions")),
    )
    op.create_index(op.f("ix_provisions_act_id"), "provisions", ["act_id"])
    op.create_index(op.f("ix_provisions_kind"), "provisions", ["kind"])
    op.create_index(op.f("ix_provisions_number"), "provisions", ["number"])
    op.create_index(op.f("ix_provisions_parent_id"), "provisions", ["parent_id"])

    op.create_table(
        "provision_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provision_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("amended_by_document_id", sa.Uuid(), nullable=True),
        sa.Column("change_note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("penalty_metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(
            ["amended_by_document_id"],
            ["documents.id"],
            name=op.f("fk_provision_versions_amended_by_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["provision_id"],
            ["provisions.id"],
            name=op.f("fk_provision_versions_provision_id_provisions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provision_versions")),
    )
    op.create_index(
        op.f("ix_provision_versions_effective_from"),
        "provision_versions",
        ["effective_from"],
    )
    op.create_index(
        op.f("ix_provision_versions_effective_to"),
        "provision_versions",
        ["effective_to"],
    )
    op.create_index(
        op.f("ix_provision_versions_provision_id"),
        "provision_versions",
        ["provision_id"],
    )

    op.create_table(
        "amendments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_act_id", sa.Uuid(), nullable=False),
        sa.Column("amending_document_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("amending_act_number", sa.String(length=64), nullable=True),
        sa.Column("enactment_date", sa.Date(), nullable=True),
        sa.Column("commencement_date", sa.Date(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("affected_provisions", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(
            ["amending_document_id"],
            ["documents.id"],
            name=op.f("fk_amendments_amending_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_act_id"],
            ["acts.id"],
            name=op.f("fk_amendments_target_act_id_acts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_amendments")),
    )
    op.create_index(op.f("ix_amendments_commencement_date"), "amendments", ["commencement_date"])
    op.create_index(op.f("ix_amendments_target_act_id"), "amendments", ["target_act_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("act_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("notification_number", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=400), nullable=False),
        sa.Column("issued_by", sa.String(length=200), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("official_url", sa.String(length=1000), nullable=True),
        sa.ForeignKeyConstraint(
            ["act_id"],
            ["acts.id"],
            name=op.f("fk_notifications_act_id_acts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_notifications_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(op.f("ix_notifications_act_id"), "notifications", ["act_id"])
    op.create_index(op.f("ix_notifications_effective_date"), "notifications", ["effective_date"])
    op.create_index(
        op.f("ix_notifications_notification_number"),
        "notifications",
        ["notification_number"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_notifications_notification_number"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_effective_date"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_act_id"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_amendments_target_act_id"), table_name="amendments")
    op.drop_index(op.f("ix_amendments_commencement_date"), table_name="amendments")
    op.drop_table("amendments")

    op.drop_index(op.f("ix_provision_versions_provision_id"), table_name="provision_versions")
    op.drop_index(op.f("ix_provision_versions_effective_to"), table_name="provision_versions")
    op.drop_index(op.f("ix_provision_versions_effective_from"), table_name="provision_versions")
    op.drop_table("provision_versions")

    op.drop_index(op.f("ix_provisions_parent_id"), table_name="provisions")
    op.drop_index(op.f("ix_provisions_number"), table_name="provisions")
    op.drop_index(op.f("ix_provisions_kind"), table_name="provisions")
    op.drop_index(op.f("ix_provisions_act_id"), table_name="provisions")
    op.drop_table("provisions")

    op.drop_index(op.f("ix_acts_year"), table_name="acts")
    op.drop_index(op.f("ix_acts_status"), table_name="acts")
    op.drop_index(op.f("ix_acts_state"), table_name="acts")
    op.drop_index(op.f("ix_acts_short_title"), table_name="acts")
    op.drop_index(op.f("ix_acts_repeal_date"), table_name="acts")
    op.drop_index(op.f("ix_acts_kind"), table_name="acts")
    op.drop_index(op.f("ix_acts_jurisdiction"), table_name="acts")
    op.drop_index(op.f("ix_acts_document_id"), table_name="acts")
    op.drop_index(op.f("ix_acts_commencement_date"), table_name="acts")
    op.drop_table("acts")
