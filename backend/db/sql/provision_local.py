#!/usr/bin/env python3
"""
Local, secret-safe Phase 2.2A provisioning runner for Supabase PostgreSQL 17.12.

Security hardening:
- Defaults to --dry-run (prints plan only; zero remote writes).
- Requires explicit --execute flag.
- Refuses to overwrite already-populated MIGRATION_DATABASE_URL / DATABASE_URL / READONLY_DATABASE_URL.
- Computes SCRAM-SHA-256 verifiers LOCALLY in Python (RFC 7677 / PostgreSQL 17 format)
  so plaintext passwords NEVER travel inside SQL statements or appear in PG server logs.
- Stages the updated .env content atomically to gitignored `backend/.env.pending.local` (mode 600,
  fsynced) BEFORE committing the remote transaction so a local .env write failure after remote
  COMMIT is safely recoverable without resetting/overwriting valid role credentials.
- Preserves ADMIN_SETUP_DATABASE_URL until all post-provisioning checks succeed.
- Never prints passwords, SCRAM verifiers, project references, or full URIs.
- Note on Python memory: Python immutable `str` objects cannot guarantee secure memory erasure;
  we avoid retaining references longer than necessary, never log/serialize secrets, and run
  provisioning as a short-lived local process.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import stat
import sys
import tempfile
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
import psycopg
from psycopg import sql

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_DIR / ".env"
STAGED_ENV_PATH = BACKEND_DIR / ".env.pending.local"
PROVISION_SQL = Path(__file__).resolve().parent / "00_provision_pulseroute.sql"


def make_scram_sha256_verifier(password: str, iterations: int = 4096) -> str:
    """Build a PostgreSQL 17-compatible SCRAM-SHA-256 password verifier locally."""
    salt = secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def extract_project_ref(admin_username: str) -> str:
    if not admin_username.startswith("postgres.") or len(admin_username.split(".", 1)[1]) < 4:
        raise RuntimeError("Expected Supabase Session pooler admin username format 'postgres.<project_ref>'.")
    return admin_username.split(".", 1)[1]


def build_pooler_uri(role: str, project_ref: str, password: str, host: str, port: int, sslrootcert: str) -> str:
    user = urllib.parse.quote(f"{role}.{project_ref}", safe="")
    pw = urllib.parse.quote(password, safe="")
    query = urllib.parse.urlencode({"sslmode": "verify-full", "sslrootcert": sslrootcert})
    return f"postgresql+psycopg://{user}:{pw}@{host}:{port}/postgres?{query}"


def render_updated_env(path: Path, updates: dict[str, str]) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        out.append(line)
    for key, val in updates.items():
        if key not in seen:
            out.append(f"{key}={val}")
    return "\n".join(out) + "\n"


def write_secure_file(path: Path, content: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".env.tmp.", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def main() -> None:
    if "--execute" not in sys.argv:
        print("=== DRY-RUN MODE (no remote changes made) ===")
        print(f"SQL_SCRIPT: {PROVISION_SQL} ({PROVISION_SQL.stat().st_size} bytes)")
        print(f"TARGET_ENV: {ENV_PATH}")
        print(f"STAGED_RECOVERY_FILE: {STAGED_ENV_PATH} (gitignored via .env.*.local)")
        print("Would compute 3 distinct SCRAM-SHA-256 verifiers locally (plaintext passwords never sent in SQL).")
        print("Would refuse execution if MIGRATION_DATABASE_URL / DATABASE_URL / READONLY_DATABASE_URL already set.")
        print("Would refuse execution if pr_* roles, pulseroute schema, or public tables already exist remotely.")
        print("Would preserve ADMIN_SETUP_DATABASE_URL until post-provisioning verification completes.")
        print("Would keep STORAGE_BACKEND=json.")
        return

    load_dotenv(ENV_PATH, override=True)

    # Refuse overwriting existing valid credentials on retry
    for key in ("MIGRATION_DATABASE_URL", "DATABASE_URL", "READONLY_DATABASE_URL"):
        if os.getenv(key, "").strip():
            raise SystemExit(
                f"ERROR: {key} is already populated in backend/.env. Refusing to overwrite existing credentials."
            )
    if STAGED_ENV_PATH.exists():
        raise SystemExit(
            f"ERROR: Found existing recovery file {STAGED_ENV_PATH}. Inspect and resolve it before retrying."
        )

    raw_admin = os.getenv("ADMIN_SETUP_DATABASE_URL", "").strip()
    sslrootcert = os.getenv("DB_SSL_ROOT_CERT", "").strip()
    if not raw_admin:
        raise SystemExit("ERROR: ADMIN_SETUP_DATABASE_URL is empty.")
    if not sslrootcert or not Path(sslrootcert).is_file():
        raise SystemExit("ERROR: DB_SSL_ROOT_CERT file not found.")

    parsed = urllib.parse.urlparse(raw_admin)
    query = dict(urllib.parse.parse_qsl(parsed.query))
    if query.get("sslmode", "").lower() != "verify-full":
        raise SystemExit("ERROR: Refusing to execute without sslmode=verify-full.")

    host = (parsed.hostname or "").strip().lower()
    if not host.endswith(".pooler.supabase.com") or parsed.port != 5432:
        raise SystemExit("ERROR: Expected Supabase Session pooler host on port 5432.")
    project_ref = extract_project_ref(urllib.parse.unquote(parsed.username or ""))
    psycopg_admin_uri = urllib.parse.urlunparse(("postgresql", parsed.netloc, parsed.path, "", parsed.query, ""))

    # Generate 3 distinct 32-byte CSPRNG passwords & SCRAM-SHA-256 verifiers locally
    pw_migrator = secrets.token_urlsafe(32)
    pw_app_rw = secrets.token_urlsafe(32)
    pw_readonly = secrets.token_urlsafe(32)

    verifiers = {
        "pr_migrator": make_scram_sha256_verifier(pw_migrator),
        "pr_app_rw": make_scram_sha256_verifier(pw_app_rw),
        "pr_readonly": make_scram_sha256_verifier(pw_readonly),
    }

    # Build URIs & atomically stage recoverable .env.pending.local BEFORE remote COMMIT
    staged_content = render_updated_env(
        ENV_PATH,
        {
            "STORAGE_BACKEND": "json",
            "DB_SCHEMA": "pulseroute",
            "MIGRATION_DATABASE_URL": build_pooler_uri("pr_migrator", project_ref, pw_migrator, host, 5432, sslrootcert),
            "DATABASE_URL": build_pooler_uri("pr_app_rw", project_ref, pw_app_rw, host, 6543, sslrootcert),
            "READONLY_DATABASE_URL": build_pooler_uri("pr_readonly", project_ref, pw_readonly, host, 5432, sslrootcert),
        },
    )
    write_secure_file(STAGED_ENV_PATH, staged_content)

    sql_body = PROVISION_SQL.read_text(encoding="utf-8")

    # Single atomic remote transaction; clean up staged file if remote transaction rolls back
    try:
        with psycopg.connect(psycopg_admin_uri, connect_timeout=15) as conn:
            with conn.cursor() as cur:
                # Best-effort suppression of statement logging for this transaction (may be restricted on Supabase)
                try:
                    cur.execute("SAVEPOINT sp_log;")
                    cur.execute("SET LOCAL log_statement = 'none';")
                    cur.execute("RELEASE SAVEPOINT sp_log;")
                    print("LOG_STATEMENT_LOCAL: suppressed")
                except Exception:
                    cur.execute("ROLLBACK TO SAVEPOINT sp_log;")
                    cur.execute("RELEASE SAVEPOINT sp_log;")
                    print("LOG_STATEMENT_LOCAL: restricted-by-provider (SCRAM verifiers used instead of plaintext)")

                cur.execute(sql_body)
                for role_name, verifier in verifiers.items():
                    cur.execute(
                        sql.SQL("ALTER ROLE {} WITH PASSWORD {}").format(
                            sql.Identifier(role_name), sql.Literal(verifier)
                        )
                    )
            conn.commit()
    except Exception as exc:
        # Transaction rolled back cleanly; remove unused staged credentials
        try:
            STAGED_ENV_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        msg = str(exc).splitlines()[0][:240]
        print(f"PROVISIONING_ABORTED: {type(exc).__name__}: {msg}", file=sys.stderr)
        sys.exit(1)

    # Remote transaction committed — promote staged file atomically into backend/.env!
    try:
        os.replace(STAGED_ENV_PATH, ENV_PATH)
        os.chmod(ENV_PATH, 0o600)
    except Exception as exc:
        print(
            f"CRITICAL_LOCAL_PROMOTE_FAILED: {type(exc).__name__}. "
            f"Remote provisioning SUCCEEDED and credentials are safely preserved in {STAGED_ENV_PATH} (mode 600). "
            f"Recover by running: mv {STAGED_ENV_PATH} {ENV_PATH} && chmod 600 {ENV_PATH}",
            file=sys.stderr,
        )
        sys.exit(2)

    mode = stat.S_IMODE(ENV_PATH.stat().st_mode)
    print("=== PROVISIONING COMPLETE (NON-SECRET SUMMARY) ===")
    print("ROLES_CREATED: pr_migrator, pr_app_rw, pr_readonly (SCRAM-SHA-256 verifiers set)")
    print("SCHEMA_CREATED: pulseroute (owner: pr_migrator; PUBLIC/anon/authenticated/service_role revoked)")
    print("DEFAULT_GRANTS: NO blanket table grants; future function EXECUTE revoked from PUBLIC")
    print("EXTENSIONS: pgcrypto (preserved), citext (enabled), postgis (enabled) in schema `extensions`")
    print(f"ENV_FILE: {ENV_PATH} (mode {oct(mode)})")
    print("ADMIN_SETUP_DATABASE_URL: preserved temporarily pending post-provisioning checks")
    print("STORAGE_BACKEND: json (unchanged)")


if __name__ == "__main__":
    main()
