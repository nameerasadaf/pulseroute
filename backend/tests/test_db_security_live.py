"""
Live PostgreSQL security & RLS enforcement test suite (prepared for Phase 2.2D.3).

SKIPPED BY DEFAULT during local development and Phase 2.2D.2.
Run explicitly ONLY against the synthetic development database AFTER migrations 0001-0004:

    PULSEROUTE_RUN_LIVE_DB_TESTS=1 backend/.venv/bin/python -m pytest backend/tests/test_db_security_live.py -v

Safety rules:
- Refuses execution if APP_ENV/PULSEROUTE_ENV indicates production.
- Uses ONLY pr_app_rw (port 6543), pr_readonly (port 5432), and pr_migrator (port 5432)
  with strict sslmode=verify-full. Never uses administrator credentials.
- Every mutating test uses synthetic IDs inside a rolled-back transaction (zero persistent rows).
"""

from __future__ import annotations

import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
for _p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RUN_LIVE = os.getenv("PULSEROUTE_RUN_LIVE_DB_TESTS", "").strip() == "1"
pytestmark = pytest.mark.skipif(
    not RUN_LIVE,
    reason="Live DB security tests run only in Phase 2.2D.3 with PULSEROUTE_RUN_LIVE_DB_TESTS=1.",
)

from app.db.config import (  # noqa: E402
    get_migration_database_url,
    get_readonly_database_url,
    get_runtime_database_url,
)

ALL_FUTURE_TABLES = (
    "user_preferences",
    "external_identity_links",
    "doctor_schedules",
    "appointment_slots",
    "video_sessions",
    "ambulance_operators",
    "ambulance_tariff_rules",
    "scheduled_ambulance_bookings",
    "discharge_plans",
    "feedback_entries",
    "family_circles",
    "family_memberships",
    "family_permissions",
    "whatsapp_bindings",
    "notification_deliveries",
    "pharmacies",
    "pharmacy_orders",
    "laboratories",
    "lab_orders",
    "lab_reports",
    "scheme_packages",
    "insurance_policies",
    "cost_estimates",
    "preauth_requests",
    "qr_tokens",
    "er_handover_packets",
    "offline_sync_events",
)

LOCKED_EXTERNAL_TABLES = (
    "external_identity_links",
    "video_sessions",
)

ACTIVATED_FORMER_FUTURE_TABLES = tuple(
    t for t in ALL_FUTURE_TABLES if t not in LOCKED_EXTERNAL_TABLES
)

APPEND_ONLY_TABLES = (
    "audit_logs",
    "consent_records",
    "emergency_status_events",
    "hospital_capacity_snapshots",
)


@pytest.fixture(autouse=True, scope="module")
def _refuse_production_target() -> None:
    from _live_db_guard import assert_safe_dev_db_target
    assert_safe_dev_db_target()


def _runtime_engine():
    return create_engine(
        get_runtime_database_url(),
        future=True,
        hide_parameters=True,
        pool_size=2,
        max_overflow=0,
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )


def _readonly_engine():
    return create_engine(
        get_readonly_database_url(),
        future=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 10,
            "options": "-c default_transaction_read_only=on -c statement_timeout=10000",
        },
    )


def _set_tx_ctx(conn, *, user_id="", role="", hospital_id="", rate_limit_op="") -> None:
    conn.execute(text("SET LOCAL search_path = pulseroute, extensions"))
    conn.execute(
        text(
            "SELECT set_config('app.current_user_id', :uid, true), "
            "set_config('app.current_role', :role, true), "
            "set_config('app.current_hospital_id', :hid, true), "
            "set_config('app.rate_limit_op', :rl, true)"
        ),
        {"uid": user_id, "role": role, "hid": hospital_id, "rl": rate_limit_op},
    )


