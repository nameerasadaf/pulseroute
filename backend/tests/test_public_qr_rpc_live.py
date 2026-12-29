"""Bounded opt-in live PostgreSQL test for migration 0017 public QR pass RPC.

Verifies against the exact synthetic dev DB target (via `_live_db_guard.py`) WITHOUT
deleting `audit_logs` rows or disabling any append-only trigger:
1. Alembic revision == 0017 and `pulseroute.resolve_public_qr_pass(text)` is SECURITY DEFINER
   with EXECUTE granted ONLY to `pr_app_rw` (revoked from `PUBLIC` and `pr_readonly`).
2. `pr_app_rw` sees 0 rows directly on `qr_tokens` and `patient_profiles` without RLS context.
3. All synthetic fixtures, RPC calls, and temp policies execute inside ONE `pr_migrator`
   transaction that is ALWAYS rolled back in `finally` — leaving ZERO synthetic rows,
   ZERO temporary policies, and ZERO audit trigger changes.
4. Active synthetic token returns ONLY consented fields (`blood_group`, `allergies`,
   `emergency_contacts`), omits unconsented `conditions` / `current_medications`,
   decrypts contact phone numbers, increments `scan_count`, and records an anonymized
   `audit_logs` row with ZERO raw token or hash.
5. Expired, revoked, unknown, and malformed tokens ALL return `{"status": "not_found"}`
   (restrictive `FOR UPDATE` RLS policy intentionally hides inactive tokens) with ZERO patient data.

Run manually:
    cd /home/sadaf/pulseroute/backend && PULSEROUTE_RUN_LIVE_DB_TESTS=1 .venv/bin/python -m pytest tests/test_public_qr_rpc_live.py -v
"""

from __future__ import annotations

import hashlib
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
for _p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RUN_LIVE = os.getenv("PULSEROUTE_RUN_LIVE_DB_TESTS") == "1"
pytestmark = pytest.mark.skipif(not RUN_LIVE, reason="Opt-in live DB test (set PULSEROUTE_RUN_LIVE_DB_TESTS=1)")


@pytest.fixture(autouse=True, scope="module")
def _guard_dev_target() -> None:
    from _live_db_guard import assert_safe_dev_db_target
    assert_safe_dev_db_target()


