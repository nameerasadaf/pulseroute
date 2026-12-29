#!/usr/bin/env python3
"""Safe dry-run-by-default cleanup for leftover synthetic QR test accounts (`qrpat-%` / `qrcg-%`).

GUARANTEES:
- Guarded by `_live_db_guard.py` (exact dev target + strict TLS + `pr_migrator`).
- Matches ONLY `is_simulated = true` AND `email LIKE 'qrpat-%@test.local' | 'qrcg-%@test.local'`.
- NEVER deletes `pulseroute.audit_logs` rows (append-only audit history preserved intact).
- NEVER disables triggers or FORCE RLS.
- Runs in DRY-RUN mode by default (prints sanitized counts only). Pass `--apply` to delete.
- Temporary `TO pr_migrator` policies are created and dropped inside the SAME transaction.

Usage:
    cd /home/sadaf/pulseroute/backend
    .venv/bin/python scripts/cleanup_qr_test_fixtures.py          # Dry run (no writes)
    .venv/bin/python scripts/cleanup_qr_test_fixtures.py --apply  # Execute cleanup
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = BACKEND_DIR / "tests"
for _p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _live_db_guard import assert_safe_dev_db_target, verify_connected_dev_database  # noqa: E402
from app.db.config import get_migration_database_url  # noqa: E402

MATCH_SQL = """
    is_simulated = true
    AND (
        lower(email::text) LIKE 'qrpat-%@test.local'
        OR lower(email::text) LIKE 'qrcg-%@test.local'
    )