def _seed_base_fixture(conn):
    ids = {k: str(uuid.uuid4()) for k in ("reg", "p1", "p2", "doc1", "doc2", "sp1", "sp2", "h1", "h2", "admin", "pp1", "req1", "disp1", "rx1", "apt1")}
    _set_tx_ctx(conn, user_id=ids["admin"], role="platform_admin")
    conn.execute(
        text(
            "INSERT INTO pulseroute.regions (id, code, name, state_code, center_point) "
            "VALUES (:id, :code, 'Test', 'IN-TG', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography)"
        ),
        {"id": ids["reg"], "code": f"T-{ids['reg'][:8]}"},
    )
    for key in ("p1", "p2", "doc1", "doc2", "admin"):
        conn.execute(
            text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'Synthetic', true)"),
            {"id": ids[key], "em": f"{ids[key]}@example.test"},
        )
    for hkey in ("h1", "h2"):
        conn.execute(
            text(
                "INSERT INTO pulseroute.hospitals (id, region_id, name, district, address, phone, tier, location, is_simulated) "
                "VALUES (:id, :rid, 'Test Hosp', 'Test', 'Addr', '000', 'Tertiary', "
                "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
            ),
            {"id": ids[hkey], "rid": ids["reg"]},
        )
    for spkey, dkey in (("sp1", "doc1"), ("sp2", "doc2")):
        conn.execute(
            text("INSERT INTO pulseroute.staff_profiles (id, user_id, hospital_id, full_name, is_simulated) VALUES (:id, :uid, :hid, 'Dr Synthetic', true)"),
            {"id": ids[spkey], "uid": ids[dkey], "hid": ids["h1"]},
        )

    _set_tx_ctx(conn, user_id=ids["p1"], role="patient")
    conn.execute(
        text("INSERT INTO pulseroute.patient_profiles (id, user_id) VALUES (:id, :uid)"),
        {"id": ids["pp1"], "uid": ids["p1"]},
    )
    conn.execute(
        text(
            "INSERT INTO pulseroute.emergency_requests "
            "(id, display_code, region_id, patient_id, patient_profile_id, patient_name_snapshot, contact_phone_enc, "
            "location_label, pickup_location, category, situation_summary, selected_hospital_id, "
            "transport_mode, status, is_simulated) "
            "VALUES (:id, :dc, :rid, :pid, :ppid, 'P1', E'\\\\x00', 'Hyd', "
            "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, 'cardiac', 'Test', :hid, "
            "'ambulance', 'pending_hospital', true)"
        ),
        {"id": ids["req1"], "dc": f"REQ-T-{ids['req1'][:8]}", "rid": ids["reg"], "pid": ids["p1"], "ppid": ids["pp1"], "hid": ids["h1"]},
    )
    conn.execute(
        text(
            "INSERT INTO pulseroute.ambulance_dispatches "
            "(id, emergency_request_id, patient_id, destination_hospital_id, pickup_label, pickup_location, status, is_simulated) "
            "VALUES (:id, :rid, :pid, :hid, 'Hyd', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, 'request_submitted', true)"
        ),
        {"id": ids["disp1"], "rid": ids["req1"], "pid": ids["p1"], "hid": ids["h1"]},
    )
    conn.execute(
        text(
            "INSERT INTO pulseroute.appointments (id, patient_id, staff_id, hospital_id, mode, status, is_simulated) "
            "VALUES (:id, :pid, :sid, :hid, 'in_person', 'requested', true)"
        ),
        {"id": ids["apt1"], "pid": ids["p1"], "sid": ids["sp1"], "hid": ids["h1"]},
    )

    _set_tx_ctx(conn, user_id=ids["doc1"], role="doctor", hospital_id=ids["h1"])
    conn.execute(
        text(
            "INSERT INTO pulseroute.prescriptions "
            "(id, patient_id, staff_id, hospital_id, doctor_name_snapshot, hospital_name_snapshot, issued_date, is_simulated) "
            "VALUES (:id, :pid, :sid, :hid, 'Dr Synthetic', 'Test Hosp', current_date, true)"
        ),
        {"id": ids["rx1"], "pid": ids["p1"], "sid": ids["sp1"], "hid": ids["h1"]},
    )
    return ids


