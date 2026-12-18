"""Add model_catalogue, update_runs, and data_packages tables for Phase 12.

Revision ID: 0012_updates_models_packages
Revises: 0011_case_reports
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_updates_models_packages"
down_revision: str | Sequence[str] | None = "0011_case_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_catalogue",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model_format", sa.String(length=32), nullable=False),
        sa.Column("version_tag", sa.String(length=64), nullable=False),
        sa.Column("sha256_digest", sa.String(length=64), nullable=True),
        sa.Column("licence", sa.String(length=200), nullable=False),
        sa.Column("commercial_use_allowed", sa.Boolean(), nullable=False),
        sa.Column("context_length", sa.Integer(), nullable=True),
        sa.Column("supports_hindi", sa.Boolean(), nullable=False),
        sa.Column("offline_compatible", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("download_source_url", sa.String(length=1000), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_model_catalogue_name", "model_catalogue", ["name"], unique=True)
    op.create_index("ix_model_catalogue_role", "model_catalogue", ["role"], unique=False)
    op.create_index("ix_model_catalogue_is_active", "model_catalogue", ["is_active"], unique=False)

    op.create_table(
        "update_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("triggered_by_id", sa.Uuid(), nullable=True),
        sa.Column("trigger_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("discovered_count", sa.Integer(), nullable=False),
        sa.Column("staged_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["triggered_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_update_runs_source_id", "update_runs", ["source_id"], unique=False)
    op.create_index("ix_update_runs_status", "update_runs", ["status"], unique=False)

    op.create_table(
        "data_packages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("package_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("edition_compatibility", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("document_count", sa.Integer(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("bundle_file_key", sa.String(length=500), nullable=False),
        sa.Column("bundle_size_bytes", sa.Integer(), nullable=False),
        sa.Column("bundle_sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("signature_algorithm", sa.String(length=32), nullable=False),
        sa.Column("signature_b64", sa.Text(), nullable=False),
        sa.Column("public_key_b64", sa.String(length=128), nullable=False),
        sa.Column("manifest_json", sa.JSON(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_id"),
    )
    op.create_index("ix_data_packages_package_id", "data_packages", ["package_id"], unique=True)
    op.create_index("ix_data_packages_version", "data_packages", ["version"], unique=False)
    op.create_index("ix_data_packages_status", "data_packages", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_data_packages_status", table_name="data_packages")
    op.drop_index("ix_data_packages_version", table_name="data_packages")
    op.drop_index("ix_data_packages_package_id", table_name="data_packages")
    op.drop_table("data_packages")

    op.drop_index("ix_update_runs_status", table_name="update_runs")
    op.drop_index("ix_update_runs_source_id", table_name="update_runs")
    op.drop_table("update_runs")

    op.drop_index("ix_model_catalogue_is_active", table_name="model_catalogue")
    op.drop_index("ix_model_catalogue_role", table_name="model_catalogue")
    op.drop_index("ix_model_catalogue_name", table_name="model_catalogue")
    op.drop_table("model_catalogue")
