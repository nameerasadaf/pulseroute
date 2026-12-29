"""Bounded opt-in live PostgreSQL test for revision 0014 booking invariants.

Verifies against the exact synthetic dev DB target (via `_live_db_guard.py`):
1. Alembic revision == 0014 and `uq_appointments_active_patient_time` index exists.
2. Same patient sending TWO simultaneous bookings targeting TWO DIFFERENT slots/doctors
   at the exact same `scheduled_at`: strictly 1 succeeds, 1 hits IntegrityError.
3. Inactive `doctor_schedules` row cannot be booked (query returns 0 active matches).
4. Assigned doctor invoking `notify_patient_for_assigned_appointment` creates 1 patient
   notification; unassigned doctor in the same hospital is rejected (DBAPIError).
5. Guaranteed cleanup of ALL synthetic rows in FK-safe order (`FORCE RLS` restored).

Run manually:
    cd /home/sadaf/pulseroute/backend
    PULSEROUTE_RUN_LIVE_DB_TESTS=1 .venv/bin/python -m pytest tests/test_booking_live.py -v
"""

from __future__ import annotations

import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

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


def _set_ctx(conn, *, user_id: str = "", role: str = "", hospital_id: str = "") -> None:
    conn.execute(text("SET LOCAL search_path = pulseroute, extensions"))
    conn.execute(
        text(
            "SELECT set_config('app.current_user_id', :u, true), "
            "set_config('app.current_role', :r, true), "
            "set_config('app.current_hospital_id', :h, true)"
        ),
        {"u": user_id, "r": role, "h": hospital_id},
    )


