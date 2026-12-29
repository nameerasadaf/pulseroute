"""
Lazy SQLAlchemy 2.x + Psycopg 3 engine and transaction-scoped RLS helpers.

CRITICAL GUARANTEES:
- Importing this module opens ZERO database connections and reads NO admin credentials.
- Existing STORAGE_BACKEND=json mode runs without creating any SQLAlchemy Engine.
- Pooled Supabase Supavisor connections (port 6543) automatically disable Psycopg 3
  prepared statements (`prepare_threshold=None`) and require transaction-local
  `SET LOCAL search_path` + `set_config(..., true)` so identity and schema resolution
  never leak across pooled requests.
- `echo=False` and `hide_parameters=True` prevent SQL parameters, credentials, or PII
  from leaking into logs or exception messages.

SECURITY BOUNDARY NOTE:
Custom PostgreSQL `app.current_*` session variables are NOT independent cryptographic
proof of authentication. FastAPI remains the sole trusted authentication and authorization
boundary; RLS acts strictly as defense-in-depth inside the database.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.config import (
    DatabaseConfigError,
    get_database_settings,
    get_runtime_database_url,
    is_transaction_pooler_url,
    redact_db_url,
)
from app.models.constants import CANONICAL_ROLES

_ENGINE_LOCK = threading.RLock()
_RUNTIME_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None
_CANONICAL_ROLE_SET = frozenset(CANONICAL_ROLES)


def _normalize_optional_uuid(value: str | None, field_name: str) -> str:
    if value is None or value == "":
        return ""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid UUID for RLS context field {field_name!r}.") from exc


def _normalize_optional_role(role: str | None) -> str:
    if role is None or role == "":
        return ""
    normalized = role.strip().lower()
    if normalized not in _CANONICAL_ROLE_SET:
        raise ValueError(f"Invalid canonical role for RLS context: {normalized!r}.")
    return normalized


def _build_connect_args(url: str) -> dict[str, Any]:
    args: dict[str, Any] = {
        "connect_timeout": 10,
    }
    # Supavisor Transaction Mode (port 6543) rejects or stalls on startup `options`
    # and does not support persistent prepared statements; set_local_search_path()
    # runs SET LOCAL search_path per transaction instead.
    if is_transaction_pooler_url(url):
        args["prepare_threshold"] = None
    else:
        args["options"] = f"-c search_path={get_database_settings().db_schema},extensions"
    return args


def get_runtime_engine() -> Engine:
    """Lazily initialize and return the least-privilege runtime SQLAlchemy Engine."""
    global _RUNTIME_ENGINE
    settings = get_database_settings()
    if settings.storage_backend != "postgres":
        raise DatabaseConfigError(
            "PostgreSQL engine requested while STORAGE_BACKEND != 'postgres'. "
            "Keep STORAGE_BACKEND=json until Phase 2.5 cutover."
        )

    if _RUNTIME_ENGINE is not None:
        return _RUNTIME_ENGINE

    with _ENGINE_LOCK:
        if _RUNTIME_ENGINE is None:
            url = get_runtime_database_url()
            try:
                _RUNTIME_ENGINE = create_engine(
                    url,
                    future=True,
                    pool_pre_ping=True,
                    pool_size=settings.pool_size,
                    max_overflow=settings.max_overflow,
                    pool_timeout=settings.pool_timeout_seconds,
                    pool_recycle=300,
                    connect_args=_build_connect_args(url),
                    echo=False,          # Never emit SQL statements to logs
                    hide_parameters=True,  # Never emit SQL bind values in tracebacks
                )
            except Exception as exc:
                raise DatabaseConfigError(
                    f"Failed to initialize runtime engine for {redact_db_url(url)}: {type(exc).__name__}"
                ) from None
    return _RUNTIME_ENGINE


def get_session_factory() -> sessionmaker[Session]:
    global _SESSION_FACTORY
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    with _ENGINE_LOCK:
        if _SESSION_FACTORY is None:
            _SESSION_FACTORY = sessionmaker(
                bind=get_runtime_engine(),
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
                future=True,
            )
    return _SESSION_FACTORY


def set_local_search_path(session: Session) -> None:
    """
    Force transaction-local `search_path` to trusted schemas only.
    Required because Supavisor Transaction Mode (port 6543) may ignore startup `options`.
    """
    schema = get_database_settings().db_schema
    session.execute(text(f"SET LOCAL search_path = {schema}, extensions"))


def set_rls_context(
    session: Session,
    *,
    user_id: str | None = None,
    role: str | None = None,
    hospital_id: str | None = None,
    operator_id: str | None = None,
    pharmacy_id: str | None = None,
    laboratory_id: str | None = None,
    payer_code: str | None = None,
) -> None:
    """
    Set TRANSACTION-LOCAL PostgreSQL GUC settings (`is_local = true`).
    Must be called from authenticated server-side FastAPI identity ONLY — never
    from raw client headers or request parameters.
    Automatically cleared on COMMIT/ROLLBACK so pooled Supavisor connections
    can never leak user/tenant identity to subsequent requests.
    """
    set_local_search_path(session)
    uid = _normalize_optional_uuid(user_id, "user_id")
    norm_role = _normalize_optional_role(role)
    hid = _normalize_optional_uuid(hospital_id, "hospital_id")
    oid = _normalize_optional_uuid(operator_id, "operator_id")
    pid = _normalize_optional_uuid(pharmacy_id, "pharmacy_id")
    lid = _normalize_optional_uuid(laboratory_id, "laboratory_id")
    payer = (payer_code or "").strip()[:64]

    session.execute(
        text(
            """
            SELECT
              set_config('app.current_user_id', :uid, true),
              set_config('app.current_role', :role, true),
              set_config('app.current_hospital_id', :hid, true),
              set_config('app.current_operator_id', :oid, true),
              set_config('app.current_pharmacy_id', :pid, true),
              set_config('app.current_laboratory_id', :lid, true),
              set_config('app.current_payer_code', :payer, true)
            """
        ),
        {
            "uid": uid,
            "role": norm_role,
            "hid": hid,
            "oid": oid,
            "pid": pid,
            "lid": lid,
            "payer": payer,
        },
    )


def clear_rls_context(session: Session) -> None:
    """Explicitly clear transaction-local RLS context variables (fail-closed)."""
    set_local_search_path(session)
    session.execute(
        text(
            """
            SELECT
              set_config('app.current_user_id', '', true),
              set_config('app.current_role', '', true),
              set_config('app.current_hospital_id', '', true),
              set_config('app.current_operator_id', '', true),
              set_config('app.current_pharmacy_id', '', true),
              set_config('app.current_laboratory_id', '', true),
              set_config('app.current_payer_code', '', true),
              set_config('app.rate_limit_op', '', true)
            """
        )
    )


def set_rate_limit_context(session: Session) -> None:
    """Enable narrowly scoped server-side rate-limit bucket access for the current transaction."""
    set_local_search_path(session)
    session.execute(text("SELECT set_config('app.rate_limit_op', 'server', true)"))


def get_db_session() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a scoped transactional DB session (lazy).
    Always initializes transaction-local `search_path` and cleared (fail-closed)
    RLS context until authenticated server-side handlers call `set_rls_context(...)`.
    """
    factory = get_session_factory()
    session = factory()
    try:
        set_local_search_path(session)
        clear_rls_context(session)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispose_runtime_engine() -> None:
    """Cleanly dispose lazy engine during shutdown (no-op if never opened)."""
    global _RUNTIME_ENGINE, _SESSION_FACTORY
    with _ENGINE_LOCK:
        if _RUNTIME_ENGINE is not None:
            _RUNTIME_ENGINE.dispose()
            _RUNTIME_ENGINE = None
            _SESSION_FACTORY = None
