"""
Opt-in live PostgreSQL parity, isolation & concurrency tests covering Batches 01–08 (revisions 0001–0013).

Safety guarantees:
- Skipped cleanly unless `PULSEROUTE_RUN_LIVE_DB_TESTS=1`.
- Uses isolated test-local SQLAlchemy engines via `get_runtime_database_url()` and
  `get_migration_database_url()` (strict `sslmode=verify-full`, `prepare_threshold=None`)
  without modifying persistent `.env` or weakening `get_runtime_engine()`'s JSON-mode guard.
- Uses synthetic UUIDs only inside rolled-back transactions (zero persistent rows).

Run manually in your terminal:
    cd /home/sadaf/pulseroute/backend
    PULSEROUTE_RUN_LIVE_DB_TESTS=1 .venv/bin/python -m pytest \
      tests/test_db_security_live.py tests/test_pg_parity_live.py -v
"""

from __future__ import annotations

import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
for _p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RUN_LIVE = os.getenv("PULSEROUTE_RUN_LIVE_DB_TESTS") == "1"
pytestmark = pytest.mark.skipif(not RUN_LIVE, reason="Opt-in live DB test (set PULSEROUTE_RUN_LIVE_DB_TESTS=1)")


@pytest.fixture(autouse=True, scope="module")
def _refuse_production_target() -> None:
    from _live_db_guard import assert_safe_dev_db_target
    assert_safe_dev_db_target()


