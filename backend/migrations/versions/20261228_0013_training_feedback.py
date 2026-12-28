"""Add opt-in PII-redacted training_feedback table for DPDP-safe future model training.

Revision ID: 0013_training_feedback
Revises: 0012_updates_models_packages
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_training_feedback"
down_revision: str | Sequence[str] | None = "0012_updates_models_packages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("rating", sa.String(length=8), nullable=False),
        sa.Column("training_consent", sa.Boolean(), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("question_redacted", sa.Text(), nullable=False),
        sa.Column("answer_redacted", sa.Text(), nullable=False),
        sa.Column("correction_note_redacted", sa.Text(), nullable=True),
        sa.Column("domain_tag", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_training_feedback_owner_id", "training_feedback", ["owner_id"])
    op.create_index("ix_training_feedback_message_id", "training_feedback", ["message_id"])
    op.create_index("ix_training_feedback_rating", "training_feedback", ["rating"])
    op.create_index("ix_training_feedback_domain_tag", "training_feedback", ["domain_tag"])


def downgrade() -> None:
    op.drop_index("ix_training_feedback_domain_tag", table_name="training_feedback")
    op.drop_index("ix_training_feedback_rating", table_name="training_feedback")
    op.drop_index("ix_training_feedback_message_id", table_name="training_feedback")
    op.drop_index("ix_training_feedback_owner_id", table_name="training_feedback")
    op.drop_table("training_feedback")
