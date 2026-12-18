"""Add owner-isolated case_reports table with PostgreSQL RLS policies.

Revision ID: 0011_case_reports
Revises: 0010_case_intelligence_strategy_exposure
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_case_reports"
down_revision: str | Sequence[str] | None = "0010_case_intelligence_strategy_exposure"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "case_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("file_key", sa.String(length=500), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_reports_owner_id", "case_reports", ["owner_id"], unique=False)
    op.create_index("ix_case_reports_case_id", "case_reports", ["case_id"], unique=False)
    op.create_index("ix_case_reports_report_type", "case_reports", ["report_type"], unique=False)
    op.create_index("ix_case_reports_status", "case_reports", ["status"], unique=False)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("ALTER TABLE case_reports ENABLE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                "CREATE POLICY owner_isolation_case_reports ON case_reports "
                "USING (owner_id::text = current_setting('app.current_user_id', true)) "
                "WITH CHECK (owner_id::text = current_setting('app.current_user_id', true))"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP POLICY IF EXISTS owner_isolation_case_reports ON case_reports"))
        op.execute(sa.text("ALTER TABLE case_reports DISABLE ROW LEVEL SECURITY"))

    op.drop_index("ix_case_reports_status", table_name="case_reports")
    op.drop_index("ix_case_reports_report_type", table_name="case_reports")
    op.drop_index("ix_case_reports_case_id", table_name="case_reports")
    op.drop_index("ix_case_reports_owner_id", table_name="case_reports")
    op.drop_table("case_reports")
