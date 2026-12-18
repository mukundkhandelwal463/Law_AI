"""Add books, book_editions, book_licences, book_chapters, & academic_publications tables.

Revision ID: 0008_books_licences_academic
Revises: 0007_chat_sessions_messages
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_books_licences_academic"
down_revision: str | Sequence[str] | None = "0007_chat_sessions_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("authors", sa.JSON(), nullable=False),
        sa.Column("publisher", sa.String(length=300), nullable=True),
        sa.Column("isbn", sa.String(length=32), nullable=True),
        sa.Column("subject_category", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("authority_level", sa.String(length=16), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_books_title", "books", ["title"], unique=False)
    op.create_index("ix_books_isbn", "books", ["isbn"], unique=False)
    op.create_index("ix_books_subject_category", "books", ["subject_category"], unique=False)
    op.create_index("ix_books_authority_level", "books", ["authority_level"], unique=False)
    op.create_index("ix_books_status", "books", ["status"], unique=False)

    op.create_table(
        "book_editions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("edition_label", sa.String(length=128), nullable=False),
        sa.Column("publication_year", sa.Integer(), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("last_verified_date", sa.Date(), nullable=True),
        sa.Column("isbn", sa.String(length=32), nullable=True),
        sa.Column("is_current_edition", sa.Boolean(), nullable=False),
        sa.Column("ingest_status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_book_editions_book_id", "book_editions", ["book_id"], unique=False)
    op.create_index("ix_book_editions_document_id", "book_editions", ["document_id"], unique=False)
    op.create_index(
        "ix_book_editions_publication_year", "book_editions", ["publication_year"], unique=False
    )
    op.create_index(
        "ix_book_editions_ingest_status", "book_editions", ["ingest_status"], unique=False
    )

    op.create_table(
        "book_licences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(), nullable=False),
        sa.Column("licence_type", sa.String(length=64), nullable=False),
        sa.Column("holder_name", sa.String(length=300), nullable=False),
        sa.Column("permission_document_key", sa.String(length=500), nullable=True),
        sa.Column("permission_sha256", sa.String(length=64), nullable=True),
        sa.Column("permission_note", sa.Text(), nullable=True),
        sa.Column("redistributable", sa.Boolean(), nullable=False),
        sa.Column("approved_for_ingestion", sa.Boolean(), nullable=False),
        sa.Column("verified_by_id", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["edition_id"], ["book_editions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_book_licences_edition_id", "book_licences", ["edition_id"], unique=False)
    op.create_index(
        "ix_book_licences_licence_type", "book_licences", ["licence_type"], unique=False
    )
    op.create_index(
        "ix_book_licences_approved_for_ingestion",
        "book_licences",
        ["approved_for_ingestion"],
        unique=False,
    )

    op.create_table(
        "book_chapters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(), nullable=False),
        sa.Column("chapter_number", sa.Integer(), nullable=False),
        sa.Column("chapter_title", sa.String(length=500), nullable=False),
        sa.Column("section_heading", sa.String(length=500), nullable=True),
        sa.Column("page_from", sa.Integer(), nullable=True),
        sa.Column("page_to", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["edition_id"], ["book_editions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_book_chapters_edition_id", "book_chapters", ["edition_id"], unique=False)
    op.create_index(
        "ix_book_chapters_chapter_number", "book_chapters", ["chapter_number"], unique=False
    )

    op.create_table(
        "academic_publications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("authors", sa.JSON(), nullable=False),
        sa.Column("journal_or_venue", sa.String(length=300), nullable=False),
        sa.Column("publication_year", sa.Integer(), nullable=False),
        sa.Column("doi_or_identifier", sa.String(length=128), nullable=True),
        sa.Column("subject_category", sa.String(length=64), nullable=False),
        sa.Column("licence_type", sa.String(length=64), nullable=False),
        sa.Column("permission_document_key", sa.String(length=500), nullable=True),
        sa.Column("approved_for_ingestion", sa.Boolean(), nullable=False),
        sa.Column("authority_level", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_academic_publications_document_id",
        "academic_publications",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        "ix_academic_publications_title", "academic_publications", ["title"], unique=False
    )
    op.create_index(
        "ix_academic_publications_publication_year",
        "academic_publications",
        ["publication_year"],
        unique=False,
    )
    op.create_index(
        "ix_academic_publications_subject_category",
        "academic_publications",
        ["subject_category"],
        unique=False,
    )
    op.create_index(
        "ix_academic_publications_approved_for_ingestion",
        "academic_publications",
        ["approved_for_ingestion"],
        unique=False,
    )
    op.create_index(
        "ix_academic_publications_authority_level",
        "academic_publications",
        ["authority_level"],
        unique=False,
    )
    op.create_index(
        "ix_academic_publications_status", "academic_publications", ["status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_academic_publications_status", table_name="academic_publications")
    op.drop_index("ix_academic_publications_authority_level", table_name="academic_publications")
    op.drop_index(
        "ix_academic_publications_approved_for_ingestion",
        table_name="academic_publications",
    )
    op.drop_index("ix_academic_publications_subject_category", table_name="academic_publications")
    op.drop_index("ix_academic_publications_publication_year", table_name="academic_publications")
    op.drop_index("ix_academic_publications_title", table_name="academic_publications")
    op.drop_index("ix_academic_publications_document_id", table_name="academic_publications")
    op.drop_table("academic_publications")

    op.drop_index("ix_book_chapters_chapter_number", table_name="book_chapters")
    op.drop_index("ix_book_chapters_edition_id", table_name="book_chapters")
    op.drop_table("book_chapters")

    op.drop_index("ix_book_licences_approved_for_ingestion", table_name="book_licences")
    op.drop_index("ix_book_licences_licence_type", table_name="book_licences")
    op.drop_index("ix_book_licences_edition_id", table_name="book_licences")
    op.drop_table("book_licences")

    op.drop_index("ix_book_editions_ingest_status", table_name="book_editions")
    op.drop_index("ix_book_editions_publication_year", table_name="book_editions")
    op.drop_index("ix_book_editions_document_id", table_name="book_editions")
    op.drop_index("ix_book_editions_book_id", table_name="book_editions")
    op.drop_table("book_editions")

    op.drop_index("ix_books_status", table_name="books")
    op.drop_index("ix_books_authority_level", table_name="books")
    op.drop_index("ix_books_subject_category", table_name="books")
    op.drop_index("ix_books_isbn", table_name="books")
    op.drop_index("ix_books_title", table_name="books")
    op.drop_table("books")
