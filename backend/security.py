"""
Security foundation for PULSEROUTE FastAPI backend.

Uses maintained libraries only:
- argon2-cffi (Argon2id password hashing)
- PyJWT (RFC 7519 JWT signing & strict verification)
- slowapi (rate limiting, Redis-ready via RATE_LIMIT_STORAGE_URI)

DEVELOPMENT LIMITATIONS (documented explicitly for Stage 0.3 migration):
1. Session/revocation persistence uses a local JSON file (`backend/data/sessions.json`),
   safe only for a single uvicorn worker during local development. Production MUST store
   sessions and revocation state in PostgreSQL (and/or Redis).
2. Rate limiting defaults to `memory://` unless `RATE_LIMIT_STORAGE_URI` points to Redis.
   In-memory rate limiting resets on restart and is NOT shared across workers.
3. Audit logs append to `backend/data/audit.jsonl`. Production MUST use an append-only
   PostgreSQL table (or WORM log store) with strict DB role restrictions and backups.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import HTTPException, Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("pulseroute.security")

_QR_TOKEN_PATH_RE = re.compile(r"(/api/care/pulse-pass/public/|/emergency-pass/)[A-Za-z0-9_-]+")


def redact_qr_tokens(value: str) -> str:
    """Replace raw Emergency Health QR Pass tokens in log messages with [REDACTED]."""
    return _QR_TOKEN_PATH_RE.sub(r"\1[REDACTED]", value)


class QrTokenLogRedactionFilter(logging.Filter):
    """Ensure raw QR tokens never appear in uvicorn access logs or application logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_qr_tokens(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(redact_qr_tokens(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: (redact_qr_tokens(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


def install_qr_log_redaction() -> None:
    filt = QrTokenLogRedactionFilter()
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn", "pulseroute", "pulseroute.security"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, QrTokenLogRedactionFilter) for f in lg.filters):
            lg.addFilter(filt)

# Maintained Argon2id hasher (OWASP recommended parameters via argon2-cffi defaults)
ph = PasswordHasher()

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"

JWT_ISSUER = os.getenv("JWT_ISSUER", "pulseroute-api")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "pulseroute-web")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))

COOKIE_NAME = os.getenv("COOKIE_NAME", "pr_session")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true" if IS_PRODUCTION else "false").strip().lower() == "true"
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()

_env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
if IS_PRODUCTION and len(_env_secret) < 32:
    raise RuntimeError(
        "CRITICAL: JWT_SECRET_KEY must be set to a CSPRNG secret (>=32 chars) when APP_ENV=production."
    )
if not _env_secret:
    # Ephemeral per-process CSPRNG secret for local development only (no hardcoded secret!)
    JWT_SECRET_KEY = secrets.token_urlsafe(48)
    logger.warning(
        "JWT_SECRET_KEY is not set in environment; generated an ephemeral dev-only secret. "
        "Sessions will invalidate on restart. Set JWT_SECRET_KEY in backend/.env for persistent dev sessions."
    )
else:
    JWT_SECRET_KEY = _env_secret

DATA_DIR = Path(__file__).parent / "data"
SESSIONS_FILE = Path(os.getenv("SESSIONS_PATH") or (DATA_DIR / "sessions.json"))
AUDIT_LOG_FILE = Path(os.getenv("AUDIT_LOG_PATH") or (DATA_DIR / "audit.jsonl"))

_SESSION_LOCK = threading.Lock()
_AUDIT_LOCK = threading.Lock()

# Rate limiter (defaults to in-memory for dev; configure REDIS URI in production!)
RATE_LIMIT_STORAGE_URI = os.getenv("RATE_LIMIT_STORAGE_URI", "memory://")
limiter = Limiter(key_func=get_remote_address, storage_uri=RATE_LIMIT_STORAGE_URI)

# Least-privilege role permissions matrix
ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "patient": {
        "emergency:create",
        "emergency:read_own",
        "ambulance:create_own",
        "ambulance:read_own",
        "ambulance:cancel_own",
        "consultation:create_own",
        "consultation:read_own",
        "records:read_own",
        "profile:update_own",
        "notifications:read_own",
        "saved_hospitals:manage_own",
        "consent:manage_own",
    },
    "hospital_admin": {
        "hospital:update_own",
        "emergency:read_hospital",
        "emergency:decide_hospital",
        "ambulance:read_hospital",
        "notifications:read_own",
        "profile:update_own",
        "consent:manage_own",
    },
    "doctor": {
        "emergency:read_hospital",
        "consultation:read_assigned",
        "records:read_assigned",
        "notifications:read_own",
        "profile:update_own",
        "consent:manage_own",
    },
    "ambulance_operator": {
        "ambulance:read_assigned",
        "ambulance:update_assigned",
        "notifications:read_own",
        "profile:update_own",
        "consent:manage_own",
    },
    "platform_admin": {
        "admin:overview",
        "audit:read",
        "hospital:update_any",
        "emergency:read_any",
        "emergency:decide_any",
        "ambulance:read_any",
        "ambulance:update_any",
        "consultation:read_any",
        "records:read_any",
        "notifications:read_any",
        "profile:update_own",
        "consent:manage_own",
        "demo:reset",
    },
}

# Audit sanitizer — strip sensitive secrets & unnecessary PHI from log metadata
_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "current_password",
    "new_password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "cookie",
    "secret",
    "jwt_secret_key",
    "allergies",
    "medical_history",
    "description",
    "medications",
    "conditions",
    "phone",
    "contact_number",
    "emergency_contact",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# --- Password Hashing (Argon2id) ---

def hash_password(plain: str) -> str:
    return ph.hash(plain)


def is_argon2_hash(value: Optional[str]) -> bool:
    return bool(value and value.startswith("$argon2"))


def verify_password(plain: str, stored_hash: str) -> bool:
    if not plain or not stored_hash or not is_argon2_hash(stored_hash):
        return False
    try:
        return ph.verify(stored_hash, plain)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_needs_rehash(stored_hash: str) -> bool:
    try:
        return ph.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


# --- Session & Revocation Registry (Dev JSON store; Postgres table planned in Stage 0.3) ---

def _load_sessions_unlocked() -> Dict[str, Any]:
    SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not SESSIONS_FILE.exists():
        return {"active": {}, "revoked": {}}
    try:
        data = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        data.setdefault("active", {})
        data.setdefault("revoked", {})
        return data
    except Exception:
        return {"active": {}, "revoked": {}}


def _save_sessions_unlocked(data: Dict[str, Any]) -> None:
    SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    now_ts = int(now_utc().timestamp())
    data["revoked"] = {
        jti: exp for jti, exp in data.get("revoked", {}).items() if int(exp) > now_ts
    }
    SESSIONS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def register_session(jti: str, user_id: str, role: str, exp_ts: int, user_agent: str = "") -> None:
    with _SESSION_LOCK:
        data = _load_sessions_unlocked()
        data["active"][jti] = {
            "user_id": user_id,
            "role": role,
            "created_at": now_utc().isoformat(),
            "expires_at": exp_ts,
            "user_agent": (user_agent or "")[:180],
        }
        _save_sessions_unlocked(data)


def revoke_session(jti: str, exp_ts: Optional[int] = None) -> None:
    with _SESSION_LOCK:
        data = _load_sessions_unlocked()
        entry = data["active"].pop(jti, None)
        effective_exp = exp_ts or (entry["expires_at"] if entry else int((now_utc() + timedelta(hours=2)).timestamp()))
        data["revoked"][jti] = effective_exp
        _save_sessions_unlocked(data)


def is_session_revoked(jti: str) -> bool:
    with _SESSION_LOCK:
        data = _load_sessions_unlocked()
        return jti in data.get("revoked", {})


# --- JWT Creation & Verification (PyJWT) ---

def create_access_token(user: Dict[str, Any], user_agent: str = "") -> Dict[str, Any]:
    issued_at = now_utc()
    expires_at = issued_at + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    jti = uuid.uuid4().hex
    payload = {
        "sub": user["id"],
        "role": user["role"],
        "hospital_id": user.get("hospital_id"),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": jti,
    }
    token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    register_session(jti, user["id"], user["role"], int(expires_at.timestamp()), user_agent)
    return {
        "token": token,
        "jti": jti,
        "expires_at": expires_at.isoformat(),
        "max_age": ACCESS_TOKEN_MINUTES * 60,
    }


def decode_and_validate_token(token: str) -> Dict[str, Any]:
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["sub", "role", "iss", "aud", "iat", "exp", "jti"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")

    if is_session_revoked(payload["jti"]):
        raise HTTPException(status_code=401, detail="Session has been revoked. Please sign in again.")
    return payload


def extract_token_from_request(request: Request) -> tuple[Optional[str], str]:
    """Returns (token, source) where source is 'bearer', 'cookie', or 'none'."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        return cookie_token, "cookie"
    return None, "none"


def set_session_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
    )


def verify_csrf_origin(request: Request, allowed_origins: Iterable[str]) -> None:
    """
    Defense-in-depth CSRF check for cookie-authenticated mutating requests.
    Bearer-token clients (API/mobile/tests) are exempt because browsers do not auto-attach Bearer headers.
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    _, source = extract_token_from_request(request)
    if source != "cookie":
        return
    origin = request.headers.get("Origin")
    if not origin:
        return
    if origin in set(allowed_origins):
        return
    # Permit exact same-origin requests (supports Vercel production & preview URLs
    # while keeping cross-origin cookie requests strictly rejected with HTTP 403).
    fwd_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",", 1)[0].strip()
    fwd_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",", 1)[0].strip()
    if fwd_host and origin == f"{fwd_proto}://{fwd_host}":
        return
    raise HTTPException(status_code=403, detail="Cross-origin cookie request rejected.")


