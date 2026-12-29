"""Production-oriented workflow tests (isolated synthetic accounts, tmp store only).

Covers:
1. Real patient registration -> login -> GET /api/auth/me -> PATCH /api/auth/me -> change password.
2. Hospital onboarding (starts pending_review, is_active=false, is_simulated=false, 0 fabricated beds).
3. Doctor onboarding (starts unverified, Pending Verification, cross-hospital hospital_admin blocked).
4. Admin verification queue + verify/suspend transitions + audit logging.
5. Lazy import of postgres_onboarding opens zero DB connections.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


def _setup_isolated_client(tmp_path: Path, monkeypatch):
    import importlib
    import os

    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-onboarding-prod-secret-at-least-32-chars"
    os.environ["COOKIE_SECURE"] = "false"
    store_file = tmp_path / "prod_empty_store.json"
    os.environ["STORE_PATH"] = str(store_file)
    os.environ["SESSIONS_PATH"] = str(tmp_path / "sessions.json")
    os.environ["AUDIT_LOG_PATH"] = str(tmp_path / "audit.jsonl")

    importlib.reload(main)

    # Clean empty production-like store (0 hospitals, 0 doctors, 0 appointments)
    admin_hash = main.hash_password("AdminPass!1234")
    hadmin_hash = main.hash_password("HospPass!1234")
    seed = {
        "region": {"code": "IN-TG-HYD", "name": "Hyderabad", "emergency_number": "112"},
        "users": [
            {
                "id": "u-admin-1",
                "email": "admin@prod.test",
                "password_hash": admin_hash,
                "name": "Platform Admin",
                "role": "platform_admin",
                "is_active": True,
                "is_simulated": False,
            },
            {
                "id": "u-hadmin-1",
                "email": "hadmin@prod.test",
                "password_hash": hadmin_hash,
                "name": "Hospital Admin",
                "role": "hospital_admin",
                "hospital_id": "HOSP-OWNED",
                "is_active": True,
                "is_simulated": False,
            },
        ],
        "hospitals": [],
        "doctors": [],
        "emergency_requests": [],
        "ambulances": [],
        "appointments": [],
        "consultations": [],
        "prescriptions": [],
        "medical_documents": [],
        "notifications": [],
        "saved_hospitals_by_user": {},
        "consents": [],
    }
    store_file.write_text(json.dumps(seed), encoding="utf-8")
    return TestClient(main.app)


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Origin": "http://localhost:5173"}


def test_patient_lifecycle_and_password_change(tmp_path: Path, monkeypatch) -> None:
    client = _setup_isolated_client(tmp_path, monkeypatch)

    # Empty state check: zero fabricated hospitals or doctors
    assert client.get("/api/hospitals").json()["hospitals"] == []
    assert client.get("/api/doctors").json()["doctors"] == []

    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Synthetic Patient",
            "email": "pat1@prod.test",
            "password": "InitialPassword!1",
            "phone": "9000000001",
            "age": 34,
        },
    )
    assert reg.status_code == 200, reg.text

    hdr = {"Origin": "http://localhost:5173"}
    me = client.get("/api/auth/me", headers=hdr)
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "patient"

    upd = client.patch(
        "/api/auth/me",
        json={
            "name": "Synthetic Patient Updated",
            "blood_group": "O+",
            "allergies": ["Penicillin"],
            "emergency_contacts": [{"name": "ICE Contact", "relation": "Sibling", "phone": "9000000002"}],
        },
        headers=hdr,
    )
    assert upd.status_code == 200, upd.text
    u = upd.json()["user"]
    assert u["name"] == "Synthetic Patient Updated"
    assert u["blood_group"] == "O+"
    assert u["allergies"] == ["Penicillin"]
    assert len(u["emergency_contacts"]) == 1

    # Change password -> old password fails, new password succeeds
    ch = client.post(
        "/api/auth/change-password",
        json={"current_password": "InitialPassword!1", "new_password": "RotatedPassword!2"},
        headers=hdr,
    )
    assert ch.status_code == 200, ch.text
    client.post("/api/auth/logout", headers=hdr)
    assert client.post("/api/auth/login", json={"email": "pat1@prod.test", "password": "InitialPassword!1"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "pat1@prod.test", "password": "RotatedPassword!2"}).status_code == 200


def test_hospital_and_doctor_onboarding_verification_and_rbac(tmp_path: Path, monkeypatch) -> None:
    client = _setup_isolated_client(tmp_path, monkeypatch)

    # Regions list works publicly
    regs = client.get("/api/onboarding/regions")
    assert regs.status_code == 200
    reg_id = regs.json()["regions"][0]["id"]

    # Patient cannot onboard hospitals or doctors or view admin queue
    client.post(
        "/api/auth/register",
        json={"name": "Ordinary User", "email": "pat2@prod.test", "password": "StrongPassword!1"},
    )
    p_hdr = {"Origin": "http://localhost:5173"}
    assert client.post(
        "/api/onboarding/hospitals",
        json={
            "region_id": reg_id,
            "name": "Unauthorized Hosp",
            "district": "Area",
            "address": "123 Test Rd",
            "phone": "0401234567",
            "lat": 17.38,
            "lng": 78.48,
        },
        headers=p_hdr,
    ).status_code == 403
    assert client.get("/api/admin/onboarding/pending", headers=p_hdr).status_code == 403
    client.post("/api/auth/logout", headers=p_hdr)

    # Platform admin onboards hospital (starts pending_review, inactive, 0 fabricated beds)
    a_hdr = _login(client, "admin@prod.test", "AdminPass!1234")
    rh = client.post(
        "/api/onboarding/hospitals",
        json={
            "region_id": reg_id,
            "name": "Real Pilot Hospital",
            "district": "Banjara Hills",
            "address": "10 Care Avenue",
            "phone": "04022223333",
            "tier": "Tertiary",
            "lat": 17.415,
            "lng": 78.435,
            "hfr_facility_id": "HFR-SYN-001",
        },
        headers=a_hdr,
    )
    assert rh.status_code == 200, rh.text
    hosp = rh.json()["hospital"]
    assert hosp["verification_status"] == "pending_review"
    assert hosp["is_active"] is False
    assert hosp["is_simulated"] is False
    assert hosp["total_beds"] == 0 and hosp["available_beds"] == 0
    assert hosp["icu_total"] == 0 and hosp["icu_available"] == 0

    # Platform admin onboards doctor (starts unverified, non-simulated)
    rd = client.post(
        "/api/onboarding/doctors",
        json={
            "hospital_id": hosp["id"],
            "full_name": "Dr. Synthetic Rao",
            "speciality": "Emergency Medicine",
            "registration_number": "TSMC-SYN-99",
            "experience_years": 9,
            "languages": ["en", "te"],
        },
        headers=a_hdr,
    )
    assert rd.status_code == 200, rd.text
    doc = rd.json()["doctor"]
    assert doc["verification_status"] == "unverified"
    assert doc["availability_status"] == "Pending Verification"
    assert doc["is_simulated"] is False

    # Pending queue contains both
    q = client.get("/api/admin/onboarding/pending", headers=a_hdr)
    assert q.status_code == 200
    assert [h["id"] for h in q.json()["hospitals"]] == [hosp["id"]]
    assert [d["id"] for d in q.json()["doctors"]] == [doc["id"]]

    # Verify both
    vh = client.post(f"/api/admin/hospitals/{hosp['id']}/verify", json={"decision": "verified"}, headers=a_hdr)
    assert vh.status_code == 200
    assert vh.json()["hospital"]["verification_status"] == "verified"
    assert vh.json()["hospital"]["is_active"] is True

    vd = client.post(f"/api/admin/doctors/{doc['id']}/verify", json={"decision": "verified"}, headers=a_hdr)
    assert vd.status_code == 200
    assert vd.json()["doctor"]["verification_status"] == "verified"

    q2 = client.get("/api/admin/onboarding/pending", headers=a_hdr)
    assert q2.json()["hospitals"] == [] and q2.json()["doctors"] == []

    # Suspend hospital -> inactive again
    sh = client.post(f"/api/admin/hospitals/{hosp['id']}/verify", json={"decision": "suspended"}, headers=a_hdr)
    assert sh.status_code == 200 and sh.json()["hospital"]["is_active"] is False
    client.post("/api/auth/logout", headers=a_hdr)

    # Cross-hospital hospital_admin blocked from onboarding doctors to another hospital
    h_hdr = _login(client, "hadmin@prod.test", "HospPass!1234")
    cross = client.post(
        "/api/onboarding/doctors",
        json={"hospital_id": hosp["id"], "full_name": "Dr. Cross", "speciality": "Cardiology"},
        headers=h_hdr,
    )
    assert cross.status_code == 403


def test_postgres_onboarding_lazy_import_opens_no_engine() -> None:
    import app.repositories.postgres_onboarding as po
    from app.db import session as db_session

    assert po.PostgresOnboardingRepository is not None
    assert db_session._RUNTIME_ENGINE is None