def test_rls_enabled_and_forced_on_all_60_tables() -> None:
    from _live_db_guard import verify_connected_dev_database
    eng = create_engine(get_migration_database_url(), future=True, hide_parameters=True)
    try:
        with eng.connect() as conn:
            verify_connected_dev_database(conn, "pr_migrator")
            rev = conn.execute(text("SELECT version_num FROM pulseroute.alembic_version")).scalar()
            assert rev == "0013", f"Expected Alembic head 0013, got {rev}"
            rows = conn.execute(
                text(
                    "SELECT relname, relrowsecurity, relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'pulseroute' AND c.relkind = 'r' "
                    "AND relname <> 'alembic_version' ORDER BY relname"
                )
            ).all()
            assert len(rows) == 60
            assert all(r.relrowsecurity and r.relforcerowsecurity for r in rows)
    finally:
        eng.dispose()


def test_alembic_version_inaccessible_to_runtime_roles() -> None:
    for factory in (_runtime_engine, _readonly_engine):
        eng = factory()
        try:
            with eng.connect() as conn:
                with pytest.raises(ProgrammingError):
                    with conn.begin_nested():
                        conn.execute(text("SELECT version_num FROM pulseroute.alembic_version"))
        finally:
            eng.dispose()


def test_fail_closed_empty_and_malformed_context() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            _set_tx_ctx(conn, user_id="", role="")
            for tbl in ("users", "emergency_requests", "notifications", "consent_records", "patient_profiles", "prescriptions", "rate_limit_buckets"):
                assert conn.execute(text(f"SELECT count(*) FROM pulseroute.{tbl}")).scalar() == 0

            # Malformed UUID context must NOT crash or widen visibility
            _set_tx_ctx(conn, user_id="not-a-uuid", role="platform_admin")
            assert conn.execute(text("SELECT pulseroute.current_user_id()")).scalar() is None
            assert conn.execute(text("SELECT pulseroute.is_platform_admin()")).scalar() is False
            assert conn.execute(text("SELECT count(*) FROM pulseroute.users")).scalar() == 0
            trans.rollback()
    finally:
        eng.dispose()


def test_unauthorized_sensitive_user_column_updates_denied() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)
            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")

            # Safe self-service column update succeeds
            conn.execute(text("UPDATE pulseroute.users SET full_name = 'Updated Name' WHERE id = :id"), {"id": ids["p1"]})

            # Sensitive security attributes MUST be denied via column-level grants
            for stmt in (
                "UPDATE pulseroute.users SET password_hash = 'evil' WHERE id = :id",
                "UPDATE pulseroute.users SET is_active = false WHERE id = :id",
                "UPDATE pulseroute.users SET is_email_verified = true WHERE id = :id",
                "UPDATE pulseroute.users SET mfa_enabled = true WHERE id = :id",
                "UPDATE pulseroute.users SET email = 'spoof@example.test' WHERE id = :id",
                "UPDATE pulseroute.users SET is_simulated = false WHERE id = :id",
            ):
                with pytest.raises(ProgrammingError):
                    with conn.begin_nested():
                        conn.execute(text(stmt), {"id": ids["p1"]})
            trans.rollback()
    finally:
        eng.dispose()


def test_cross_patient_cross_hospital_role_escalation_and_nullable_notification() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)
            _set_tx_ctx(conn, user_id=ids["admin"], role="platform_admin")
            conn.execute(
                text(
                    "INSERT INTO pulseroute.notifications (id, recipient_user_id, recipient_role, hospital_id, title, message, is_simulated) "
                    "VALUES (:id, NULL, 'patient', NULL, 'Legacy', 'Hidden', true)"
                ),
                {"id": str(uuid.uuid4())},
            )

            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")
            assert conn.execute(text("SELECT count(*) FROM pulseroute.emergency_requests WHERE id = :id"), {"id": ids["req1"]}).scalar() == 1
            assert conn.execute(text("SELECT count(*) FROM pulseroute.notifications")).scalar() == 0

            _set_tx_ctx(conn, user_id=ids["p2"], role="patient")
            assert conn.execute(text("SELECT count(*) FROM pulseroute.emergency_requests WHERE id = :id"), {"id": ids["req1"]}).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM pulseroute.users WHERE id = :id"), {"id": ids["p1"]}).scalar() == 0

            # Cross-hospital isolation
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="hospital_admin", hospital_id=ids["h1"])
            assert conn.execute(text("SELECT count(*) FROM pulseroute.emergency_requests WHERE id = :id"), {"id": ids["req1"]}).scalar() == 1
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="hospital_admin", hospital_id=ids["h2"])
            assert conn.execute(text("SELECT count(*) FROM pulseroute.emergency_requests WHERE id = :id"), {"id": ids["req1"]}).scalar() == 0

            # Zero self-role escalation
            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(
                        text("INSERT INTO pulseroute.user_role_assignments (id, user_id, role) VALUES (:id, :uid, 'platform_admin')"),
                        {"id": str(uuid.uuid4()), "uid": ids["p1"]},
                    )
            trans.rollback()
    finally:
        eng.dispose()