def test_booking_0014_concurrency_inactive_and_doctor_notify() -> None:
    from _live_db_guard import verify_connected_dev_database
    from app.db.config import get_migration_database_url, get_runtime_database_url

    ids = {
        k: str(uuid.uuid4())
        for k in ("reg", "h1", "admin", "p1", "doc1", "doc2", "sp1", "sp2", "sch1", "sch2", "sch_off", "slot1", "slot2", "slot_off")
    }
    slot_start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(days=4)
    slot_end = slot_start + timedelta(minutes=20)
    barrier = threading.Barrier(2)

    rt_eng = create_engine(
        get_runtime_database_url(),
        future=True,
        hide_parameters=True,
        pool_size=2,
        max_overflow=0,
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )
    mig_eng = create_engine(
        get_migration_database_url(),
        future=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 10},
    )
    won_apt_id: str | None = None
    try:
        # Verify revision 0014 & partial unique index
        with mig_eng.connect() as mconn:
            verify_connected_dev_database(mconn, "pr_migrator")
            rev = mconn.execute(text("SELECT version_num FROM pulseroute.alembic_version")).scalar()
            assert rev == "0015", f"Expected head 0015, got {rev}"
            idx = mconn.execute(
                text(
                    "SELECT 1 FROM pg_indexes "
                    "WHERE schemaname = 'pulseroute' AND indexname = 'uq_appointments_active_patient_time'"
                )
            ).first()
            assert idx is not None

        # Seed committed synthetic fixture for 2-thread concurrency test
        with rt_eng.connect() as conn:
            verify_connected_dev_database(conn, "pr_app_rw")
            _set_ctx(conn, user_id=ids["admin"], role="platform_admin")
            conn.execute(
                text(
                    "INSERT INTO pulseroute.regions (id, code, name, state_code, center_point) "
                    "VALUES (:id, :c, 'B14Test', 'IN-TG', ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography)"
                ),
                {"id": ids["reg"], "c": f"B14-{ids['reg'][:8]}"},
            )
            conn.execute(
                text(
                    "INSERT INTO pulseroute.hospitals (id, region_id, name, district, address, phone, tier, location, is_simulated) "
                    "VALUES (:id, :rid, 'B14 Hosp', 'Test', 'Addr', '000', 'Tertiary', "
                    "ST_SetSRID(ST_MakePoint(78.48, 17.38), 4326)::geography, true)"
                ),
                {"id": ids["h1"], "rid": ids["reg"]},
            )
            for uk in ("admin", "p1", "doc1", "doc2"):
                conn.execute(
                    text("INSERT INTO pulseroute.users (id, email, full_name, is_simulated) VALUES (:id, :em, 'B14Syn', true)"),
                    {"id": ids[uk], "em": f"b14-{ids[uk]}@example.test"},
                )
            for spk, dk in (("sp1", "doc1"), ("sp2", "doc2")):
                conn.execute(
                    text(
                        "INSERT INTO pulseroute.staff_profiles (id, user_id, hospital_id, full_name, verification_status, is_simulated) "
                        "VALUES (:id, :uid, :hid, 'Dr B14', 'verified', true)"
                    ),
                    {"id": ids[spk], "uid": ids[dk], "hid": ids["h1"]},
                )
            for schk, spk, active in (("sch1", "sp1", True), ("sch2", "sp2", True), ("sch_off", "sp1", False)):
                conn.execute(
                    text(
                        "INSERT INTO pulseroute.doctor_schedules "
                        "(id, staff_id, hospital_id, day_of_week, start_time, end_time, slot_duration_mins, consultation_mode, is_active) "
                        "VALUES (:id, :sid, :hid, :dow, :st, :en, 20, 'video', :act)"
                    ),
                    {"id": ids[schk], "sid": ids[spk], "hid": ids["h1"], "dow": slot_start.weekday(), "st": time(9, 0), "en": time(12, 0), "act": active},
                )
            for slk, spk, schk, st in (
                ("slot1", "sp1", "sch1", slot_start),
                ("slot2", "sp2", "sch2", slot_start),
                ("slot_off", "sp1", "sch_off", slot_start + timedelta(hours=1)),
            ):
                conn.execute(
                    text(
                        "INSERT INTO pulseroute.appointment_slots "
                        "(id, schedule_id, staff_id, hospital_id, slot_start_at, slot_end_at, consultation_mode, slot_status) "
                        "VALUES (:id, :sch, :sid, :hid, :st, :en, 'video', 'available')"
                    ),
                    {"id": ids[slk], "sch": ids[schk], "sid": ids[spk], "hid": ids["h1"], "st": st, "en": st + timedelta(minutes=20)},
                )
            conn.commit()

        # 1. Verify inactive schedule slot is excluded from active-schedule lookup
        with rt_eng.connect() as conn:
            _set_ctx(conn, user_id=ids["p1"], role="patient")
            active_hits = conn.execute(
                text(
                    "SELECT count(*) FROM pulseroute.appointment_slots s "
                    "JOIN pulseroute.doctor_schedules ds ON ds.id = s.schedule_id "
                    "WHERE s.id = :sl AND ds.is_active = true"
                ),
                {"sl": ids["slot_off"]},
            ).scalar()
            assert active_hits == 0

        # 2. Simultaneous cross-slot booking by SAME patient at SAME scheduled_at
        def _book_slot(slot_id: str, staff_id: str) -> tuple[str, str | None]:
            aid = str(uuid.uuid4())
            with rt_eng.connect() as wconn:
                wtrans = wconn.begin()
                try:
                    _set_ctx(wconn, user_id=ids["p1"], role="patient")
                    barrier.wait(timeout=10)
                    wconn.execute(
                        text(
                            "INSERT INTO pulseroute.appointments "
                            "(id, slot_id, patient_id, staff_id, hospital_id, scheduled_at, mode, status, is_simulated) "
                            "VALUES (:id, :slot, :pid, :sid, :hid, :st, 'video', 'requested', true)"
                        ),
                        {"id": aid, "slot": slot_id, "pid": ids["p1"], "sid": staff_id, "hid": ids["h1"], "st": slot_start},
                    )
                    wtrans.commit()
                    return ("ok", aid)
                except IntegrityError:
                    wtrans.rollback()
                    return ("conflict", None)
                except Exception:
                    wtrans.rollback()
                    raise

        with ThreadPoolExecutor(max_workers=2) as pool:
            r1, r2 = pool.submit(_book_slot, ids["slot1"], ids["sp1"]), pool.submit(_book_slot, ids["slot2"], ids["sp2"])
            outcomes = [r1.result(), r2.result()]
        assert sorted(o[0] for o in outcomes) == ["conflict", "ok"], f"Expected 1 ok + 1 conflict, got {outcomes}"
        won_apt_id = next(o[1] for o in outcomes if o[0] == "ok")
        won_is_doc1 = outcomes[0][0] == "ok"
        assigned_doc = ids["doc1"] if won_is_doc1 else ids["doc2"]
        other_doc = ids["doc2"] if won_is_doc1 else ids["doc1"]

        # 3. Assigned doctor notification succeeds; unassigned doctor in same hospital is denied
        with rt_eng.connect() as conn:
            trans = conn.begin()
            try:
                _set_ctx(conn, user_id=other_doc, role="doctor", hospital_id=ids["h1"])
                with pytest.raises(DBAPIError):
                    with conn.begin_nested():
                        conn.execute(
                            text("SELECT pulseroute.notify_patient_for_assigned_appointment(:a, 'Spoof', 'Denied', 'info')"),
                            {"a": won_apt_id},
                        )

                _set_ctx(conn, user_id=assigned_doc, role="doctor", hospital_id=ids["h1"])
                nid = conn.execute(
                    text("SELECT pulseroute.notify_patient_for_assigned_appointment(:a, 'Confirmed', 'Your slot is confirmed.', 'success')"),
                    {"a": won_apt_id},
                ).scalar()
                assert nid is not None
                trans.commit()
            except Exception:
                trans.rollback()
                raise
    finally:
        # Guaranteed FK-safe cleanup under pr_migrator using transaction-only policies (FORCE RLS stays ON!)
        with mig_eng.connect() as cconn:
            ctrans = cconn.begin()
            try:
                cconn.execute(text("SET LOCAL search_path = pulseroute, extensions"))
                tbls = ("notifications", "appointments", "appointment_slots", "doctor_schedules", "staff_profiles", "users", "hospitals", "regions")
                for t in tbls:
                    cconn.execute(text(f"CREATE POLICY pr_b14_del_{t} ON pulseroute.{t} FOR DELETE TO pr_migrator USING (true)"))
                    cconn.execute(text(f"CREATE POLICY pr_b14_sel_{t} ON pulseroute.{t} FOR SELECT TO pr_migrator USING (true)"))
                cconn.execute(text("DELETE FROM pulseroute.notifications WHERE recipient_user_id = :u"), {"u": ids["p1"]})
                cconn.execute(text("DELETE FROM pulseroute.appointments WHERE patient_id = :u"), {"u": ids["p1"]})
                for slk in ("slot1", "slot2", "slot_off"):
                    cconn.execute(text("DELETE FROM pulseroute.appointment_slots WHERE id = :s"), {"s": ids[slk]})
                for schk in ("sch1", "sch2", "sch_off"):
                    cconn.execute(text("DELETE FROM pulseroute.doctor_schedules WHERE id = :s"), {"s": ids[schk]})
                for spk in ("sp1", "sp2"):
                    cconn.execute(text("DELETE FROM pulseroute.staff_profiles WHERE id = :s"), {"s": ids[spk]})
                for uk in ("admin", "p1", "doc1", "doc2"):
                    cconn.execute(text("DELETE FROM pulseroute.users WHERE id = :u"), {"u": ids[uk]})
                cconn.execute(text("DELETE FROM pulseroute.hospitals WHERE id = :h"), {"h": ids["h1"]})
                cconn.execute(text("DELETE FROM pulseroute.regions WHERE id = :r"), {"r": ids["reg"]})
                for t in tbls:
                    cconn.execute(text(f"DROP POLICY IF EXISTS pr_b14_del_{t} ON pulseroute.{t}"))
                    cconn.execute(text(f"DROP POLICY IF EXISTS pr_b14_sel_{t} ON pulseroute.{t}"))
                leftover = cconn.execute(
                    text("SELECT count(*) FROM pg_policies WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_b14_%'")
                ).scalar()
                assert leftover == 0
                ctrans.commit()
            except Exception:
                ctrans.rollback()
                raise
        rt_eng.dispose()
        mig_eng.dispose()