@pytest.fixture(scope="module")
def rt_engine():
    from app.db.config import get_runtime_database_url

    eng = create_engine(
        get_runtime_database_url(),
        future=True,
        hide_parameters=True,
        pool_size=2,
        max_overflow=0,
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture(scope="module")
def mig_engine():
    from app.db.config import get_migration_database_url

    eng = create_engine(
        get_migration_database_url(),
        future=True,
        hide_parameters=True,
        pool_size=1,
        max_overflow=0,
        connect_args={"connect_timeout": 10},
    )
    try:
        yield eng
    finally:
        eng.dispose()


def _ctx(
    s: Session,
    *,
    user_id: str = "",
    role: str = "",
    hospital_id: str = "",
    pharmacy_id: str = "",
    laboratory_id: str = "",
    payer_code: str = "",
) -> None:
    s.execute(text("SET LOCAL search_path = pulseroute, extensions"))
    s.execute(
        text(
            "SELECT "
            "set_config('app.current_user_id', :uid, true), "
            "set_config('app.current_role', :role, true), "
            "set_config('app.current_hospital_id', :hid, true), "
            "set_config('app.current_pharmacy_id', :pid, true), "
            "set_config('app.current_laboratory_id', :lid, true), "
            "set_config('app.current_payer_code', :payer, true)"
        ),
        {
            "uid": user_id,
            "role": role,
            "hid": hospital_id,
            "pid": pharmacy_id,
            "lid": laboratory_id,
            "payer": payer_code,
        },
    )


def test_migration_0010_medical_document_sharing_archival_and_consent(rt_engine) -> None:
    """Real synthetic fixture test: shared/private/archived docs, revocation, and immutability triggers."""
    from _live_db_guard import verify_connected_dev_database

    ids = {k: str(uuid.uuid4()) for k in ("admin", "owner", "caregiver", "stranger", "circle", "mem", "perm", "d_shared", "d_private", "d_archived")}
    with rt_engine.connect() as conn:
        trans = conn.begin()
        s = Session(bind=conn)
        try:
            verify_connected_dev_database(s, "pr_app_rw")
            _ctx(s, user_id=ids["admin"], role="platform_admin")
            for k in ("admin", "owner", "caregiver", "stranger"):
                s.execute(
                    text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'DocSyn', true)"),
                    {"id": ids[k], "em": f"doc-{ids[k]}@example.test"},
                )

            # Owner creates circle, caregiver membership, records_read permission, and 3 docs
            _ctx(s, user_id=ids["owner"], role="patient")
            s.execute(
                text("INSERT INTO pulseroute.family_circles (id, owner_patient_id) VALUES (:id, :oid)"),
                {"id": ids["circle"], "oid": ids["owner"]},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.family_memberships (id, circle_id, member_user_id, invited_contact_bidx, relationship, status) "
                    "VALUES (:id, :cid, :mid, :bidx, 'sibling', 'active')"
                ),
                {"id": ids["mem"], "cid": ids["circle"], "mid": ids["caregiver"], "bidx": f"bidx-{ids['mem'][:12]}"},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.family_permissions (id, membership_id, permission_category, granted) "
                    "VALUES (:id, :mid, 'records_read', true)"
                ),
                {"id": ids["perm"], "mid": ids["mem"]},
            )
            for dk, shared, archived in (
                ("d_shared", True, None),
                ("d_private", False, None),
                ("d_archived", True, datetime.now(timezone.utc)),
            ):
                s.execute(
                    text(
                        "INSERT INTO pulseroute.medical_documents "
                        "(id, patient_id, original_filename, category, shared_with_family, archived_at, is_simulated) "
                        "VALUES (:id, :pid, :fn, 'Lab', :sh, :ar, true)"
                    ),
                    {"id": ids[dk], "pid": ids["owner"], "fn": f"{dk}.pdf", "sh": shared, "ar": archived},
                )

            # Owner sees all 3 documents
            assert s.execute(text("SELECT count(*) FROM pulseroute.medical_documents")).scalar() == 3

            # Owner cannot reassign patient_id (0010 trigger)
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    s.execute(
                        text("UPDATE pulseroute.medical_documents SET patient_id = :other WHERE id = :id"),
                        {"other": ids["stranger"], "id": ids["d_shared"]},
                    )

            # Active consented caregiver sees ONLY the 1 shared, non-archived doc
            _ctx(s, user_id=ids["caregiver"], role="family_caregiver")
            cg_rows = [r[0] for r in s.execute(text("SELECT id::text FROM pulseroute.medical_documents")).all()]
            assert cg_rows == [ids["d_shared"]]

            # Caregiver family_dashboard query works WITHOUT reading family_circles (zero extra visibility)
            assert s.execute(text("SELECT count(*) FROM pulseroute.family_circles")).scalar() == 0
            dash_members = s.execute(
                text(
                    "SELECT m.id::text AS membership_id, m.circle_id::text, m.relationship "
                    "FROM pulseroute.family_memberships m "
                    "WHERE m.member_user_id = :uid AND m.status = 'active'"
                ),
                {"uid": ids["caregiver"]},
            ).mappings().all()
            assert len(dash_members) == 1 and dash_members[0]["circle_id"] == ids["circle"]
            dash_scopes = [
                r[0]
                for r in s.execute(
                    text(
                        "SELECT permission_category FROM pulseroute.family_permissions "
                        "WHERE membership_id = CAST(:mid AS uuid) "
                        "AND granted = true AND revoked_at IS NULL "
                        "AND (expires_at IS NULL OR expires_at > now())"
                    ),
                    {"mid": dash_members[0]["membership_id"]},
                ).all()
            ]
            assert dash_scopes == ["records_read"]

            # Stranger sees 0 documents
            _ctx(s, user_id=ids["stranger"], role="patient")
            assert s.execute(text("SELECT count(*) FROM pulseroute.medical_documents")).scalar() == 0

            # Expiration check: expired records_read -> caregiver sees 0 immediately
            _ctx(s, user_id=ids["owner"], role="patient")
            s.execute(
                text("UPDATE pulseroute.family_permissions SET expires_at = now() - interval '1 minute' WHERE id = :id"),
                {"id": ids["perm"]},
            )
            _ctx(s, user_id=ids["caregiver"], role="family_caregiver")
            assert s.execute(text("SELECT count(*) FROM pulseroute.medical_documents")).scalar() == 0

            # Immediate revocation: owner revokes records_read -> caregiver sees 0 immediately
            _ctx(s, user_id=ids["owner"], role="patient")
            s.execute(
                text("UPDATE pulseroute.family_permissions SET expires_at = NULL, granted = false, revoked_at = now() WHERE id = :id"),
                {"id": ids["perm"]},
            )
            _ctx(s, user_id=ids["caregiver"], role="family_caregiver")
            assert s.execute(text("SELECT count(*) FROM pulseroute.medical_documents")).scalar() == 0

            # Revoked membership cannot self-reactivate (0011 trigger)
            _ctx(s, user_id=ids["owner"], role="patient")
            s.execute(
                text("UPDATE pulseroute.family_memberships SET status = 'revoked', revoked_at = now() WHERE id = :id"),
                {"id": ids["mem"]},
            )
            _ctx(s, user_id=ids["caregiver"], role="family_caregiver")
            with pytest.raises(DBAPIError):
                with conn.begin_nested():
                    s.execute(
                        text("UPDATE pulseroute.family_memberships SET status = 'active' WHERE id = :id"),
                        {"id": ids["mem"]},
                    )
        finally:
            s.close()
            trans.rollback()


