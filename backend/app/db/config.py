"""
Database configuration for PULSEROUTE (Phase 2.2A hardened).

Security guarantees:
- STORAGE_BACKEND defaults to "json" so existing JSON runtime stays unaffected.
- Zero network connections are opened on module import.
- Strict allowlist role validation:
    * DATABASE_URL           -> ONLY pr_app_rw (or pr_app_rw.<ref>) on pooler port 6543
    * MIGRATION_DATABASE_URL -> ONLY pr_migrator (or pr_migrator.<ref>) on pooler port 5432
    * READONLY_DATABASE_URL  -> ONLY pr_readonly (or pr_readonly.<ref>) on pooler port 5432
- Never falls back to ADMIN_SETUP_DATABASE_URL.
- Enforces sslmode=verify-full + readable sslrootcert on remote hosts.
- Redacts credentials/project refs in errors and repr.
"""

from __future__ import annotations

import os
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BACKEND_DIR / ".env", override=False)

_SCHEMA_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_POOLER_HOST_RE = re.compile(r"^[a-z0-9-]+\.pooler\.supabase\.com$", re.IGNORECASE)
_VALID_BACKENDS = {"json", "postgres"}

_ALLOWED_ROLE_PATTERNS = {
    "pr_app_rw": re.compile(r"^pr_app_rw(?:\.[a-z0-9_-]{4,})?$", re.IGNORECASE),
    "pr_migrator": re.compile(r"^pr_migrator(?:\.[a-z0-9_-]{4,})?$", re.IGNORECASE),
    "pr_readonly": re.compile(r"^pr_readonly(?:\.[a-z0-9_-]{4,})?$", re.IGNORECASE),
}


class DatabaseConfigError(RuntimeError):
    """Raised when database configuration violates safety or format requirements."""


def redact_db_url(url: str | None) -> str:
    """Return a non-secret summary of a DB URI without password, username ref, or query secrets."""
    if not url:
        return "<empty>"
    try:
        parsed = urllib.parse.urlparse(url)
        scheme = parsed.scheme or "unknown"
        port = parsed.port or ""
        host = (parsed.hostname or "").lower()
        host_hint = (
            "supabase-pooler"
            if host.endswith(".pooler.supabase.com")
            else ("localhost" if host in ("127.0.0.1", "localhost") else "<unexpected-host>")
        )
        db_name = (parsed.path or "").lstrip("/") or "<default>"
        return f"{scheme}://<redacted>@{host_hint}:{port}/{db_name}"
    except Exception:
        return "<redacted-invalid-url>"