def test_unauthorized_clinical_access_denied() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)

            # Assigned doctor sees own prescription & appointment
            _set_tx_ctx(conn, user_id=ids["doc1"], role="doctor", hospital_id=ids["h1"])
            assert conn.execute(text("SELECT count(*) FROM pulseroute.prescriptions WHERE id = :id"), {"id": ids["rx1"]}).scalar() == 1
            assert conn.execute(text("SELECT count(*) FROM pulseroute.appointments WHERE id = :id"), {"id": ids["apt1"]}).scalar() == 1

            # Unassigned doctor in SAME hospital sees ZERO prescriptions/appointments
            _set_tx_ctx(conn, user_id=ids["doc2"], role="doctor", hospital_id=ids["h1"])
            assert conn.execute(text("SELECT count(*) FROM pulseroute.prescriptions WHERE id = :id"), {"id": ids["rx1"]}).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM pulseroute.appointments WHERE id = :id"), {"id": ids["apt1"]}).scalar() == 0

            # hospital_admin and platform_admin have ZERO access to prescriptions
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="hospital_admin", hospital_id=ids["h1"])
            assert conn.execute(text("SELECT count(*) FROM pulseroute.prescriptions WHERE id = :id"), {"id": ids["rx1"]}).scalar() == 0

            _set_tx_ctx(conn, user_id=ids["admin"], role="platform_admin")
            assert conn.execute(text("SELECT count(*) FROM pulseroute.prescriptions WHERE id = :id"), {"id": ids["rx1"]}).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM pulseroute.patient_profiles WHERE id = :id"), {"id": ids["pp1"]}).scalar() == 0
            trans.rollback()
    finally:
        eng.dispose()


def test_unauthorized_emergency_status_and_assignment_changes_denied() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)
            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")

            # Patient cannot forge accepted status, hospital response, reassignment, or relabel simulated->live
            for sql_stmt in (
                "UPDATE pulseroute.emergency_requests SET status = 'accepted' WHERE id = :req",
                "UPDATE pulseroute.emergency_requests SET selected_hospital_id = :h2 WHERE id = :req",
                "UPDATE pulseroute.emergency_requests SET is_simulated = false WHERE id = :req",
                "UPDATE pulseroute.ambulance_dispatches SET status = 'assigned' WHERE id = :disp",
                "UPDATE pulseroute.ambulance_dispatches SET is_simulated = false WHERE id = :disp",
                "INSERT INTO pulseroute.emergency_status_events (id, emergency_request_id, to_status, actor_id) VALUES (:eid, :req, 'accepted', :p1)",
            ):
                with pytest.raises(DBAPIError):
                    with conn.begin_nested():
                        conn.execute(text(sql_stmt), {"eid": str(uuid.uuid4()), "req": ids["req1"], "h2": ids["h2"], "disp": ids["disp1"], "p1": ids["p1"]})

            # Legitimate patient cancellation succeeds
            conn.execute(text("UPDATE pulseroute.emergency_requests SET status = 'cancelled' WHERE id = :req"), {"req": ids["req1"]})
            # Terminal status cannot reopen
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(text("UPDATE pulseroute.emergency_requests SET status = 'pending_hospital' WHERE id = :req"), {"req": ids["req1"]})
            trans.rollback()
    finally:
        eng.dispose()