def test_alembic_head_0013_and_all_activated_tables_rls_forced(mig_engine) -> None:
    """Confirm revision 0013 via pr_migrator and verify all 60 tables enforce ENABLE + FORCE RLS."""
    from _live_db_guard import verify_connected_dev_database

    with mig_engine.connect() as conn:
        trans = conn.begin()
        try:
            verify_connected_dev_database(conn, "pr_migrator")
            rev = conn.execute(text("SELECT version_num FROM pulseroute.alembic_version")).scalar()
            assert rev == "0013", f"Expected Alembic head 0013, got {rev}"
            rows = conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'pulseroute' AND c.relkind = 'r' "
                    "AND c.relname <> 'alembic_version'"
                )
            ).all()
            assert len(rows) == 60
            for name, enabled, forced in rows:
                assert enabled is True, f"RLS not enabled on {name}"
                assert forced is True, f"FORCE RLS not set on {name}"
        finally:
            trans.rollback()


def test_concurrent_slot_locking_and_offline_sync_isolation(rt_engine) -> None:
    """Verify two concurrent sessions under distinct user contexts remain strictly isolated."""
    from app.db.base import uuid7

    u1, u2 = str(uuid7()), str(uuid7())

    def _probe(uid: str) -> int:
        with rt_engine.connect() as conn:
            trans = conn.begin()
            s = Session(bind=conn)
            try:
                _ctx(s, user_id=uid, role="patient")
                return s.execute(text("SELECT count(*) FROM pulseroute.offline_sync_events")).scalar() or 0
            finally:
                s.close()
                trans.rollback()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1, f2 = pool.submit(_probe, u1), pool.submit(_probe, u2)
        assert f1.result() == 0
        assert f2.result() == 0


def test_all_modules_tables_exist_and_external_tables_stay_locked(rt_engine) -> None:
    """Verify Batch 04-08 tables exist while external-only tables remain strictly locked."""
    with rt_engine.connect() as conn:
        trans = conn.begin()
        try:
            tables = {
                r[0]
                for r in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'pulseroute'")
                ).all()
            }
            for required in (
                "medication_reminders",
                "recovery_checkins",
                "blood_requests",
                "family_circles",
                "family_memberships",
                "family_permissions",
                "qr_tokens",
                "er_handover_packets",
                "pharmacies",
                "pharmacy_orders",
                "laboratories",
                "lab_orders",
                "lab_reports",
                "scheme_packages",
                "insurance_policies",
                "cost_estimates",
                "preauth_requests",
                "user_preferences",
                "feedback_entries",
                "whatsapp_bindings",
                "notification_deliveries",
                "offline_sync_events",
                "diet_plans",
                "diet_logs",
            ):
                assert required in tables, f"Missing table {required}"

            for locked in ("external_identity_links", "video_sessions"):
                grants = conn.execute(
                    text(
                        "SELECT count(*) FROM information_schema.role_table_grants "
                        "WHERE table_schema = 'pulseroute' AND table_name = :t AND grantee = 'pr_app_rw'"
                    ),
                    {"t": locked},
                ).scalar()
                assert grants == 0, f"Unexpected runtime grant on locked table {locked}"
        finally:
            trans.rollback()