# --- Permission Helpers ---

def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


# --- Append-Only Audit Logging (JSONL dev sink; Postgres table planned in Stage 0.3) ---

def _sanitize_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not meta:
        return {}
    clean: Dict[str, Any] = {}
    for k, v in meta.items():
        if k.lower() in _SENSITIVE_KEYS:
            clean[k] = "[REDACTED]"
        elif isinstance(v, (str, int, float, bool)) or v is None:
            clean[k] = v[:200] if isinstance(v, str) else v
        elif isinstance(v, list):
            clean[k] = [str(item)[:80] for item in v[:10]]
        else:
            clean[k] = str(v)[:120]
    return clean


def record_audit_event(
    event_type: str,
    action: str,
    outcome: str = "success",
    actor_id: Optional[str] = None,
    actor_role: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    entry = {
        "event_id": f"evt-{uuid.uuid4().hex[:16]}",
        "timestamp": now_utc().isoformat(),
        "event_type": event_type,
        "action": action,
        "outcome": outcome,
        "actor_id": actor_id or "anonymous",
        "actor_role": actor_role or "anonymous",
        "resource_type": resource_type,
        "resource_id": resource_id,
        "ip_address": ip_address,
        "metadata": _sanitize_metadata(metadata),
    }
    with _AUDIT_LOCK:
        AUDIT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
    return entry


def read_audit_events(limit: int = 100) -> List[Dict[str, Any]]:
    limit = max(1, min(limit, 500))
    if not AUDIT_LOG_FILE.exists():
        return []
    with _AUDIT_LOCK:
        lines = AUDIT_LOG_FILE.read_text(encoding="utf-8").splitlines()
    events: List[Dict[str, Any]] = []
    for line in reversed(lines[-limit:]):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


# --- Security Headers Middleware ---

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), microphone=(self), camera=()")
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'",
        )
        if COOKIE_SECURE:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response