def test_arbitrary_audit_insert_and_rate_limit_without_context_denied() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="patient")
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.audit_logs (id, event_id, event_type, action, outcome, actor_user_id) "
                            "VALUES (:id, :ev, 'auth', 'spoof', 'ok', NULL)"
                        ),
                        {"id": str(uuid.uuid4()), "ev": f"ev-{uuid.uuid4()}"},
                    )
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.rate_limit_buckets (bucket_key, window_start, hit_count, expires_at) "
                            "VALUES (:k, now(), 1, now() + interval '1 minute')"
                        ),
                        {"k": f"rl-{uuid.uuid4()}"},
                    )
            # Explicit server rate-limit context succeeds
            _set_tx_ctx(conn, rate_limit_op="server")
            conn.execute(
                text(
                    "INSERT INTO pulseroute.rate_limit_buckets (bucket_key, window_start, hit_count, expires_at) "
                    "VALUES (:k, now(), 1, now() + interval '1 minute')"
                ),
                {"k": f"rl-{uuid.uuid4()}"},
            )
            trans.rollback()
    finally:
        eng.dispose()


def test_locked_external_tables_denied_and_activated_tables_fail_closed() -> None:
    from _live_db_guard import verify_connected_dev_database
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            try:
                verify_connected_dev_database(conn, "pr_app_rw")
                for tbl in LOCKED_EXTERNAL_TABLES:
                    with pytest.raises(ProgrammingError):
                        with conn.begin_nested():
                            conn.execute(text(f"SELECT count(*) FROM pulseroute.{tbl}"))
                _set_tx_ctx(conn, user_id="", role="")
                for tbl in ACTIVATED_FORMER_FUTURE_TABLES:
                    if tbl in ("ambulance_operators", "ambulance_tariff_rules", "doctor_schedules", "appointment_slots", "pharmacies", "laboratories", "scheme_packages", "cost_estimates"):
                        continue  # intentional non-PHI directory tables
                    assert conn.execute(text(f"SELECT count(*) FROM pulseroute.{tbl}")).scalar() == 0
            finally:
                trans.rollback()
    finally:
        eng.dispose()


def test_append_only_tables_block_update_delete_truncate() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="platform_admin")
            for tbl in APPEND_ONLY_TABLES:
                for stmt in (
                    f"UPDATE pulseroute.{tbl} SET id = id WHERE false",
                    f"DELETE FROM pulseroute.{tbl} WHERE false",
                    f"TRUNCATE TABLE pulseroute.{tbl}",
                ):
                    with pytest.raises(DBAPIError):
                        with conn.begin_nested():
                            conn.execute(text(stmt))
            trans.rollback()
    finally:
        eng.dispose()


def test_readonly_role_views_only_and_no_writes() -> None:
    eng = _readonly_engine()
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT * FROM pulseroute.v_public_region_summary LIMIT 1"))
            conn.execute(text("SELECT * FROM pulseroute.v_public_hospital_readiness LIMIT 1"))
            for forbidden in ("users", "emergency_requests", "prescriptions", "audit_logs", "hospitals"):
                with pytest.raises(ProgrammingError):
                    with conn.begin_nested():
                        conn.execute(text(f"SELECT 1 FROM pulseroute.{forbidden} LIMIT 1"))
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(text("DELETE FROM pulseroute.v_public_region_summary WHERE false"))
    finally:
        eng.dispose()


def test_transaction_pooler_context_does_not_leak_on_commit_or_rollback() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            t1 = conn.begin()
            _set_tx_ctx(conn, user_id=str(uuid.uuid4()), role="platform_admin", rate_limit_op="server")
            assert conn.execute(text("SELECT pulseroute.is_platform_admin()")).scalar() is True
            t1.commit()

            t2 = conn.begin()
            conn.execute(text("SET LOCAL search_path = pulseroute, extensions"))
            assert conn.execute(text("SELECT pulseroute.current_user_id()")).scalar() is None
            assert conn.execute(text("SELECT pulseroute.current_role_name()")).scalar() == ""
            assert conn.execute(text("SELECT pulseroute.is_rate_limit_op()")).scalar() is False
            t2.rollback()
    finally:
        eng.dispose()


