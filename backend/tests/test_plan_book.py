"""Tests for Plan & Book API: scheduled ambulance, doctor slot booking, double-booking lock, RBAC."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _client(tmp_path: Path) -> TestClient:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-plan-book-secret-at-least-32-chars"
    os.environ["COOKIE_SECURE"] = "false"
    store_copy = tmp_path / "store.json"
    shutil.copy(BACKEND_DIR / "data" / "store.json", store_copy)
    os.environ["STORE_PATH"] = str(store_copy)
    os.environ["SESSIONS_PATH"] = str(tmp_path / "sessions.json")
    os.environ["AUDIT_LOG_PATH"] = str(tmp_path / "audit.jsonl")

    import main as main_mod
    import security as sec_mod

    importlib.reload(sec_mod)
    importlib.reload(main_mod)
    main_mod.DATA_FILE = store_copy
    sec_mod.SESSIONS_FILE = tmp_path / "sessions.json"
    sec_mod.AUDIT_LOG_FILE = tmp_path / "audit.jsonl"
    return TestClient(main_mod.app)


def _register(client: TestClient, email: str, name: str = "Test Patient") -> dict[str, str]:
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": "SafePassword!123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _tomorrow() -> str:
    return (datetime.now(timezone.utc).date() + timedelta(days=2)).isoformat()


def test_scheduled_ambulance_estimate_lifecycle_and_isolation(tmp_path: Path) -> None:
    client = _client(tmp_path)
    p1 = _register(client, "amb-p1@example.test", "Patient One")
    p2 = _register(client, "amb-p2@example.test", "Patient Two")

    opts = client.get("/api/plan-book/ambulance/operators")
    assert opts.status_code == 200
    assert opts.json()["emergency_helpline"] == "112"
    assert len(opts.json()["tiers"]) == 4

    est = client.post("/api/plan-book/ambulance/estimate", json={
        "tier_id": "wheelchair",
        "pickup_lat": 17.4156,
        "pickup_lng": 78.4346,
        "dest_lat": 17.4399,
        "dest_lng": 78.4983,
        "journey_type": "return",
        "oxygen_required": False,
        "attendant_required": True,
    })
    assert est.status_code == 200
    body = est.json()
    assert body["estimate_only"] is True
    assert body["traffic_aware"] is False
    assert body["breakdown"]["total_estimate_inr"] > 0

    # Create with idempotency key
    tdate = _tomorrow()
    create_payload = {
        "pickup_label": "Banjara Hills Road 12",
        "destination_label": "Secunderabad Care Hospital",
        "scheduled_date": tdate,
        "scheduled_time": "10:30",
        "journey_type": "one_way",
        "tier_id": "patient_transport",
        "wheelchair_required": True,
        "idempotency_key": "sab-idem-1",
    }
    b1 = client.post("/api/plan-book/ambulance/bookings", json=create_payload, headers=p1)
    assert b1.status_code == 200
    bid = b1.json()["booking"]["id"]
    assert b1.json()["booking"]["status"] == "PENDING_PROVIDER_CONFIRMATION"
    assert b1.json()["booking"]["is_simulated"] is True

    # Replay returns identical booking
    b_dup = client.post("/api/plan-book/ambulance/bookings", json=create_payload, headers=p1)
    assert b_dup.status_code == 200
    assert b_dup.json()["booking"]["id"] == bid
    assert b_dup.json().get("idempotent_replay") is True

    # Cross-patient cannot cancel or see P1's booking
    assert client.post(f"/api/plan-book/ambulance/bookings/{bid}/cancel", json={}, headers=p2).status_code == 403
    assert client.get("/api/plan-book/ambulance/bookings", headers=p2).json()["bookings"] == []

    # Reschedule & cancel
    new_date = (datetime.now(timezone.utc).date() + timedelta(days=3)).isoformat()
    rs = client.post(f"/api/plan-book/ambulance/bookings/{bid}/reschedule", json={"scheduled_date": new_date, "scheduled_time": "14:00"}, headers=p1)
    assert rs.status_code == 200
    assert rs.json()["booking"]["scheduled_date"] == new_date

    cn = client.post(f"/api/plan-book/ambulance/bookings/{bid}/cancel", json={"reason": "Plan changed"}, headers=p1)
    assert cn.status_code == 200
    assert cn.json()["booking"]["status"] == "CANCELLED"
    # Cannot reschedule cancelled booking
    assert client.post(f"/api/plan-book/ambulance/bookings/{bid}/reschedule", json={"scheduled_date": new_date, "scheduled_time": "15:00"}, headers=p1).status_code == 409


def test_doctor_discovery_slot_double_booking_lock_and_rbac(tmp_path: Path) -> None:
    client = _client(tmp_path)
    p1 = _register(client, "doc-p1@example.test", "Patient One")
    p2 = _register(client, "doc-p2@example.test", "Patient Two")

    docs = client.get("/api/plan-book/doctors").json()["doctors"]
    assert len(docs) >= 1
    doc_id = docs[0]["id"]
    assert "user_id" not in docs[0]
    assert "registration_number" not in docs[0]

    tdate = _tomorrow()
    slots = client.get(f"/api/plan-book/doctors/{doc_id}/slots?date={tdate}&mode=in_person").json()["slots"]
    assert slots and slots[0]["available"] is True
    chosen_time = slots[0]["time"]

    # P1 books slot
    apt = client.post("/api/plan-book/appointments", json={
        "doctor_id": doc_id,
        "consultation_mode": "in_person",
        "scheduled_date": tdate,
        "slot_time": chosen_time,
        "reason": "Routine cardiac follow-up check",
        "idempotency_key": "apt-idem-1",
    }, headers=p1)
    assert apt.status_code == 200
    apt_id = apt.json()["appointment"]["id"]
    assert apt.json()["appointment"]["status"] == "PENDING_PROVIDER_CONFIRMATION"

    # P2 MUST get 409 Conflict on same doctor + date + slot!
    conflict = client.post("/api/plan-book/appointments", json={
        "doctor_id": doc_id,
        "consultation_mode": "in_person",
        "scheduled_date": tdate,
        "slot_time": chosen_time,
        "reason": "Trying to double book",
    }, headers=p2)
    assert conflict.status_code == 409

    # Slot now shows unavailable
    slots_after = client.get(f"/api/plan-book/doctors/{doc_id}/slots?date={tdate}&mode=in_person").json()["slots"]
    assert next(s for s in slots_after if s["time"] == chosen_time)["available"] is False

    # Patient CANNOT set provider-controlled CONFIRMED status or modify doctor availability
    assert client.patch(f"/api/plan-book/appointments/{apt_id}/status", json={"status": "CONFIRMED"}, headers=p1).status_code == 403
    assert client.post("/api/plan-book/doctor-availability", json={"doctor_id": doc_id, "slots": ["09:00", "10:00"]}, headers=p1).status_code == 403

    # Unified My Bookings returns P1's pending appointment and hides it from P2
    assert len(client.get("/api/plan-book/my-bookings", headers=p1).json()["pending"]) == 1
    assert len(client.get("/api/plan-book/my-bookings", headers=p2).json()["bookings"]) == 0

    # Cancelling frees the slot for P2!
    assert client.post(f"/api/plan-book/appointments/{apt_id}/cancel", json={"reason": "Cannot attend"}, headers=p1).status_code == 200
    rebook = client.post("/api/plan-book/appointments", json={
        "doctor_id": doc_id,
        "consultation_mode": "in_person",
        "scheduled_date": tdate,
        "slot_time": chosen_time,
        "reason": "Rebooking freed slot",
    }, headers=p2)
    assert rebook.status_code == 200


def test_video_slots_not_connected_and_migration_0014_guards(tmp_path: Path) -> None:
    client = _client(tmp_path)
    doc_id = client.get("/api/plan-book/doctors").json()["doctors"][0]["id"]
    tdate = _tomorrow()
    slots_res = client.get(f"/api/plan-book/doctors/{doc_id}/slots?date={tdate}&mode=video")
    assert slots_res.status_code == 200
    slots = slots_res.json()["slots"]
    assert slots and all(s["video_provider_connected"] is False and s["video_status"] == "not_connected" for s in slots)

    m14 = (BACKEND_DIR / "alembic" / "versions" / "0014_booking_overlap_and_doctor_notify.py").read_text(encoding="utf-8")
    assert 'revision = "0014"' in m14
    assert 'down_revision = "0013"' in m14
    assert "uq_appointments_active_patient_time" in m14
    assert "notify_patient_for_assigned_appointment" in m14
    assert "is_assigned_staff" in m14

    pb = (BACKEND_DIR / "app" / "repositories" / "postgres_booking.py").read_text(encoding="utf-8")
    assert "pg_advisory_xact_lock" in pb
    assert "ds.is_active" in pb
    assert "notify_patient_for_assigned_appointment" in pb
    assert '"video_status": "not_connected"' in pb
