"""Shared strict development-database target guard for opt-in live PostgreSQL tests.

Never prints secrets, passwords, full URIs, or Supabase project references.
"""

from __future__ import annotations

import os
import urllib.parse

import pytest
from sqlalchemy import text

EXPECTED_DEV_POOLER_HOST = "aws-0-ap-south-1.pooler.supabase.com"
EXPECTED_DEV_DB_NAME = "postgres"
EXPECTED_DEV_ROLE_PORTS = {
    "pr_migrator": 5432,
    "pr_app_rw": 6543,
    "pr_readonly": 5432,
}


def _validate_url(label: str, raw_url: str, expected_role: str, expected_ref: str | None) -> None:
    u = urllib.parse.urlparse(raw_url)
    qs = urllib.parse.parse_qs(u.query)
    if u.scheme != "postgresql+psycopg":
        pytest.exit(f"[{label}] Unexpected DB scheme (expected postgresql+psycopg).", returncode=2)
    if (u.hostname or "").lower() != EXPECTED_DEV_POOLER_HOST:
        pytest.exit(
            f"[{label}] Refusing live test: host does not match approved dev pooler ({EXPECTED_DEV_POOLER_HOST}).",
            returncode=2,
        )
    if u.port != EXPECTED_DEV_ROLE_PORTS[expected_role]:
        pytest.exit(
            f"[{label}] Refusing live test: port {u.port} does not match expected {EXPECTED_DEV_ROLE_PORTS[expected_role]} for {expected_role}.",
            returncode=2,
        )
    if u.path.lstrip("/") != EXPECTED_DEV_DB_NAME:
        pytest.exit(f"[{label}] Refusing live test: database name is not '{EXPECTED_DEV_DB_NAME}'.", returncode=2)
    if qs.get("sslmode") != ["verify-full"]:
        pytest.exit(f"[{label}] Refusing live test: sslmode must be verify-full.", returncode=2)

    username = u.username or ""
    role_prefix, sep, ref_suffix = username.partition(".")
    if role_prefix != expected_role:
        pytest.exit(f"[{label}] Refusing live test: unexpected DB role prefix.", returncode=2)
    if expected_ref and (not sep or ref_suffix != expected_ref):
        pytest.exit(f"[{label}] Refusing live test: DB target does not match PULSEROUTE_EXPECTED_DB_REF.", returncode=2)


def assert_safe_dev_db_target() -> None:
    """Fail-closed check executed before any live DB test connects."""
    env_name = (os.getenv("APP_ENV") or os.getenv("PULSEROUTE_ENV") or "").strip().lower()
    if env_name in {"prod", "production"}:
        pytest.exit("Refusing to run live DB tests against a production environment.", returncode=2)

    expected_ref = (os.getenv("PULSEROUTE_EXPECTED_DB_REF") or "").strip() or None

    from app.db.config import (
        get_migration_database_url,
        get_readonly_database_url,
        get_runtime_database_url,
    )

    _validate_url("DATABASE_URL", get_runtime_database_url(), "pr_app_rw", expected_ref)
    _validate_url("MIGRATION_DATABASE_URL", get_migration_database_url(), "pr_migrator", expected_ref)
    _validate_url("READONLY_DATABASE_URL", get_readonly_database_url(), "pr_readonly", expected_ref)


def verify_connected_dev_database(conn, expected_role: str) -> None:
    """Verify live session identity after connecting."""
    db_name, user_name, schema_exists = conn.execute(
        text(
            "SELECT current_database(), current_user, "
            "EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'pulseroute')"
        )
    ).one()
    if db_name != EXPECTED_DEV_DB_NAME:
        pytest.exit(f"Refusing live test: connected to unexpected database '{db_name}'.", returncode=2)
    if user_name != expected_role:
        pytest.exit(f"Refusing live test: connected as unexpected role (expected {expected_role}).", returncode=2)
    if not schema_exists:
        pytest.exit("Refusing live test: private schema 'pulseroute' missing.", returncode=2)
