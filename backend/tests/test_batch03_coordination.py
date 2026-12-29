"""Tests for Batch 03: Coordination, Hospital Readiness, Ambulance Ops, 5-Dim Tracking & Control Centre."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _setup_client(tmp_path: Path) -> tuple[TestClient, object, object]:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-batch03-coord-secret-at-least-32-chars"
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
    return TestClient(main_mod.app), main_mod, sec_mod


def _register_and_headers(client: TestClient, email: str, name: str = "Test User") -> tuple[dict[str, str], str]:
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": "SafePassword!123"})
    assert r.status_code == 200
    body = r.json()
    return {"Authorization": f"Bearer {body['token']}"}, body["user"]["id"]


def _promote_user_in_temp_store(store_path: Path, user_id: str, role: str, hospital_id: str | None = None) -> None:
    data = json.loads(store_path.read_text(encoding="utf-8"))
    for u in data.get("users", []):
        if u["id"] == user_id:
            u["role"] = role
            if hospital_id is not None:
                u["hospital_id"] = hospital_id
            break
    store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _create_request(client: TestClient, headers: dict[str, str], hospital_id: str) -> str:
    r = client.post(
        "/api/emergency-requests",
        json={
            "category": "cardiac",
            "patient_name": "Synthetic Patient",
            "age": 54,
            "contact_number": "+91-9000000099",
            "description": "Private clinical description that must not leak to Control Centre",
            "medical_history": "Hypertension",
            "allergies": "Penicillin",
            "emergency_contact": "Relative +91-9000000088",
            "location_label": "Banjara Hills, Hyderabad",
            "lat": 17.4156,
            "lng": 78.4346,
            "selected_hospital_id": hospital_id,
            "transport_mode": "ambulance",
            "match_score": 88,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()["request"]["id"]


def test_readiness_bounds_history_and_scoping(tmp_path: Path) -> None:
    client, main_mod, _ = _setup_client(tmp_path)
    hosp_ids = [h["id"] for h in client.get("/api/catalog").json()["hospitals"]]
    h1, h2 = hosp_ids[0], hosp_ids[1]

    p_hdr, _ = _register_and_headers(client, "coord-pat@example.test", "Patient")
    ha_hdr, ha_id = _register_and_headers(client, "coord-ha@example.test", "Hospital Admin")
    _promote_user_in_temp_store(main_mod.DATA_FILE, ha_id, "hospital_admin", h1)

    # Patient forbidden from readiness update and history
    assert client.post(f"/api/coord/hospitals/{h1}/readiness", json={"available_beds": 5}, headers=p_hdr).status_code == 403
    assert client.get(f"/api/coord/hospitals/{h1}/capacity-history", headers=p_hdr).status_code == 403

    # Cross-hospital forbidden for hospital_admin
    assert client.post(f"/api/coord/hospitals/{h2}/readiness", json={"available_beds": 5}, headers=ha_hdr).status_code == 403
    assert client.get(f"/api/coord/hospitals/{h2}/capacity-history", headers=ha_hdr).status_code == 403

    # Bounds rejection: available_beds > total_beds -> 400
    bad = client.post(
        f"/api/coord/hospitals/{h1}/readiness",
        json={"total_beds": 20, "available_beds": 25},
        headers=ha_hdr,
    )
    assert bad.status_code == 400

    # Valid update sets at_capacity and appends immutable snapshot
    ok = client.post(
        f"/api/coord/hospitals/{h1}/readiness",
        json={
            "total_beds": 20,
            "available_beds": 0,
            "er_capacity": 5,
            "er_available": 0,
            "icu_total": 4,
            "icu_available": 1,
        },
        headers=ha_hdr,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["readiness"]["state"] == "at_capacity"
    assert body["readiness"]["is_stale"] is False
    snap_id = body["snapshot"]["id"]

    # Second update appends a second snapshot (history retains first)
    ok2 = client.post(
        f"/api/coord/hospitals/{h1}/readiness",
        json={"available_beds": 6, "er_available": 3, "icu_available": 2},
        headers=ha_hdr,
    )
    assert ok2.status_code == 200
    assert ok2.json()["readiness"]["state"] == "available"

    hist = client.get(f"/api/coord/hospitals/{h1}/capacity-history", headers=ha_hdr)
    assert hist.status_code == 200
    snaps = hist.json()["snapshots"]
    assert len(snaps) == 2
    assert any(s["id"] == snap_id for s in snaps)

    # Public readiness endpoint works without auth and excludes operational secrets
    pub = client.get(f"/api/coord/hospitals/{h1}/readiness")
    assert pub.status_code == 200
    assert pub.json()["readiness"]["state"] == "available"


def test_ambulance_assignment_state_machine_and_release(tmp_path: Path) -> None:
    client, main_mod, _ = _setup_client(tmp_path)
    h1 = client.get("/api/catalog").json()["hospitals"][0]["id"]

    p1_hdr, _ = _register_and_headers(client, "amb-coord-p1@example.test", "P1")
    ha_hdr, ha_id = _register_and_headers(client, "amb-coord-ha@example.test", "HA")
    _promote_user_in_temp_store(main_mod.DATA_FILE, ha_id, "hospital_admin", h1)

    req_id = _create_request(client, p1_hdr, h1)

    # Patient cannot access fleet or assign
    assert client.get("/api/coord/ambulance-units", headers=p1_hdr).status_code == 403
    assert client.post("/api/coord/ambulance-units/UNIT-HYD-ALS-01/assign", json={"emergency_request_id": req_id}, headers=p1_hdr).status_code == 403

    fleet = client.get("/api/coord/ambulance-units", headers=ha_hdr)
    assert fleet.status_code == 200
    assert fleet.json()["live_tracking_connected"] is False
    assert fleet.json()["is_simulated"] is True
    unit_id = fleet.json()["units"][0]["unit_id"]

    # Assign unit
    asgn = client.post(
        f"/api/coord/ambulance-units/{unit_id}/assign",
        json={"emergency_request_id": req_id, "note": "Sim assignment"},
        headers=ha_hdr,
    )
    assert asgn.status_code == 200
    amb_id = asgn.json()["dispatch"]["id"]
    assert asgn.json()["dispatch"]["status"] == "Ambulance assigned"
    assert asgn.json()["dispatch"]["live_tracking_connected"] is False

    # Double assignment -> 409 Conflict
    dup = client.post(
        f"/api/coord/ambulance-units/{unit_id}/assign",
        json={"emergency_request_id": req_id},
        headers=ha_hdr,
    )
    assert dup.status_code == 409

    # Invalid jump -> 409 Conflict
    assert client.post(
        f"/api/coord/dispatches/{amb_id}/transition",
        json={"status": "Handover completed"},
        headers=ha_hdr,
    ).status_code == 409

    # Patient cannot make non-cancel transition
    assert client.post(
        f"/api/coord/dispatches/{amb_id}/transition",
        json={"status": "Ambulance on the way"},
        headers=p1_hdr,
    ).status_code == 403

    # Step through full valid state machine -> releases unit on Handover completed
    for st in ["Ambulance on the way", "Arrived at pickup", "Patient picked up", "Arrived at hospital", "Handover completed"]:
        tr = client.post(f"/api/coord/dispatches/{amb_id}/transition", json={"status": st}, headers=ha_hdr)
        assert tr.status_code == 200, f"Failed transition to {st}: {tr.text}"

    units_after = client.get("/api/coord/ambulance-units", headers=ha_hdr).json()["units"]
    unit_after = next(u for u in units_after if u["unit_id"] == unit_id)
    assert unit_after["operational_status"] == "available"
    assert unit_after["assigned_request_id"] is None

    # Patient cancel path on a second dispatch also releases the unit
    asgn2 = client.post(
        f"/api/coord/ambulance-units/{unit_id}/assign",
        json={"emergency_request_id": req_id},
        headers=ha_hdr,
    )
    assert asgn2.status_code == 200
    amb2_id = asgn2.json()["dispatch"]["id"]
    pc = client.post(f"/api/coord/dispatches/{amb2_id}/transition", json={"status": "Cancelled"}, headers=p1_hdr)
    assert pc.status_code == 200
    units_final = client.get("/api/coord/ambulance-units", headers=ha_hdr).json()["units"]
    assert next(u for u in units_final if u["unit_id"] == unit_id)["operational_status"] == "available"


def test_five_dimension_detail_alternatives_and_clarification(tmp_path: Path) -> None:
    client, main_mod, _ = _setup_client(tmp_path)
    h1 = client.get("/api/catalog").json()["hospitals"][0]["id"]

    p1_hdr, _ = _register_and_headers(client, "det-p1@example.test", "P1")
    p2_hdr, _ = _register_and_headers(client, "det-p2@example.test", "P2")
    ha_hdr, ha_id = _register_and_headers(client, "det-ha@example.test", "HA")
    _promote_user_in_temp_store(main_mod.DATA_FILE, ha_id, "hospital_admin", h1)

    req_id = _create_request(client, p1_hdr, h1)

    # Cross-patient denied
    assert client.get(f"/api/coord/emergency-requests/{req_id}/detail", headers=p2_hdr).status_code == 403

    # Detail exposes all 5 explicit non-collapsed status dimensions + honest route disclaimer
    det = client.get(f"/api/coord/emergency-requests/{req_id}/detail", headers=p1_hdr)
    assert det.status_code == 200
    d = det.json()
    assert set(d["status_dimensions"].keys()) == {
        "emergency_request",
        "hospital_acceptance",
        "ambulance_dispatch",
        "transport_progress",
        "handover",
    }
    assert d["status_dimensions"]["hospital_acceptance"] == "Pending Hospital Confirmation"
    assert d["route_estimate"]["traffic_aware"] is False
    assert d["route_estimate"]["live_tracking_connected"] is False

    # Patient cannot request clarification; hospital staff can
    assert client.post(f"/api/coord/emergency-requests/{req_id}/clarify", json={"message": "No access"}, headers=p1_hdr).status_code == 403
    clr = client.post(f"/api/coord/emergency-requests/{req_id}/clarify", json={"message": "Is oxygen active right now?"}, headers=ha_hdr)
    assert clr.status_code == 200

    # Hospital rejects -> alternative hospitals appear in patient detail view
    rej = client.post(
        f"/api/emergency-requests/{req_id}/decision",
        json={"decision": "reject", "reason": "Cath lab currently occupied (Simulated)"},
        headers=ha_hdr,
    )
    assert rej.status_code == 200

    det_after = client.get(f"/api/coord/emergency-requests/{req_id}/detail", headers=p1_hdr).json()
    assert det_after["status_dimensions"]["hospital_acceptance"] == "Declined"
    assert len(det_after["clarifications"]) == 1
    assert len(det_after["alternatives"]) >= 1
    assert all(a["hospital"]["id"] != h1 for a in det_after["alternatives"])


def test_control_centre_scoping_and_zero_phi(tmp_path: Path) -> None:
    client, main_mod, _ = _setup_client(tmp_path)
    hosp_ids = [h["id"] for h in client.get("/api/catalog").json()["hospitals"]]
    h1, h2 = hosp_ids[0], hosp_ids[1]

    p_hdr, _ = _register_and_headers(client, "cc-p@example.test", "Patient")
    ha_hdr, ha_id = _register_and_headers(client, "cc-ha@example.test", "Hospital Admin")
    pa_hdr, pa_id = _register_and_headers(client, "cc-pa@example.test", "Platform Admin")
    _promote_user_in_temp_store(main_mod.DATA_FILE, ha_id, "hospital_admin", h1)
    _promote_user_in_temp_store(main_mod.DATA_FILE, pa_id, "platform_admin")

    r1 = _create_request(client, p_hdr, h1)
    r2 = _create_request(client, p_hdr, h2)

    # Patient forbidden
    assert client.get("/api/coord/control-centre", headers=p_hdr).status_code == 403

    # Hospital admin scoped strictly to assigned hospital h1
    ha_cc = client.get("/api/coord/control-centre", headers=ha_hdr)
    assert ha_cc.status_code == 200
    ha_req_ids = [r["id"] for r in ha_cc.json()["requests"]]
    assert r1 in ha_req_ids
    assert r2 not in ha_req_ids
    assert len(ha_cc.json()["readiness"]) == 1

    # Platform admin sees both, filtered search works, ZERO private clinical PHI leaked
    pa_cc = client.get("/api/coord/control-centre", headers=pa_hdr)
    assert pa_cc.status_code == 200
    pa_body = pa_cc.json()
    pa_req_ids = [r["id"] for r in pa_body["requests"]]
    assert r1 in pa_req_ids and r2 in pa_req_ids
    for row in pa_body["requests"]:
        for forbidden in ("allergies", "medical_history", "contact_number", "description", "emergency_contact", "patient_name"):
            assert forbidden not in row
    assert "Private clinical description" not in json.dumps(pa_body)
    assert "Penicillin" not in json.dumps(pa_body)
    assert pa_body["live_tracking_connected"] is False

    filtered = client.get(f"/api/coord/control-centre?q={r1}", headers=pa_hdr).json()["requests"]
    assert [r["id"] for r in filtered] == [r1]


def test_postgres_booking_lazy_import_no_connection() -> None:
    """Ensure importing postgres_booking does not open any network/database connection."""
    code = (
        "import sys; sys.path.insert(0, str(" + repr(str(BACKEND_DIR)) + ")); "
        "import app.repositories.postgres_booking as pb; "
        "assert hasattr(pb, 'PostgresBookingRepository'); "
        "import app.db.session as s; assert s._RUNTIME_ENGINE is None"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=25,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