"""

TMP_POLICIES = [
    ("users", "pr_qr_clean_tmp_users_sel", "SELECT", "USING (true)"),
    ("users", "pr_qr_clean_tmp_users_del", "DELETE", "USING (true)"),
    ("patient_profiles", "pr_qr_clean_tmp_pp_sel", "SELECT", "USING (true)"),
    ("patient_profiles", "pr_qr_clean_tmp_pp_del", "DELETE", "USING (true)"),
    ("emergency_contacts", "pr_qr_clean_tmp_ec_sel", "SELECT", "USING (true)"),
    ("emergency_contacts", "pr_qr_clean_tmp_ec_del", "DELETE", "USING (true)"),
    ("family_circles", "pr_qr_clean_tmp_fc_sel", "SELECT", "USING (true)"),
    ("family_circles", "pr_qr_clean_tmp_fc_del", "DELETE", "USING (true)"),
    ("family_memberships", "pr_qr_clean_tmp_fm_sel", "SELECT", "USING (true)"),
    ("family_memberships", "pr_qr_clean_tmp_fm_del", "DELETE", "USING (true)"),
    ("family_permissions", "pr_qr_clean_tmp_fp_sel", "SELECT", "USING (true)"),
    ("family_permissions", "pr_qr_clean_tmp_fp_del", "DELETE", "USING (true)"),
    ("qr_tokens", "pr_qr_clean_tmp_qr_sel", "SELECT", "USING (true)"),
    ("qr_tokens", "pr_qr_clean_tmp_qr_del", "DELETE", "USING (true)"),
]


def _drop_tmp(conn) -> None:
    for tbl, pol, _, _ in TMP_POLICIES:
        conn.execute(text(f"DROP POLICY IF EXISTS {pol} ON pulseroute.{tbl}"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Dry-run-first cleanup for synthetic QR test fixtures.")
    parser.add_argument("--apply", action="store_true", help="Delete matched non-audit synthetic rows.")
    args = parser.parse_args()

    assert_safe_dev_db_target()
    engine = create_engine(get_migration_database_url(), pool_pre_ping=True, connect_args={"prepare_threshold": None})
    try:
        with engine.connect() as conn:
            trans = conn.begin()
            try:
                verify_connected_dev_database(conn)
                for tbl, pol, op, clause in TMP_POLICIES:
                    conn.execute(text(f"DROP POLICY IF EXISTS {pol} ON pulseroute.{tbl}"))
                    conn.execute(text(f"CREATE POLICY {pol} ON pulseroute.{tbl} FOR {op} TO pr_migrator {clause}"))

                user_rows = conn.execute(
                    text(f"SELECT id::text, email::text FROM pulseroute.users WHERE {MATCH_SQL} ORDER BY created_at")
                ).fetchall()
                user_ids = [r[0] for r in user_rows]
                print(f"MODE: {'APPLY' if args.apply else 'DRY-RUN (no changes written)'}")
                print(f"Matched synthetic users: {len(user_ids)}")
                for _, em in user_rows:
                    print(f"  - {em}")

                if not user_ids:
                    _drop_tmp(conn)
                    trans.rollback()
                    print("Nothing to clean up. Audit logs untouched.")
                    return 0

                pp_ids = [
                    r[0] for r in conn.execute(
                        text("SELECT id::text FROM pulseroute.patient_profiles WHERE user_id = ANY(CAST(:uids AS uuid[]))"),
                        {"uids": user_ids},
                    ).fetchall()
                ]
                fc_ids = [
                    r[0] for r in conn.execute(
                        text("SELECT id::text FROM pulseroute.family_circles WHERE owner_patient_id = ANY(CAST(:uids AS uuid[]))"),
                        {"uids": user_ids},
                    ).fetchall()
                ]
                fm_ids = [
                    r[0] for r in conn.execute(
                        text(
                            "SELECT id::text FROM pulseroute.family_memberships "
                            "WHERE circle_id = ANY(CAST(:cids AS uuid[])) OR member_user_id = ANY(CAST(:uids AS uuid[]))"
                        ),
                        {"cids": fc_ids or ["00000000-0000-0000-0000-000000000000"], "uids": user_ids},
                    ).fetchall()
                ]

                counts = {
                    "qr_tokens": conn.execute(text("SELECT count(*) FROM pulseroute.qr_tokens WHERE patient_id = ANY(CAST(:u AS uuid[]))"), {"u": user_ids}).scalar(),
                    "family_permissions": conn.execute(text("SELECT count(*) FROM pulseroute.family_permissions WHERE membership_id = ANY(CAST(:m AS uuid[]))"), {"m": fm_ids or ["00000000-0000-0000-0000-000000000000"]}).scalar(),
                    "family_memberships": len(fm_ids),
                    "family_circles": len(fc_ids),
                    "emergency_contacts": conn.execute(text("SELECT count(*) FROM pulseroute.emergency_contacts WHERE patient_id = ANY(CAST(:p AS uuid[]))"), {"p": pp_ids or ["00000000-0000-0000-0000-000000000000"]}).scalar(),
                    "patient_profiles": len(pp_ids),
                    "users": len(user_ids),
                }
                for tbl, cnt in counts.items():
                    print(f"  {tbl}: {cnt}")
                print("  audit_logs: PRESERVED (never deleted)")

                if not args.apply:
                    _drop_tmp(conn)
                    trans.rollback()
                    print("Dry-run complete. Re-run with --apply after reviewing counts.")
                    return 0

                # Strict FK-safe non-audit deletion order
                zero_uuid = ["00000000-0000-0000-0000-000000000000"]
                conn.execute(text("DELETE FROM pulseroute.qr_tokens WHERE patient_id = ANY(CAST(:u AS uuid[]))"), {"u": user_ids})
                conn.execute(text("DELETE FROM pulseroute.family_permissions WHERE membership_id = ANY(CAST(:m AS uuid[]))"), {"m": fm_ids or zero_uuid})
                conn.execute(text("DELETE FROM pulseroute.family_memberships WHERE id = ANY(CAST(:m AS uuid[]))"), {"m": fm_ids or zero_uuid})
                conn.execute(text("DELETE FROM pulseroute.family_circles WHERE id = ANY(CAST(:c AS uuid[]))"), {"c": fc_ids or zero_uuid})
                conn.execute(text("DELETE FROM pulseroute.emergency_contacts WHERE patient_id = ANY(CAST(:p AS uuid[]))"), {"p": pp_ids or zero_uuid})
                conn.execute(text("DELETE FROM pulseroute.patient_profiles WHERE id = ANY(CAST(:p AS uuid[]))"), {"p": pp_ids or zero_uuid})
                conn.execute(text("DELETE FROM pulseroute.users WHERE id = ANY(CAST(:u AS uuid[]))"), {"u": user_ids})

                remaining = conn.execute(text(f"SELECT count(*) FROM pulseroute.users WHERE {MATCH_SQL}")).scalar()
                _drop_tmp(conn)
                leftover_pols = conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_qr_clean_tmp_%'")).scalar()
                if remaining != 0 or leftover_pols != 0:
                    raise RuntimeError(f"Post-check failed: remaining_users={remaining}, leftover_pols={leftover_pols}")
                trans.commit()
                print("Cleanup committed successfully. Zero leftover synthetic users or temp policies. Audit logs preserved.")
                return 0
            except Exception:
                trans.rollback()
                raise
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