def _extract_username(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return urllib.parse.unquote(parsed.username or "").strip()


def _validate_role_host_port_tls(
    url: str,
    *,
    label: str,
    expected_role: str,
    expected_pooler_port: int,
    allow_localhost_testing: bool = False,
) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "postgresql+psycopg":
        raise DatabaseConfigError(
            f"{label} must use postgresql+psycopg:// scheme (got {parsed.scheme!r})."
        )

    username = _extract_username(url)
    role_re = _ALLOWED_ROLE_PATTERNS[expected_role]
    if not role_re.match(username):
        raise DatabaseConfigError(
            f"{label} must use strictly role `{expected_role}` (or `{expected_role}.<project_ref>`). "
            "Unexpected or privileged roles are forbidden."
        )

    host = (parsed.hostname or "").strip().lower()
    is_local = allow_localhost_testing and host in ("127.0.0.1", "localhost")

    if not is_local:
        if not _POOLER_HOST_RE.match(host):
            raise DatabaseConfigError(
                f"{label} host must match *.pooler.supabase.com (unexpected host rejected)."
            )
        if parsed.port != expected_pooler_port:
            raise DatabaseConfigError(
                f"{label} must use Supabase pooler port {expected_pooler_port} (got {parsed.port})."
            )
        if (parsed.path or "").lstrip("/") != "postgres":
            raise DatabaseConfigError(f"{label} must target database 'postgres'.")

        query = dict(urllib.parse.parse_qsl(parsed.query))
        sslmode = query.get("sslmode", "").lower()
        if sslmode != "verify-full":
            raise DatabaseConfigError(
                f"{label} must enforce sslmode=verify-full (got {sslmode!r}). Weakened TLS is forbidden."
            )
        sslrootcert = query.get("sslrootcert") or os.getenv("DB_SSL_ROOT_CERT", "").strip()
        if not sslrootcert or not Path(sslrootcert).is_file():
            raise DatabaseConfigError(
                f"{label} requires a readable sslrootcert file for sslmode=verify-full."
            )

    if not parsed.password:
        raise DatabaseConfigError(f"{label} is missing password component.")

    return url


def is_transaction_pooler_url(url: str) -> bool:
    """Detect Supabase Supavisor transaction pooler (port 6543)."""
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.port == 6543 and (parsed.hostname or "").lower().endswith(".pooler.supabase.com")
    except Exception:
        return False


@dataclass(frozen=True)
class DatabaseSettings:
    storage_backend: str
    db_schema: str
    ssl_root_cert: str
    pool_size: int = 5
    max_overflow: int = 5
    pool_timeout_seconds: int = 15

    def __repr__(self) -> str:
        return (
            f"DatabaseSettings(storage_backend={self.storage_backend!r}, "
            f"db_schema={self.db_schema!r}, pool_size={self.pool_size}, "
            f"ssl_root_cert_set={bool(self.ssl_root_cert)})"
        )


def get_database_settings() -> DatabaseSettings:
    backend = os.getenv("STORAGE_BACKEND", "json").strip().lower()
    if backend not in _VALID_BACKENDS:
        raise DatabaseConfigError(f"STORAGE_BACKEND must be one of {sorted(_VALID_BACKENDS)}, got {backend!r}.")

    schema = os.getenv("DB_SCHEMA", "pulseroute").strip().lower()
    if not _SCHEMA_RE.match(schema):
        raise DatabaseConfigError(f"Invalid DB_SCHEMA identifier: {schema!r}.")

    ssl_root_cert = os.getenv("DB_SSL_ROOT_CERT", "").strip()
    return DatabaseSettings(
        storage_backend=backend,
        db_schema=schema,
        ssl_root_cert=ssl_root_cert,
    )


def get_runtime_database_url() -> str:
    """Allow ONLY least-privilege role `pr_app_rw` on Supavisor Transaction Pooler (port 6543)."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise DatabaseConfigError(
            "DATABASE_URL is empty. Configure least-privilege runtime role `pr_app_rw` before enabling postgres mode."
        )
    return _validate_role_host_port_tls(
        url,
        label="DATABASE_URL",
        expected_role="pr_app_rw",
        expected_pooler_port=6543,
    )


def get_migration_database_url() -> str:
    """Allow ONLY DDL role `pr_migrator` on Supavisor Session Pooler (port 5432)."""
    url = os.getenv("MIGRATION_DATABASE_URL", "").strip()
    if not url:
        raise DatabaseConfigError(
            "MIGRATION_DATABASE_URL is empty. Configure role `pr_migrator` before running Alembic migrations."
        )
    return _validate_role_host_port_tls(
        url,
        label="MIGRATION_DATABASE_URL",
        expected_role="pr_migrator",
        expected_pooler_port=5432,
    )


def get_readonly_database_url() -> str:
    """Allow ONLY read-only role `pr_readonly` on Supavisor Session Pooler (port 5432)."""
    url = os.getenv("READONLY_DATABASE_URL", "").strip()
    if not url:
        raise DatabaseConfigError(
            "READONLY_DATABASE_URL is empty. Configure role `pr_readonly` before using read-only reporting."
        )
    return _validate_role_host_port_tls(
        url,
        label="READONLY_DATABASE_URL",
        expected_role="pr_readonly",
        expected_pooler_port=5432,
    )
