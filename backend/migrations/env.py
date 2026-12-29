"""Alembic migration environment supporting PostgreSQL and SQLite test databases."""

from logging.config import fileConfig

import app.assistant.models  # noqa: F401
import app.auth.models  # noqa: F401
import app.books.models  # noqa: F401
import app.case_intelligence.models  # noqa: F401
import app.cases.models  # noqa: F401
import app.ingestion.models  # noqa: F401
import app.judgments.models  # noqa: F401
import app.legal.models  # noqa: F401
import app.rag.models  # noqa: F401
import app.reports.models  # noqa: F401
import app.updates.models  # noqa: F401
from alembic import context
from app.core.config import get_settings
from app.db.base import Base
from sqlalchemy import engine_from_config, pool, text

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Resolve database URL from Alembic override or application environment settings."""
    configured_url = config.get_main_option("sqlalchemy.url")
    if configured_url:
        return configured_url
    return get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    """Run migrations in offline SQL generation mode."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against an active database engine."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_database_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            # Revision IDs exceed Alembic's default VARCHAR(32) on PostgreSQL
            # (e.g. '0010_case_intelligence_strategy_exposure' is 40 chars).
            connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS alembic_version ("
                    "version_num VARCHAR(64) NOT NULL, "
                    "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
                )
            )
            connection.execute(
                text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)")
            )
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=connection.dialect.name == "sqlite",
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