def test_downgrade_guard_detects_rows_under_force_rls() -> None:
    """Confirms transactional NO FORCE RLS check detects committed rows even under FORCE RLS."""
    mig_eng = create_engine(get_migration_database_url(), future=True, hide_parameters=True)
    app_eng = _runtime_engine()
    key = f"dg-guard-{uuid.uuid4()}"
    try:
        with app_eng.begin() as app_conn:
            _set_tx_ctx(app_conn, rate_limit_op="server")
            app_conn.execute(
                text(
                    "INSERT INTO pulseroute.rate_limit_buckets (bucket_key, window_start, hit_count, expires_at) "
                    "VALUES (:k, now(), 1, now() + interval '1 minute')"
                ),
                {"k": key},
            )
        with mig_eng.connect() as mig_conn:
            trans = mig_conn.begin()
            # While FORCE RLS is active, table owner without BYPASSRLS sees 0 rows
            hidden_count = mig_conn.execute(
                text("SELECT count(*) FROM pulseroute.rate_limit_buckets WHERE bucket_key = :k"),
                {"k": key},
            ).scalar()
            mig_conn.execute(text("ALTER TABLE pulseroute.rate_limit_buckets NO FORCE ROW LEVEL SECURITY"))
            visible_count = mig_conn.execute(
                text("SELECT count(*) FROM pulseroute.rate_limit_buckets WHERE bucket_key = :k"),
                {"k": key},
            ).scalar()
            trans.rollback()
            assert hidden_count == 0
            assert visible_count == 1
    finally:
        with app_eng.begin() as app_conn:
            _set_tx_ctx(app_conn, rate_limit_op="server")
            app_conn.execute(text("DELETE FROM pulseroute.rate_limit_buckets WHERE bucket_key = :k"), {"k": key})
        app_eng.dispose()
        mig_eng.dispose()


def test_consent_withdrawal_appends_new_event() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)
            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")
            conn.execute(
                text(
                    "INSERT INTO pulseroute.consent_records (id, user_id, purpose, scope, policy_version, event_type) "
                    "VALUES (:id, :uid, 'whatsapp_alerts', ARRAY['emergency_alerts'], 'v1', 'granted')"
                ),
                {"id": str(uuid.uuid4()), "uid": ids["p1"]},
            )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.consent_records (id, user_id, purpose, scope, policy_version, event_type) "
                    "VALUES (:id, :uid, 'whatsapp_alerts', ARRAY['emergency_alerts'], 'v1', 'withdrawn')"
                ),
                {"id": str(uuid.uuid4()), "uid": ids["p1"]},
            )
            events = conn.execute(
                text("SELECT event_type FROM pulseroute.consent_records WHERE user_id = :uid ORDER BY created_at"),
                {"uid": ids["p1"]},
            ).scalars().all()
            assert events == ["granted", "withdrawn"]
            # Cannot overwrite historical consent
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    conn.execute(
                        text("UPDATE pulseroute.consent_records SET event_type = 'granted' WHERE user_id = :uid"),
                        {"uid": ids["p1"]},
                    )
            trans.rollback()
    finally:
        eng.dispose()


def test_runtime_ddl_role_escalation_and_supabase_client_roles_blocked() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            for stmt in (
                "CREATE TABLE pulseroute._should_fail_ddl (id int)",
                "SET ROLE pr_migrator",
            ):
                with pytest.raises(DBAPIError):
                    with conn.begin_nested():
                        conn.execute(text(stmt))
            trans.rollback()
    finally:
        eng.dispose()

    mig_eng = create_engine(get_migration_database_url(), future=True, hide_parameters=True)
    try:
        with mig_eng.connect() as conn:
            for r in ("anon", "authenticated", "service_role"):
                u, cr = conn.execute(
                    text("SELECT has_schema_privilege(:r, 'pulseroute', 'USAGE'), has_schema_privilege(:r, 'pulseroute', 'CREATE')"),
                    {"r": r},
                ).one()
                assert (u, cr) == (False, False)
    finally:
        mig_eng.dispose()