def test_public_qr_pass_rpc_0017_security_and_scopes() -> None:
    from _live_db_guard import verify_connected_dev_database
    from app.db.config import get_migration_database_url, get_runtime_database_url
    from app.security.crypto import decrypt_field, encrypt_field

    mig_engine = create_engine(get_migration_database_url(), pool_pre_ping=True, connect_args={"prepare_threshold": None})
    app_engine = create_engine(get_runtime_database_url(), pool_pre_ping=True, connect_args={"prepare_threshold": None})

    tag = uuid.uuid4().hex[:8]
    patient_id = str(uuid.uuid4())
    caregiver_id = str(uuid.uuid4())
    pp_id = str(uuid.uuid4())
    ec_id = str(uuid.uuid4())
    fc_id = str(uuid.uuid4())
    fm_id = str(uuid.uuid4())
    fp_id = str(uuid.uuid4())
    tok_active_id = str(uuid.uuid4())
    tok_exp_id = str(uuid.uuid4())
    tok_rev_id = str(uuid.uuid4())

    raw_active = secrets.token_urlsafe(32)
    hash_active = hashlib.sha256(raw_active.encode("utf-8")).hexdigest()
    hash_exp = hashlib.sha256(secrets.token_urlsafe(32).encode("utf-8")).hexdigest()
    hash_rev = hashlib.sha256(secrets.token_urlsafe(32).encode("utf-8")).hexdigest()

    tmp_policies = [
        ("users", "pr_qr17_tmp_users_ins", "INSERT", "WITH CHECK (true)"),
        ("patient_profiles", "pr_qr17_tmp_pp_ins", "INSERT", "WITH CHECK (true)"),
        ("emergency_contacts", "pr_qr17_tmp_ec_ins", "INSERT", "WITH CHECK (true)"),
        ("family_circles", "pr_qr17_tmp_fc_ins", "INSERT", "WITH CHECK (true)"),
        ("family_memberships", "pr_qr17_tmp_fm_ins", "INSERT", "WITH CHECK (true)"),
        ("family_permissions", "pr_qr17_tmp_fp_ins", "INSERT", "WITH CHECK (true)"),
        ("qr_tokens", "pr_qr17_tmp_qr_ins", "INSERT", "WITH CHECK (true)"),
        ("audit_logs", "pr_qr17_tmp_aud_sel", "SELECT", "USING (true)"),
    ]

    try:
        # 1. Verify direct unauthenticated `pr_app_rw` isolation (read-only)
        with app_engine.connect() as aconn:
            assert aconn.execute(text("SELECT count(*) FROM pulseroute.qr_tokens")).scalar() == 0
            assert aconn.execute(text("SELECT count(*) FROM pulseroute.patient_profiles")).scalar() == 0
            assert aconn.execute(text("SELECT pulseroute.resolve_public_qr_pass(:th)"), {"th": "0" * 64}).scalar() == {"status": "not_found"}
            assert aconn.execute(text("SELECT pulseroute.resolve_public_qr_pass(:th)"), {"th": "not-a-hash"}).scalar() == {"status": "not_found"}
            aconn.rollback()

        # 2. Single rolled-back `pr_migrator` transaction for catalog checks, synthetic fixtures & RPC tests
        with mig_engine.connect() as mconn:
            trans = mconn.begin()
            try:
                verify_connected_dev_database(mconn, "pr_migrator")
                ver = mconn.execute(text("SELECT version_num FROM pulseroute.alembic_version")).scalar()
                assert ver == "0017", f"Expected revision 0017, got {ver}"

                secdef = mconn.execute(
                    text(
                        "SELECT p.prosecdef FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                        "WHERE n.nspname = 'pulseroute' AND p.proname = 'resolve_public_qr_pass'"
                    )
                ).scalar()
                assert secdef is True
                assert mconn.execute(text("SELECT has_function_privilege('pr_app_rw', 'pulseroute.resolve_public_qr_pass(text)', 'EXECUTE')")).scalar() is True
                assert mconn.execute(text("SELECT has_function_privilege('pr_readonly', 'pulseroute.resolve_public_qr_pass(text)', 'EXECUTE')")).scalar() is False

                # Create temp INSERT/SELECT policies ONLY inside this rolled-back transaction
                for tbl, pol, op, clause in tmp_policies:
                    mconn.execute(text(f"DROP POLICY IF EXISTS {pol} ON pulseroute.{tbl}"))
                    mconn.execute(text(f"CREATE POLICY {pol} ON pulseroute.{tbl} FOR {op} TO pr_migrator {clause}"))

                ec_phone_enc = encrypt_field("+919000011122", aad=f"emergency_contacts.phone:{pp_id}")
                cg_phone_enc = encrypt_field("+919000033344", aad=f"users.phone:{caregiver_id}")
                now = datetime.now(timezone.utc)

                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.users (id, email, full_name, is_active, is_simulated, phone_enc) "
                        "VALUES (:id, :em, :fn, true, true, :pe)"
                    ),
                    {"id": patient_id, "em": f"qrpat-{tag}@test.local", "fn": f"QR Test Patient {tag}", "pe": None},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.users (id, email, full_name, is_active, is_simulated, phone_enc) "
                        "VALUES (:id, :em, :fn, true, true, :pe)"
                    ),
                    {"id": caregiver_id, "em": f"qrcg-{tag}@test.local", "fn": f"QR Caregiver {tag}", "pe": cg_phone_enc},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.patient_profiles (id, user_id, blood_group, allergies, conditions, current_medications) "
                        "VALUES (:id, :uid, 'B+', ARRAY['Penicillin'], ARRAY['SECRET_CONDITION'], ARRAY['MedA'])"
                    ),
                    {"id": pp_id, "uid": patient_id},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.emergency_contacts (id, patient_id, name, relationship, phone_enc, priority_order) "
                        "VALUES (:id, :pid, 'Test Contact', 'Sister', :pe, 1)"
                    ),
                    {"id": ec_id, "pid": pp_id, "pe": ec_phone_enc},
                )
                mconn.execute(
                    text("INSERT INTO pulseroute.family_circles (id, owner_patient_id) VALUES (:id, :uid)"),
                    {"id": fc_id, "uid": patient_id},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.family_memberships (id, circle_id, member_user_id, invited_contact_bidx, relationship, status) "
                        "VALUES (:id, :cid, :muid, 'bidx-' || left(CAST(CAST(:id AS uuid) AS text), 12), 'Brother', 'active')"
                    ),
                    {"id": fm_id, "cid": fc_id, "muid": caregiver_id},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.family_permissions (id, membership_id, permission_category, granted, granted_at) "
                        "VALUES (:id, :mid, 'emergency_alerts', true, now())"
                    ),
                    {"id": fp_id, "mid": fm_id},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.qr_tokens (id, patient_id, token_hash, allowed_scope, expires_at, created_at) "
                        "VALUES (:id, :uid, :th, ARRAY['blood_group','allergies','emergency_contacts'], :exp, :cr)"
                    ),
                    {"id": tok_active_id, "uid": patient_id, "th": hash_active, "exp": now + timedelta(minutes=30), "cr": now - timedelta(minutes=1)},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.qr_tokens (id, patient_id, token_hash, allowed_scope, expires_at, created_at) "
                        "VALUES (:id, :uid, :th, ARRAY['blood_group'], :exp, :cr)"
                    ),
                    {"id": tok_exp_id, "uid": patient_id, "th": hash_exp, "exp": now - timedelta(minutes=5), "cr": now - timedelta(minutes=30)},
                )
                mconn.execute(
                    text(
                        "INSERT INTO pulseroute.qr_tokens (id, patient_id, token_hash, allowed_scope, expires_at, revoked_at, created_at) "
                        "VALUES (:id, :uid, :th, ARRAY['blood_group'], :exp, now(), :cr)"
                    ),
                    {"id": tok_rev_id, "uid": patient_id, "th": hash_rev, "exp": now + timedelta(minutes=30), "cr": now - timedelta(minutes=1)},
                )

                # Active scan via SECURITY DEFINER RPC (same `pr_migrator` + FORCE RLS owner context)
                res = mconn.execute(text("SELECT pulseroute.resolve_public_qr_pass(:th)"), {"th": hash_active}).scalar()
                assert res["status"] == "ok"
                sd = res["shared_data"]
                assert sd["blood_group"] == "B+"
                assert sd["allergies"] == ["Penicillin"]
                assert "conditions" not in sd and "current_medications" not in sd
                assert "SECRET_CONDITION" not in str(res)
                assert decrypt_field(bytes.fromhex(res["contacts_enc"][0]["phone_enc_hex"]), aad=f"emergency_contacts.phone:{pp_id}") == "+919000011122"
                assert decrypt_field(bytes.fromhex(res["family_contacts_enc"][0]["phone_enc_hex"]), aad=f"users.phone:{caregiver_id}") == "+919000033344"

                scan_count = mconn.execute(text("SELECT scan_count FROM pulseroute.qr_tokens WHERE id = :id"), {"id": tok_active_id}).scalar()
                assert scan_count == 1

                # Expired, revoked, unknown & malformed tokens: restrictive FOR UPDATE RLS hides inactive rows
                for label, bad_hash in [
                    ("expired", hash_exp),
                    ("revoked", hash_rev),
                    ("unknown", "0" * 64),
                    ("malformed", "not-a-hash"),
                ]:
                    bad_res = mconn.execute(text("SELECT pulseroute.resolve_public_qr_pass(:th)"), {"th": bad_hash}).scalar()
                    assert bad_res == {"status": "not_found"}, f"{label}: unexpected response {bad_res}"
                    for forbidden in ("shared_data", "contacts_enc", "family_contacts_enc", "SECRET_CONDITION", "Penicillin", "+919000011122", "+919000033344"):
                        assert forbidden not in str(bad_res), f"{label}: leaked {forbidden}"

                # Confirm anonymized audit log entry exists inside transaction with ZERO raw token/hash
                aud_rows = mconn.execute(
                    text("SELECT actor_role, event_type, action, metadata_sanitized::text FROM pulseroute.audit_logs WHERE resource_id = :rid"),
                    {"rid": tok_active_id},
                ).fetchall()
                assert len(aud_rows) == 1
                assert aud_rows[0][0] == "anonymous" and aud_rows[0][1] == "pulse_pass" and aud_rows[0][2] == "public_scanned"
                assert raw_active not in aud_rows[0][3] and hash_active not in aud_rows[0][3]
            finally:
                # Always roll back — removes ALL synthetic rows, audit test row, and temp policies
                # without ever executing DELETE on append-only `audit_logs` or disabling triggers.
                trans.rollback()

        # 3. Verify zero leftover temp policies after rollback (read-only)
        with mig_engine.connect() as mconn:
            leftover_pols = mconn.execute(
                text("SELECT count(*) FROM pg_policies WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_qr17_tmp_%'")
            ).scalar()
            assert leftover_pols == 0
            mconn.rollback()
    finally:
        mig_engine.dispose()
        app_engine.dispose()
