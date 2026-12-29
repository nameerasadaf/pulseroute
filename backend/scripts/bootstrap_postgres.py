#!/usr/bin/env python3
"""One-time secure PostgreSQL bootstrap for PULSEROUTE.

Creates strictly:
1. Active Hyderabad region (`IN-TG-HYD`) if not already present.
2. First `platform_admin` account (`is_simulated=false`) via hidden credential input.

Also generates a local `JWT_SECRET_KEY` in `backend/.env` (mode 0600) if missing
or empty, leaving `STORAGE_BACKEND=json` and all other env values unchanged.

Guarantees:
- Zero demo hospitals, doctors, or patients.
- Never disables or removes ENABLE / FORCE ROW LEVEL SECURITY (`NO FORCE`, `DISABLE`,
  or `BYPASSRLS` are never used).
- Uses narrowly scoped transaction-only SELECT/INSERT policies TO pr_migrator on
  strictly `regions`, `users`, and `user_role_assignments`, dropped and verified
  0-remaining before commit. Any failure rolls back atomically.
- Prevents duplicate emails and duplicate `platform_admin` bootstrap.
- Never prints passwords, hashes, JWT keys, DB URIs, or Supabase project references.
"""

from __future__ import annotations

import getpass
import os
import pathlib
import re
import secrets
import sys
import urllib.parse

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND_DIR / ".env", override=False)

from sqlalchemy import create_engine, text  # noqa: E402
from app.db.base import uuid7  # noqa: E402
from app.db.config import get_migration_database_url  # noqa: E402
from security import hash_password  # noqa: E402

ENV_FILE = BACKEND_DIR / ".env"
EXPECTED_DEV_POOLER_HOST = "aws-0-ap-south-1.pooler.supabase.com"
EXPECTED_DEV_DB_NAME = "postgres"
BOOTSTRAP_TABLES = ("regions", "users", "user_role_assignments")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SECRET_RE = re.compile(
    r"(postgres(?:ql)?(?:\+\w+)?://\S+|Bearer\s+\S+|eyJ[A-Za-z0-9._-]+|"
    r"(?:password|secret|token|key)=\S+)",
    re.IGNORECASE,
)


def _redact(msg: object) -> str:
    return _SECRET_RE.sub("[REDACTED]", str(msg))[:220]


