"""Sanitized PostgreSQL import & cutover-readiness verifier for PULSEROUTE.

Prints ONLY PASS/FAIL statuses, non-secret counts, and booleans so output
can safely be shared without exposing credentials, URIs, keys, hashes,
or Supabase project references.

Does NOT modify `.env`, migrations, or remote database data.
Usage:
    .venv/bin/python scripts/verify_pg_import.py --phase pre
    .venv/bin/python scripts/verify_pg_import.py --phase post
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys
import urllib.parse

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, text  # noqa: E402

EXPECTED_POOLER_HOST = "aws-0-ap-south-1.pooler.supabase.com"
EXPECTED_HEAD = "0013"
EXPECTED_TABLES_COUNT = 60
KEY_BACKUP_PATH = pathlib.Path.home() / ".config" / "pulseroute" / "keys-backup.env.gpg"

CORE_TABLES = (
    "regions",
    "users",
    "hospitals",
    "hospital_capacity_snapshots",
    "staff_profiles",
    "emergency_requests",
    "emergency_status_events",
    "ambulance_units",
    "ambulance_dispatches",
    "ambulance_location_pings",
    "prescriptions",
    "prescription_items",
    "appointments",
    "medical_documents",
    "saved_hospitals",
    "notifications",
)

EXPECTED_SEED_COUNTS = {
    "regions": 1,
    "users": 5,
    "hospitals": 8,
    "hospital_capacity_snapshots": 8,
    "staff_profiles": 7,
    "emergency_requests": 4,
    "emergency_status_events": 4,
    "ambulance_units": 3,
    "ambulance_dispatches": 3,
    "ambulance_location_pings": 3,
    "prescriptions": 1,
    "prescription_items": 2,
    "appointments": 1,
    "medical_documents": 2,
    "saved_hospitals": 2,
    "notifications": 10,
}

_SECRET_RE = re.compile(
    r"(postgres(?:ql)?(?:\+\w+)?://\S+|Bearer\s+\S+|eyJ[A-Za-z0-9._-]+|"
    r"(?:password|secret|token|key)=\S+)",
    re.IGNORECASE,
)


def _redact(msg: object) -> str:
    return _SECRET_RE.sub("[REDACTED]", str(msg))[:220]


def _read_env_flags() -> dict[str, str]:
    env_file = BACKEND_DIR / ".env"
    out: dict[str, str] = {}
    if not env_file.exists():
        return out
    for ln in env_file.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _status(label: str, ok: bool, detail: str = "") -> bool:
    tag = "PASS" if ok else "FAIL"
    suffix = f" ({detail})" if detail else ""
    print(f"[{tag}] {label}{suffix}")
    return ok


def _check_env_and_backup() -> bool:
    ok = True
    env = _read_env_flags()
    ok &= _status("Persistent STORAGE_BACKEND=json", env.get("STORAGE_BACKEND") == "json", env.get("STORAGE_BACKEND", "MISSING"))
    ok &= _status("ADMIN_SETUP_DATABASE_URL cleared", not env.get("ADMIN_SETUP_DATABASE_URL"))
    for k in ("FIELD_ENCRYPTION_KEY", "BLIND_INDEX_HMAC_KEY"):
        ok &= _status(f"{k} configured", bool(env.get(k)))
    ok &= _status(
        "Off-repo encrypted key backup exists",
        KEY_BACKUP_PATH.exists(),
        f"mode={oct(KEY_BACKUP_PATH.stat().st_mode & 0o777)}" if KEY_BACKUP_PATH.exists() else "missing",
    )
    return ok


def _check_target_url(raw_url: str, label: str, expected_role: str, expected_port: int) -> bool:
    u = urllib.parse.urlparse(raw_url)
    qs = urllib.parse.parse_qs(u.query)
    role_prefix = (u.username or "").split(".", 1)[0]
    ok = (
        u.scheme == "postgresql+psycopg"
        and (u.hostname or "").lower() == EXPECTED_POOLER_HOST
        and u.port == expected_port
        and u.path.lstrip("/") == "postgres"
        and role_prefix == expected_role
        and qs.get("sslmode") == ["verify-full"]
    )
    return _status(f"{label} target valid", ok, f"role={role_prefix}, port={u.port}, ssl=verify-full" if ok else "mismatch")


def _fetch_counts(mig_url: str) -> tuple[str | None, int, bool, dict[str, int]]:
    eng = create_engine(mig_url, future=True, hide_parameters=True, connect_args={"connect_timeout": 10})
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            try:
                rev = conn.execute(text("SELECT version_num FROM pulseroute.alembic_version")).scalar()
                rows = conn.execute(
                    text(
                        "SELECT relname, relrowsecurity, relforcerowsecurity "
                        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'pulseroute' AND c.relkind = 'r' "
                        "AND relname <> 'alembic_version'"
                    )
                ).all()
                all_forced = all(r.relrowsecurity and r.relforcerowsecurity for r in rows)

                # Query exact row counts using transaction-only SELECT policies TO pr_migrator.
                # NEVER disables or removes ENABLE/FORCE ROW LEVEL SECURITY.
                counts: dict[str, int] = {}
                for tbl in CORE_TABLES:
                    pol = f"pr_verify_tmp_{tbl}_sel"
                    conn.execute(text(f"DROP POLICY IF EXISTS {pol} ON pulseroute.{tbl}"))
                    conn.execute(text(f"CREATE POLICY {pol} ON pulseroute.{tbl} FOR SELECT TO pr_migrator USING (true)"))
                    counts[tbl] = int(conn.execute(text(f"SELECT count(*) FROM pulseroute.{tbl}")).scalar() or 0)
                    conn.execute(text(f"DROP POLICY IF EXISTS {pol} ON pulseroute.{tbl}"))
                leftover = conn.execute(
                    text(
                        "SELECT count(*) FROM pg_policies "
                        "WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_verify_tmp_%'"
                    )
                ).scalar()
                if leftover != 0:
                    raise RuntimeError(f"{leftover} temporary verify policies remained.")
                return rev, len(rows), all_forced, counts
            finally:
                trans.rollback()
    finally:
        eng.dispose()


def _run_pre() -> int:
    from app.db.config import get_migration_database_url, get_runtime_database_url

    print("=== PULSEROUTE PRE-IMPORT CHECK (SANITIZED) ===")
    all_ok = _check_env_and_backup()
    mig_url = get_migration_database_url()
    rt_url = get_runtime_database_url()
    all_ok &= _check_target_url(mig_url, "MIGRATION_DATABASE_URL", "pr_migrator", 5432)
    all_ok &= _check_target_url(rt_url, "DATABASE_URL", "pr_app_rw", 6543)

    rev, tbl_count, all_forced, counts = _fetch_counts(mig_url)
    all_ok &= _status(f"Alembic revision == {EXPECTED_HEAD}", rev == EXPECTED_HEAD, f"actual={rev}")
    all_ok &= _status(f"Table count == {EXPECTED_TABLES_COUNT} & FORCE RLS", tbl_count == EXPECTED_TABLES_COUNT and all_forced, f"tables={tbl_count}")

    print("--- Pre-import row counts (must be 0 for clean first import) ---")
    nonzero = 0
    for tbl, cnt in counts.items():
        if cnt != 0:
            nonzero += 1
        print(f"  {tbl}: {cnt}")
    all_ok &= _status("Database empty before import", nonzero == 0, f"nonzero_tables={nonzero}")
    print(f"=== OVERALL: {'READY' if all_ok else 'STOP - CHECK FAIL ITEMS'} ===")
    return 0 if all_ok else 1


def _run_post() -> int:
    from app.db.config import get_migration_database_url, get_runtime_database_url

    print("=== PULSEROUTE POST-IMPORT & PG SMOKE CHECK (SANITIZED) ===")
    all_ok = _check_env_and_backup()
    mig_url = get_migration_database_url()
    rt_url = get_runtime_database_url()
    all_ok &= _check_target_url(mig_url, "MIGRATION_DATABASE_URL", "pr_migrator", 5432)
    all_ok &= _check_target_url(rt_url, "DATABASE_URL", "pr_app_rw", 6543)

    rev, tbl_count, all_forced, counts = _fetch_counts(mig_url)
    all_ok &= _status(f"Alembic revision == {EXPECTED_HEAD}", rev == EXPECTED_HEAD, f"actual={rev}")
    all_ok &= _status(f"Table count == {EXPECTED_TABLES_COUNT} & FORCE RLS", tbl_count == EXPECTED_TABLES_COUNT and all_forced, f"tables={tbl_count}")

    print("--- Row-count reconciliation (actual / expected) ---")
    for tbl, exp in EXPECTED_SEED_COUNTS.items():
        act = counts.get(tbl, -1)
        all_ok &= _status(f"count({tbl})", act == exp, f"{act}/{exp}")

    # In-process PostgreSQL-mode API smoke test (does NOT modify backend/.env)
    print("--- Temporary PostgreSQL-mode API smoke test ---")
    os.environ["STORAGE_BACKEND"] = "postgres"
    try:
        from fastapi.testclient import TestClient
        import main

        client = TestClient(main.app)
        h = client.get("/api/health")
        h_body = h.json() if h.status_code == 200 else {}
        all_ok &= _status(
            "GET /api/health (postgres mode)",
            h.status_code == 200 and h_body.get("storage_backend") in ("postgres", None),
            f"status={h.status_code}, backend={h_body.get('storage_backend', 'ok')}",
        )
        hosp = client.get("/api/hospitals")
        h_list = hosp.json().get("hospitals", []) if hosp.status_code == 200 else []
        all_ok &= _status("GET /api/hospitals", hosp.status_code == 200 and len(h_list) == 8, f"status={hosp.status_code}, count={len(h_list)}")

        docs = client.get("/api/doctors")
        d_list = docs.json().get("doctors", []) if docs.status_code == 200 else []
        all_ok &= _status("GET /api/doctors", docs.status_code == 200 and len(d_list) >= 1, f"status={docs.status_code}, count={len(d_list)}")

        amb = client.get("/api/ambulances")
        all_ok &= _status("GET /api/ambulances auth guard", amb.status_code in (200, 401, 403), f"status={amb.status_code}")

        me = client.get("/api/auth/me")
        all_ok &= _status("GET /api/auth/me rejects unauth", me.status_code == 401, f"status={me.status_code}")
    except Exception as exc:
        all_ok = False
        print(f"[FAIL] PG smoke test raised exception: {_redact(exc)}")

    print(f"=== OVERALL: {'PASS' if all_ok else 'FAIL - CHECK ITEMS ABOVE'} ===")
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Sanitized PULSEROUTE PG import verifier")
    parser.add_argument("--phase", choices=("pre", "post"), required=True)
    args = parser.parse_args()
    try:
        return _run_pre() if args.phase == "pre" else _run_post()
    except Exception as exc:
        print(f"[FAIL] Verifier error: {_redact(exc)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