def test_integrity_constraints_idempotency_and_postgis() -> None:
    eng = _runtime_engine()
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            ids = _seed_base_fixture(conn)
            _set_tx_ctx(conn, user_id=ids["admin"], role="platform_admin")

            # Capacity bounds check: available_beds > total_beds rejected
            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "UPDATE pulseroute.hospitals SET total_beds = 10, available_beds = 15 WHERE id = :hid"
                        ),
                        {"hid": ids["h1"]},
                    )

            # Negative monetary value rejected
            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    conn.execute(
                        text("UPDATE pulseroute.staff_profiles SET consultation_fee_inr = -50.00 WHERE id = :sid"),
                        {"sid": ids["sp1"]},
                    )

            # Duplicate email rejected (case-insensitive CITEXT!)
            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    conn.execute(
                        text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'Dup', true)"),
                        {"id": str(uuid.uuid4()), "em": f"{ids['p1'].upper()}@EXAMPLE.TEST"},
                    )

            # Foreign key violation rejected
            with pytest.raises(IntegrityError):
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.staff_profiles (id, hospital_id, full_name, is_simulated) "
                            "VALUES (:id, :hid, 'Orphan', true)"
                        ),
                        {"id": str(uuid.uuid4()), "hid": str(uuid.uuid4())},
                    )

            # Scoped idempotency key uniqueness enforced on emergency_requests
            _set_tx_ctx(conn, user_id=ids["p1"], role="patient")
            idem = f"idem-{uuid.uuid4()}"
            for idx in (1, 2):
                def _ins():
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.emergency_requests "
                            "(id, display_code, idempotency_key, region_id, patient_id, patient_name_snapshot, "
                            "contact_phone_enc, location_label, pickup_location, category, situation_summary, "
                            "transport_mode, status, is_simulated) "
                            "VALUES (:id, :dc, :ik, :rid, :pid, 'P1', E'\\\\x00', 'Hyd', "
                            "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, 'cardiac', 'Idem', "
                            "'ambulance', 'submitted', true)"
                        ),
                        {"id": str(uuid.uuid4()), "dc": f"REQ-ID-{uuid.uuid4().hex[:8]}", "ik": idem, "rid": ids["reg"], "pid": ids["p1"]},
                    )
                if idx == 1:
                    _ins()
                else:
                    with pytest.raises(IntegrityError):
                        with conn.begin_nested():
                            _ins()

            # PostGIS distance check (Banjara Hills -> Secunderabad, ~5-9 km great-circle)
            dist_km = conn.execute(
                text(
                    "SELECT ST_Distance("
                    "ST_SetSRID(ST_MakePoint(78.4346, 17.4156), 4326)::geography, "
                    "ST_SetSRID(ST_MakePoint(78.4983, 17.4399), 4326)::geography) / 1000.0"
                )
            ).scalar()
            assert 5.0 <= float(dist_km) <= 9.0
            trans.rollback()
    finally:
        eng.dispose()


