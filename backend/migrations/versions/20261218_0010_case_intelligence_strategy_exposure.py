"""Add similar_case_results, case_strategies & case_exposure_assessments tables with RLS.

Revision ID: 0010_case_intelligence_strategy_exposure
Revises: 0009_private_case_workspaces
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_case_intelligence_strategy_exposure"
down_revision: str | Sequence[str] | None = "0009_private_case_workspaces"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "similar_case_results",
    "case_strategies",
    "case_exposure_assessments",
)


def upgrade() -> None:
    op.create_table(
        "similar_case_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("judgment_id", sa.Uuid(), nullable=False),
        sa.Column("outcome_bucket", sa.String(length=32), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=False),
        sa.Column("similarities", sa.JSON(), nullable=False),
        sa.Column("differences", sa.JSON(), nullable=False),
        sa.Column("arguments_accepted", sa.JSON(), nullable=False),
        sa.Column("arguments_rejected", sa.JSON(), nullable=False),
        sa.Column("relevant_paragraphs", sa.JSON(), nullable=False),
        sa.Column("subsequent_treatment_summary", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["judgment_id"], ["judgments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_similar_case_results_owner_id", "similar_case_results", ["owner_id"], unique=False
    )
    op.create_index(
        "ix_similar_case_results_case_id", "similar_case_results", ["case_id"], unique=False
    )
    op.create_index(
        "ix_similar_case_results_judgment_id",
        "similar_case_results",
        ["judgment_id"],
        unique=False,
    )
    op.create_index(
        "ix_similar_case_results_outcome_bucket",
        "similar_case_results",
        ["outcome_bucket"],
        unique=False,
    )

    op.create_table(
        "case_strategies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("qualitative_strength", sa.String(length=64), nullable=False),
        sa.Column("strength_factors_json", sa.JSON(), nullable=False),
        sa.Column("strategies_json", sa.JSON(), nullable=False),
        sa.Column("safety_notice", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_strategies_owner_id", "case_strategies", ["owner_id"], unique=False)
    op.create_index("ix_case_strategies_case_id", "case_strategies", ["case_id"], unique=False)
    op.create_index(
        "ix_case_strategies_qualitative_strength",
        "case_strategies",
        ["qualitative_strength"],
        unique=False,
    )

    op.create_table(
        "case_exposure_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("applicable_date", sa.Date(), nullable=True),
        sa.Column("criminal_regime", sa.String(length=64), nullable=True),
        sa.Column("statutory_exposures_json", sa.JSON(), nullable=False),
        sa.Column("minimum_exposure_summary", sa.Text(), nullable=False),
        sa.Column("historical_outcomes_summary", sa.Text(), nullable=False),
        sa.Column("maximum_exposure_summary", sa.Text(), nullable=False),
        sa.Column("civil_exposure_json", sa.JSON(), nullable=True),
        sa.Column("remedies_json", sa.JSON(), nullable=False),
        sa.Column("calculation_notes_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_exposure_assessments_owner_id",
        "case_exposure_assessments",
        ["owner_id"],
        unique=False,
    )
    op.create_index(
        "ix_case_exposure_assessments_case_id",
        "case_exposure_assessments",
        ["case_id"],
        unique=False,
    )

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

    op.drop_index("ix_case_exposure_assessments_case_id", table_name="case_exposure_assessments")
    op.drop_index("ix_case_exposure_assessments_owner_id", table_name="case_exposure_assessments")
    op.drop_table("case_exposure_assessments")

    op.drop_index("ix_case_strategies_qualitative_strength", table_name="case_strategies")
    op.drop_index("ix_case_strategies_case_id", table_name="case_strategies")
    op.drop_index("ix_case_strategies_owner_id", table_name="case_strategies")
    op.drop_table("case_strategies")

    op.drop_index("ix_similar_case_results_outcome_bucket", table_name="similar_case_results")
    op.drop_index("ix_similar_case_results_judgment_id", table_name="similar_case_results")
    op.drop_index("ix_similar_case_results_case_id", table_name="similar_case_results")
    op.drop_index("ix_similar_case_results_owner_id", table_name="similar_case_results")
    op.drop_table("similar_case_results")
