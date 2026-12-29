"""
Alembic environment for PULSEROUTE (Phase 2.2D.3 reflection fix).

Safety guarantees:
- Registers all 55 ORM models strictly under private schema `pulseroute`.
- Keeps `alembic_version` in private schema `pulseroute` (never `public`).
- Uses `include_name` + `include_object` so reflection/autogenerate inspect ONLY
  `pulseroute` (never Supabase-managed `realtime`, `auth`, `storage`, etc.).
- Keeps `search_path = public, extensions` during reflection so SQLAlchemy preserves
  explicit `schema='pulseroute'` while resolving `CITEXT` and `PostGIS` types.
  (Each migration sets `SET LOCAL search_path = pulseroute, extensions` inside its
  own `upgrade()`/`downgrade()` body.)
- Reads ONLY MIGRATION_DATABASE_URL (dedicated role `pr_migrator`, port 5432, sslmode=verify-full).
- Never falls back to ADMIN_SETUP_DATABASE_URL.
- Never prints database passwords, parameters, or full connection strings.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

import app.models  # noqa: F401 — registers all 55 ORM models on Base.metadata
from app.db.base import Base
from app.db.config import get_database_settings, get_migration_database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
DB_SCHEMA = get_database_settings().db_schema


def _include_name(name, type_, parent_names):
    # Restrict schema reflection strictly to our private schema (ignore Supabase schemas).
    if type_ == "schema":
        return name == DB_SCHEMA
    return True


def _include_object(object_, name, type_, reflected, compare_to):
    if type_ == "table":
        if name == "alembic_version":
            return False
        return object_.schema == DB_SCHEMA
    return True


def run_migrations_offline() -> None:
    """Emit SQL offline without connecting to PostgreSQL."""
    context.configure(
        url="postgresql+psycopg://",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=_include_name,
        include_object=_include_object,
        version_table_schema=DB_SCHEMA,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations/checks using MIGRATION_DATABASE_URL (`pr_migrator`, strict TLS)."""
    url = get_migration_database_url()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 10,
            # Keep `pulseroute` out of default search_path so SQLAlchemy preserves explicit
            # schema='pulseroute' during reflection while resolving CITEXT/PostGIS in extensions.
            "options": "-c search_path=public,extensions -c lock_timeout=5s -c statement_timeout=60s",
        },
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=_include_name,
            include_object=_include_object,
            version_table_schema=DB_SCHEMA,
            compare_type=True,
        )
        with context.begin_transaction():
            connection.execute(text("SET LOCAL lock_timeout = '5s'"))
            connection.execute(text("SET LOCAL statement_timeout = '60s'"))
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