def test_concurrent_appointment_slot_unique_guard() -> None:
    """Two concurrent patient bookings for the same slot_id: exactly 1 succeeds, 1 hits IntegrityError."""
    import threading
    from datetime import datetime, timedelta, timezone
    from _live_db_guard import verify_connected_dev_database

    ids = {k: str(uuid.uuid4()) for k in ("reg", "h1", "admin", "doc", "sp", "p1", "p2", "slot")}
    slot_start = datetime.now(timezone.utc) + timedelta(days=3)
    slot_end = slot_start + timedelta(minutes=30)
    barrier = threading.Barrier(2)

    rt_eng = _runtime_engine()
    mig_eng = create_engine(get_migration_database_url(), future=True, hide_parameters=True)
    try:
        # Commit minimal synthetic fixture visible to both worker connections
        with rt_eng.connect() as conn:
            verify_connected_dev_database(conn, "pr_app_rw")
            _set_tx_ctx(conn, user_id=ids["admin"], role="platform_admin")
            conn.execute(
                text(
                    "INSERT INTO pulseroute.regions (id, code, name, state_code, center_point) "
                    "VALUES (:id, :code, 'ConcTest', 'IN-TG', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography)"
                ),
                {"id": ids["reg"], "code": f"TC-{ids['reg'][:8]}"},
            )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.hospitals (id, region_id, name, district, address, phone, tier, location, is_simulated) "
                    "VALUES (:id, :rid, 'Conc Hosp', 'Test', 'Addr', '000', 'Tertiary', "
                    "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
                ),
                {"id": ids["h1"], "rid": ids["reg"]},
            )
            for key in ("admin", "doc", "p1", "p2"):
                conn.execute(
                    text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'ConcSyn', true)"),
                    {"id": ids[key], "em": f"conc-{ids[key]}@example.test"},
                )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.staff_profiles (id, user_id, hospital_id, full_name, is_simulated) "
                    "VALUES (:id, :uid, :hid, 'Dr Conc', true)"
                ),
                {"id": ids["sp"], "uid": ids["doc"], "hid": ids["h1"]},
            )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.appointment_slots "
                    "(id, staff_id, hospital_id, slot_start_at, slot_end_at, consultation_mode, slot_status) "
                    "VALUES (:id, :sid, :hid, :st, :en, 'in_person', 'available')"
                ),
                {"id": ids["slot"], "sid": ids["sp"], "hid": ids["h1"], "st": slot_start, "en": slot_end},
            )
            conn.commit()

        def _book_as(patient_id: str) -> str:
            with rt_eng.connect() as wconn:
                wtrans = wconn.begin()
                try:
                    _set_tx_ctx(wconn, user_id=patient_id, role="patient")
                    barrier.wait(timeout=10)
                    wconn.execute(
                        text(
                            "INSERT INTO pulseroute.appointments "
                            "(id, slot_id, patient_id, staff_id, hospital_id, mode, status, is_simulated) "
                            "VALUES (:id, :slot, :pid, :sid, :hid, 'in_person', 'requested', true)"
                        ),
                        {"id": str(uuid.uuid4()), "slot": ids["slot"], "pid": patient_id, "sid": ids["sp"], "hid": ids["h1"]},
                    )
                    wtrans.commit()
                    return "ok"
                except IntegrityError:
                    wtrans.rollback()
                    return "conflict"
                except Exception:
                    wtrans.rollback()
                    raise

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_book_as, ids["p1"])
            f2 = pool.submit(_book_as, ids["p2"])
            results = sorted([f1.result(), f2.result()])
        assert results == ["conflict", "ok"], f"Expected exactly 1 win + 1 conflict, got {results}"
    finally:
        # Guaranteed cleanup of synthetic rows in FK-safe order (table owner under NO FORCE RLS)
        with mig_eng.connect() as cconn:
            ctrans = cconn.begin()
            try:
                cconn.execute(text("SET LOCAL search_path = pulseroute, extensions"))
                cconn.execute(text("ALTER TABLE pulseroute.appointments NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.appointment_slots NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.staff_profiles NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.users NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.hospitals NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.regions NO FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("DELETE FROM pulseroute.appointments WHERE slot_id = :slot"), {"slot": ids["slot"]})
                cconn.execute(text("DELETE FROM pulseroute.appointment_slots WHERE id = :slot"), {"slot": ids["slot"]})
                cconn.execute(text("DELETE FROM pulseroute.staff_profiles WHERE id = :sp"), {"sp": ids["sp"]})
                for key in ("admin", "doc", "p1", "p2"):
                    cconn.execute(text("DELETE FROM pulseroute.users WHERE id = :u"), {"u": ids[key]})
                cconn.execute(text("DELETE FROM pulseroute.hospitals WHERE id = :h"), {"h": ids["h1"]})
                cconn.execute(text("DELETE FROM pulseroute.regions WHERE id = :r"), {"r": ids["reg"]})
                cconn.execute(text("ALTER TABLE pulseroute.regions FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.hospitals FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.users FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.staff_profiles FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.appointment_slots FORCE ROW LEVEL SECURITY"))
                cconn.execute(text("ALTER TABLE pulseroute.appointments FORCE ROW LEVEL SECURITY"))
                ctrans.commit()
            except Exception:
                ctrans.rollback()
                raise
        rt_eng.dispose()
        mig_eng.dispose()