def ensure_jwt_secret(env_path: pathlib.Path = ENV_FILE) -> str:
    """Generate JWT_SECRET_KEY locally if missing/empty; preserve all other lines & mode 0600."""
    if not env_path.exists():
        raise RuntimeError(f"Expected environment file not found: {env_path}")

    raw_lines = env_path.read_text(encoding="utf-8").splitlines()
    found_idx: int | None = None
    has_value = False
    for idx, ln in enumerate(raw_lines):
        stripped = ln.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        if k.strip() == "JWT_SECRET_KEY":
            found_idx = idx
            has_value = bool(v.strip().strip('"').strip("'"))
            break

    if has_value:
        os.chmod(env_path, 0o600)
        return "preserved"

    new_secret = secrets.token_urlsafe(48)
    new_line = f"JWT_SECRET_KEY={new_secret}"
    if found_idx is not None:
        raw_lines[found_idx] = new_line
    else:
        raw_lines.append(new_line)

    tmp_path = env_path.with_suffix(".env.tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(raw_lines) + "\n")
    os.replace(tmp_path, env_path)
    os.chmod(env_path, 0o600)
    return "generated"


def _verify_dev_target(raw_url: str) -> None:
    env_name = (os.getenv("APP_ENV") or os.getenv("PULSEROUTE_ENV") or "").strip().lower()
    if env_name in {"prod", "production"}:
        raise RuntimeError("Refusing bootstrap: APP_ENV/PULSEROUTE_ENV indicates production.")

    u = urllib.parse.urlparse(raw_url)
    qs = urllib.parse.parse_qs(u.query)
    role_prefix, sep, ref_suffix = (u.username or "").partition(".")
    if (
        u.scheme != "postgresql+psycopg"
        or (u.hostname or "").lower() != EXPECTED_DEV_POOLER_HOST
        or u.port != 5432
        or u.path.lstrip("/") != EXPECTED_DEV_DB_NAME
        or role_prefix != "pr_migrator"
        or qs.get("sslmode") != ["verify-full"]
    ):
        raise RuntimeError("Refusing bootstrap: MIGRATION_DATABASE_URL does not match approved dev target.")

    expected_ref = (os.getenv("PULSEROUTE_EXPECTED_DB_REF") or "").strip()
    if expected_ref and (not sep or ref_suffix != expected_ref):
        raise RuntimeError("Refusing bootstrap: DB target does not match PULSEROUTE_EXPECTED_DB_REF.")


def _create_tmp_policies(conn) -> None:
    for tbl in BOOTSTRAP_TABLES:
        sel = f"pr_boot_tmp_{tbl}_sel"
        ins = f"pr_boot_tmp_{tbl}_ins"
        conn.execute(text(f"DROP POLICY IF EXISTS {sel} ON pulseroute.{tbl}"))
        conn.execute(text(f"DROP POLICY IF EXISTS {ins} ON pulseroute.{tbl}"))
        conn.execute(text(f"CREATE POLICY {sel} ON pulseroute.{tbl} FOR SELECT TO pr_migrator USING (true)"))
        conn.execute(text(f"CREATE POLICY {ins} ON pulseroute.{tbl} FOR INSERT TO pr_migrator WITH CHECK (true)"))


def _drop_tmp_policies(conn) -> None:
    for tbl in BOOTSTRAP_TABLES:
        conn.execute(text(f"DROP POLICY IF EXISTS pr_boot_tmp_{tbl}_sel ON pulseroute.{tbl}"))
        conn.execute(text(f"DROP POLICY IF EXISTS pr_boot_tmp_{tbl}_ins ON pulseroute.{tbl}"))
    leftover = conn.execute(
        text(
            "SELECT count(*) FROM pg_policies "
            "WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_boot_tmp_%'"
        )
    ).scalar()
    if leftover != 0:
        raise RuntimeError(f"Aborting commit: {leftover} temporary bootstrap policies remained.")


def _prompt_admin_credentials() -> tuple[str, str, str]:
    print("Enter details for the first PULSEROUTE platform administrator (input stays local).")
    email = input("Admin email: ").strip().lower()
    if not _EMAIL_RE.match(email):
        raise ValueError("Invalid email format.")
    full_name = input("Admin full name: ").strip()
    if len(full_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    pw1 = getpass.getpass("Admin password (min 12 chars, hidden): ")
    if len(pw1) < 12:
        raise ValueError("Password must be at least 12 characters.")
    pw2 = getpass.getpass("Confirm admin password (hidden): ")
    if pw1 != pw2:
        raise ValueError("Passwords do not match.")
    return email, full_name, hash_password(pw1)


def bootstrap_hyderabad_and_admin(*, email: str, full_name: str, password_hash: str) -> dict[str, object]:
    if not password_hash.startswith("$argon2"):
        raise RuntimeError("Password hash must use Argon2id format.")
    mig_url = get_migration_database_url()
    _verify_dev_target(mig_url)

    eng = create_engine(
        mig_url,
        future=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 10, "options": "-c search_path=pulseroute,extensions -c statement_timeout=30000"},
    )
    try:
        with eng.begin() as conn:
            db_name, db_user, schema_ok = conn.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'pulseroute')"
                )
            ).one()
            if db_name != EXPECTED_DEV_DB_NAME or db_user != "pr_migrator" or not schema_ok:
                raise RuntimeError("Connected DB identity check failed.")

            _create_tmp_policies(conn)

            # 1. Ensure Hyderabad region exists (idempotent; zero hardcoded demo facilities)
            reg_id = conn.execute(
                text("SELECT id FROM pulseroute.regions WHERE code = 'IN-TG-HYD' LIMIT 1")
            ).scalar()
            region_created = False
            if not reg_id:
                reg_id = uuid7()
                conn.execute(
                    text(
                        "INSERT INTO pulseroute.regions "
                        "(id, code, name, state_code, country_code, emergency_number, "
                        "supported_languages, default_schemes, center_point, is_active) "
                        "VALUES (:id, 'IN-TG-HYD', 'Hyderabad', 'IN-TG', 'IN', '112', "
                        "ARRAY['en', 'hi', 'te', 'ur'], ARRAY['aarogyasri', 'pmjay'], "
                        "ST_SetSRID(ST_MakePoint(78.4867, 17.3850), 4326)::geography, true) "
                        "ON CONFLICT (code) DO NOTHING"
                    ),
                    {"id": reg_id},
                )
                reg_id = conn.execute(
                    text("SELECT id FROM pulseroute.regions WHERE code = 'IN-TG-HYD' LIMIT 1")
                ).scalar()
                region_created = True

            # 2. Prevent duplicate platform_admin or duplicate email
            existing_admin = conn.execute(
                text(
                    "SELECT count(*) FROM pulseroute.user_role_assignments "
                    "WHERE role = 'platform_admin' AND revoked_at IS NULL"
                )
            ).scalar() or 0
            if int(existing_admin) > 0:
                _drop_tmp_policies(conn)
                return {"region_created": region_created, "admin_created": False, "reason": "platform_admin already exists"}

            dup_email = conn.execute(
                text("SELECT count(*) FROM pulseroute.users WHERE email = CAST(:em AS extensions.citext)"),
                {"em": email},
            ).scalar() or 0
            if int(dup_email) > 0:
                raise RuntimeError("An account with that email already exists.")

            admin_id = uuid7()
            conn.execute(
                text(
                    "INSERT INTO pulseroute.users "
                    "(id, email, password_hash, full_name, is_active, is_email_verified, is_simulated) "
                    "VALUES (:id, CAST(:em AS extensions.citext), :pw, :name, true, true, false)"
                ),
                {"id": admin_id, "em": email, "pw": password_hash, "name": full_name},
            )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.user_role_assignments "
                    "(id, user_id, role, region_id) VALUES (:id, :uid, 'platform_admin', :rid)"
                ),
                {"id": uuid7(), "uid": admin_id, "rid": reg_id},
            )

            # Verify zero temporary policies remain before committing
            _drop_tmp_policies(conn)
            return {"region_created": region_created, "admin_created": True, "reason": "bootstrapped"}
    finally:
        eng.dispose()


def main() -> int:
    print("=== PULSEROUTE ONE-TIME POSTGRESQL BOOTSTRAP (SANITIZED) ===")
    try:
        jwt_state = ensure_jwt_secret()
        print(f"[PASS] JWT_SECRET_KEY: {jwt_state} (backend/.env mode 0600, STORAGE_BACKEND unchanged)")
        email, full_name, pw_hash = _prompt_admin_credentials()
        res = bootstrap_hyderabad_and_admin(email=email, full_name=full_name, password_hash=pw_hash)
        print(f"[PASS] Hyderabad region (IN-TG-HYD): {'created' if res['region_created'] else 'already present'}")
        print(f"[PASS] First platform_admin: {'created' if res['admin_created'] else res['reason']}")
        print("[PASS] Demo hospitals/doctors/patients created: 0")
        print("[PASS] ENABLE + FORCE RLS preserved; 0 temporary policies left")
        return 0
    except Exception as exc:
        print(f"[FAIL] Bootstrap aborted cleanly (rolled back): {_redact(exc)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