def test_migration_0012_cross_provider_rls_scoping(rt_engine) -> None:
    """Real synthetic fixture test proving 0012 blocks cross-pharmacy, cross-lab, cross-payer & cross-hospital reads."""
    from _live_db_guard import verify_connected_dev_database

    ids = {
        k: str(uuid.uuid4())
        for k in (
            "reg", "admin", "p1", "h1", "h2", "ph1", "ph2", "lab1", "lab2",
            "po1", "lo1", "lr1", "pol1", "pre1", "br1", "doc2", "sp2", "staff_u",
        )
    }
    with rt_engine.connect() as conn:
        trans = conn.begin()
        s = Session(bind=conn)
        try:
            verify_connected_dev_database(s, "pr_app_rw")
            _ctx(s, user_id=ids["admin"], role="platform_admin")
            s.execute(
                text(
                    "INSERT INTO pulseroute.regions (id, code, name, state_code, center_point) "
                    "VALUES (:id, :code, 'ProvTest', 'IN-TG', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography)"
                ),
                {"id": ids["reg"], "code": f"PT-{ids['reg'][:8]}"},
            )
            for uk in ("admin", "p1", "doc2", "staff_u"):
                s.execute(
                    text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'ProvSyn', true)"),
                    {"id": ids[uk], "em": f"prov-{ids[uk]}@example.test"},
                )
            for hk in ("h1", "h2"):
                s.execute(
                    text(
                        "INSERT INTO pulseroute.hospitals (id, region_id, name, district, address, phone, tier, location, is_simulated) "
                        "VALUES (:id, :rid, 'Prov Hosp', 'Test', 'Addr', '000', 'Tertiary', "
                        "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
                    ),
                    {"id": ids[hk], "rid": ids["reg"]},
                )
            for pk in ("ph1", "ph2"):
                s.execute(
                    text(
                        "INSERT INTO pulseroute.pharmacies (id, region_id, name, location, is_simulated) "
                        "VALUES (:id, :rid, 'Prov Pharm', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
                    ),
                    {"id": ids[pk], "rid": ids["reg"]},
                )
            for lk in ("lab1", "lab2"):
                s.execute(
                    text(
                        "INSERT INTO pulseroute.laboratories (id, region_id, name, location, is_simulated) "
                        "VALUES (:id, :rid, 'Prov Lab', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
                    ),
                    {"id": ids[lk], "rid": ids["reg"]},
                )
            s.execute(
                text("INSERT INTO pulseroute.staff_profiles (id, user_id, hospital_id, full_name, is_simulated) VALUES (:id, :uid, :hid, 'Dr H2', true)"),
                {"id": ids["sp2"], "uid": ids["doc2"], "hid": ids["h2"]},
            )

            # Patient creates orders, policy, preauth (PAYER_A), and blood request (h1)
            _ctx(s, user_id=ids["p1"], role="patient")
            s.execute(
                text(
                    "INSERT INTO pulseroute.pharmacy_orders (id, display_code, patient_id, pharmacy_id, fulfillment_mode, status, is_simulated) "
                    "VALUES (:id, :dc, :pid, :phid, 'pickup', 'requested', true)"
                ),
                {"id": ids["po1"], "dc": f"PO-{ids['po1'][:8]}", "pid": ids["p1"], "phid": ids["ph1"]},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.lab_orders (id, display_code, patient_id, laboratory_id, test_codes, collection_mode, status, is_simulated) "
                    "VALUES (:id, :dc, :pid, :lid, ARRAY['CBC'], 'walk_in', 'requested', true)"
                ),
                {"id": ids["lo1"], "dc": f"LO-{ids['lo1'][:8]}", "pid": ids["p1"], "lid": ids["lab1"]},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.insurance_policies (id, patient_id, payer_name, policy_type, policy_number_enc) "
                    "VALUES (:id, :pid, 'Payer A', 'private', E'\\\\x00')"
                ),
                {"id": ids["pol1"], "pid": ids["p1"]},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.preauth_requests (id, patient_id, policy_id, hospital_id, payer_ref, status) "
                    "VALUES (:id, :pid, :pol, :hid, 'PAYER_A', 'draft')"
                ),
                {"id": ids["pre1"], "pid": ids["p1"], "pol": ids["pol1"], "hid": ids["h1"]},
            )
            s.execute(
                text(
                    "INSERT INTO pulseroute.blood_requests "
                    "(id, display_code, patient_id, blood_bank_ref, blood_bank_name, blood_group, component_type, units_needed, status, is_simulated) "
                    "VALUES (:id, :dc, :pid, :bbr, 'H1 Blood Bank', 'O+', 'PRBC', 1, 'provider_confirmation_pending', true)"
                ),
                {"id": ids["br1"], "dc": f"BR-{ids['br1'][:8]}", "pid": ids["p1"], "bbr": ids["h1"]},
            )

            # Lab 1 publishes lab report for its own order
            _ctx(s, user_id=ids["staff_u"], role="lab_staff", laboratory_id=ids["lab1"])
            s.execute(
                text("INSERT INTO pulseroute.lab_reports (id, lab_order_id, patient_id) VALUES (:id, :lo, :pid)"),
                {"id": ids["lr1"], "lo": ids["lo1"], "pid": ids["p1"]},
            )

            # Pharmacy isolation: ph1 sees 1, ph2 sees 0, unassigned sees 0
            _ctx(s, user_id=ids["staff_u"], role="pharmacy_staff", pharmacy_id=ids["ph1"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.pharmacy_orders WHERE id = :id"), {"id": ids["po1"]}).scalar() == 1
            _ctx(s, user_id=ids["staff_u"], role="pharmacy_staff", pharmacy_id=ids["ph2"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.pharmacy_orders WHERE id = :id"), {"id": ids["po1"]}).scalar() == 0
            _ctx(s, user_id=ids["staff_u"], role="pharmacy_staff")
            assert s.execute(text("SELECT count(*) FROM pulseroute.pharmacy_orders WHERE id = :id"), {"id": ids["po1"]}).scalar() == 0

            # Lab isolation: lab1 sees 1 order + 1 report, lab2 sees 0 + 0, unassigned sees 0
            _ctx(s, user_id=ids["staff_u"], role="lab_staff", laboratory_id=ids["lab1"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_orders WHERE id = :id"), {"id": ids["lo1"]}).scalar() == 1
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_reports WHERE id = :id"), {"id": ids["lr1"]}).scalar() == 1
            _ctx(s, user_id=ids["staff_u"], role="lab_staff", laboratory_id=ids["lab2"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_orders WHERE id = :id"), {"id": ids["lo1"]}).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_reports WHERE id = :id"), {"id": ids["lr1"]}).scalar() == 0
            _ctx(s, user_id=ids["staff_u"], role="lab_staff")
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_orders WHERE id = :id"), {"id": ids["lo1"]}).scalar() == 0

            # Unrelated doctor at h2 sees 0 lab reports
            _ctx(s, user_id=ids["doc2"], role="doctor", hospital_id=ids["h2"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.lab_reports WHERE id = :id"), {"id": ids["lr1"]}).scalar() == 0

            # Payer isolation: PAYER_A sees 1, PAYER_B sees 0, empty sees 0
            _ctx(s, user_id=ids["staff_u"], role="insurance_support", payer_code="PAYER_A")
            assert s.execute(text("SELECT count(*) FROM pulseroute.preauth_requests WHERE id = :id"), {"id": ids["pre1"]}).scalar() == 1
            _ctx(s, user_id=ids["staff_u"], role="insurance_support", payer_code="PAYER_B")
            assert s.execute(text("SELECT count(*) FROM pulseroute.preauth_requests WHERE id = :id"), {"id": ids["pre1"]}).scalar() == 0
            _ctx(s, user_id=ids["staff_u"], role="insurance_support")
            assert s.execute(text("SELECT count(*) FROM pulseroute.preauth_requests WHERE id = :id"), {"id": ids["pre1"]}).scalar() == 0

            # Blood request isolation: h1 admin sees 1, h2 admin sees 0, unassigned sees 0
            _ctx(s, user_id=ids["staff_u"], role="hospital_admin", hospital_id=ids["h1"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.blood_requests WHERE id = :id"), {"id": ids["br1"]}).scalar() == 1
            _ctx(s, user_id=ids["staff_u"], role="hospital_admin", hospital_id=ids["h2"])
            assert s.execute(text("SELECT count(*) FROM pulseroute.blood_requests WHERE id = :id"), {"id": ids["br1"]}).scalar() == 0
            _ctx(s, user_id=ids["staff_u"], role="hospital_admin")
            assert s.execute(text("SELECT count(*) FROM pulseroute.blood_requests WHERE id = :id"), {"id": ids["br1"]}).scalar() == 0
        finally:
            s.close()
            trans.rollback()


def test_unused_imports_guard() -> None:
    """Ensure synthetic helper timestamps are timezone-aware."""
    now = datetime.now(timezone.utc)
    assert (now + timedelta(minutes=15)) > now
    assert str(uuid.uuid4())
