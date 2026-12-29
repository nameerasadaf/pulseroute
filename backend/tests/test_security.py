"""
Automated Security & Regression Tests for PULSEROUTE Backend (Stage 0.2 Checkpoint A).

Runs strictly against an isolated temporary COPY of `backend/data/store.json`.
The original `backend/data/store.json` is NEVER modified.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
ORIG_STORE = BACKEND_DIR / "data" / "store.json"

sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def env_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    store_copy = tmp_path / "store.json"
    sessions_copy = tmp_path / "sessions.json"
    audit_copy = tmp_path / "audit.jsonl"

    shutil.copy2(ORIG_STORE, store_copy)

    # Configure isolated environment BEFORE reloading security/main
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-csprng-secret-key-at-least-32-chars-long-9988")
    monkeypatch.setenv("STORE_PATH", str(store_copy))
    monkeypatch.setenv("SESSIONS_PATH", str(sessions_copy))
    monkeypatch.setenv("AUDIT_LOG_PATH", str(audit_copy))
    monkeypatch.setenv("ALLOW_DEMO_RESET", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("RATE_LIMIT_STORAGE_URI", "memory://")

    import security
    importlib.reload(security)

    # Migrate ONLY the temp copy using migrate_passwords helper
    from migrate_passwords import migrate_store_users
    raw = json.loads(store_copy.read_text(encoding="utf-8"))
    orig_user_count = len(raw["users"])
    migrate_store_users(raw)
    assert len(raw["users"]) == orig_user_count
    store_copy.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    import main
    importlib.reload(main)

    client = TestClient(main.app)
    yield client, main, security, store_copy, audit_copy


def _login(client: TestClient, email: str, password: str = "demo"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def test_public_endpoints_and_no_phi_leak(env_client):
    client, *_ = env_client
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    cat = client.get("/api/catalog")
    assert cat.status_code == 200
    body = cat.json()
    assert len(body["hospitals"]) == 8
    assert "users" not in body
    assert "emergency_requests" not in body
    assert "medical_documents" not in body
    assert "prescriptions" not in body

    # Matching check across specialized Hyderabad demo categories
    m = client.post("/api/match", json={"category": "cardiac", "lat": 17.4239, "lng": 78.4483})
    assert m.status_code == 200
    res = m.json()
    assert res["hospitals"][0]["id"] == "hosp-hyd-banjara-cardiac"
    assert res["bypassed_nearest"] is True
    assert all(not hosp["is_confirmed"] for hosp in res["hospitals"])


def test_security_headers_present(env_client):
    client, *_ = env_client
    r = client.get("/api/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in r.headers
    assert "Permissions-Policy" in r.headers
    assert r.headers.get("Cache-Control") == "no-store"


def test_unauthenticated_access_rejected(env_client):
    client, *_ = env_client
    protected = [
        ("GET", "/api/bootstrap"),
        ("GET", "/api/auth/me"),
        ("GET", "/api/emergency-requests"),
        ("GET", "/api/ambulances"),
        ("GET", "/api/consultations"),
        ("GET", "/api/records"),
        ("GET", "/api/notifications"),
        ("GET", "/api/consents"),
        ("GET", "/api/admin/overview"),
        ("GET", "/api/audit-logs"),
        ("PATCH", "/api/hospitals/hosp-hyd-banjara-cardiac"),
        ("POST", "/api/demo/reset"),
        ("POST", "/api/notifications/mark-read"),
    ]
    for method, path in protected:
        r = client.request(method, path, json={} if method in ("PATCH", "POST") else None)
        assert r.status_code == 401, f"Expected 401 for {method} {path}, got {r.status_code}"


def test_passwordless_and_invalid_login_rejected(env_client):
    client, *_ = env_client
    # Role-only passwordless login must fail
    r1 = client.post("/api/auth/login", json={"role": "platform_admin"})
    assert r1.status_code in (401, 422)

    # Missing password must fail
    r2 = client.post("/api/auth/login", json={"email": "patient@pulseroute.demo"})
    assert r2.status_code in (401, 422)

    # Empty password must fail
    r3 = client.post("/api/auth/login", json={"email": "patient@pulseroute.demo", "password": ""})
    assert r3.status_code in (401, 422)

    # Wrong password must fail
    r4 = client.post("/api/auth/login", json={"email": "patient@pulseroute.demo", "password": "wrong"})
    assert r4.status_code == 401


def test_patient_registration_least_privilege_and_duplicate(env_client):
    client, *_ = env_client
    r = client.post(
        "/api/auth/register",
        json={
            "name": "New Patient",
            "email": "newpatient@example.test",
            "password": "StrongPassword!123",
            "role": "platform_admin",  # Attempted privilege escalation must be ignored
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["role"] == "patient"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]
    assert "pr_session" in r.cookies

    # Duplicate email rejected
    r_dup = client.post(
        "/api/auth/register",
        json={"name": "Dup", "email": "newpatient@example.test", "password": "StrongPassword!123"},
    )
    assert r_dup.status_code == 409


def test_expired_tampered_and_revoked_sessions(env_client):
    client, _, security, *_ = env_client
    login_data = _login(client, "patient@pulseroute.demo")
    token = login_data["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Valid session works
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    # Tampered token rejected
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}tampered"}).status_code == 401

    # Expired JWT rejected
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": "user-patient-1",
            "role": "patient",
            "hospital_id": None,
            "iss": security.JWT_ISSUER,
            "aud": security.JWT_AUDIENCE,
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
            "jti": "expired-jti-test",
        },
        security.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Logout revokes session
    lo = client.post("/api/auth/logout", headers=headers)
    assert lo.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_role_spoofing_rejected(env_client):
    client, *_ = env_client
    pat = _login(client, "patient@pulseroute.demo")
    headers = {"Authorization": f"Bearer {pat['token']}"}

    # Query param spoofing MUST fail
    assert client.get("/api/admin/overview?role=platform_admin", headers=headers).status_code == 403
    assert client.get("/api/audit-logs?role=platform_admin", headers=headers).status_code == 403

    # Notifications ignore ?role=platform_admin
    notifs = client.get("/api/notifications?role=hospital_admin", headers=headers)
    assert notifs.status_code == 200
    assert all(n["recipient_role"] in ("patient", "all") for n in notifs.json()["notifications"])


def test_cross_patient_isolation_and_per_user_saved_hospitals(env_client):
    client, *_ = env_client
    pat_a = _login(client, "patient@pulseroute.demo")
    headers_a = {"Authorization": f"Bearer {pat_a['token']}"}

    # Register second patient
    pat_b = client.post(
        "/api/auth/register",
        json={"name": "Patient B", "email": "patientb@example.test", "password": "SafePassword#2026"},
    ).json()
    headers_b = {"Authorization": f"Bearer {pat_b['token']}"}

    # Patient A creates emergency request (collision-safe ID)
    created_resp = client.post(
        "/api/emergency-requests",
        headers=headers_a,
        json={
            "patient_name": "Aarav Menon",
            "age": 42,
            "contact_number": "+91 90000 11111",
            "location_label": "Punjagutta Circle, Hyderabad",
            "category": "cardiac",
            "description": "Chest pain test case",
            "selected_hospital_id": "hosp-hyd-banjara-cardiac",
            "transport_mode": "ambulance",
        },
    )
    assert created_resp.status_code == 200
    req_id = created_resp.json()["request"]["id"]
    assert req_id.startswith("REQ-2026-") and len(req_id) == len("REQ-2026-12345678")

    # Patient B CANNOT read Patient A's request
    assert client.get(f"/api/emergency-requests/{req_id}", headers=headers_b).status_code == 403
    list_b = client.get("/api/emergency-requests", headers=headers_b).json()["requests"]
    assert all(r["id"] != req_id for r in list_b)

    # Patient B has isolated saved hospitals
    saved_b = client.post("/api/saved-hospitals/toggle", headers=headers_b, json={"hospital_id": "hosp-hyd-malakpet-maternity"}).json()
    assert saved_b["saved_hospitals"] == ["hosp-hyd-malakpet-maternity"]
    boot_a = client.get("/api/bootstrap", headers=headers_a).json()
    assert "hosp-hyd-malakpet-maternity" not in boot_a["saved_hospitals"]

    # Patient A creates consent; Patient B cannot withdraw it
    consent = client.post(
        "/api/consents",
        headers=headers_a,
        json={"purpose": "emergency_care", "scope": ["allergies"], "language": "en", "granted": True},
    ).json()["consent"]
    assert client.post(f"/api/consents/{consent['id']}/withdraw", headers=headers_b).status_code == 403
    assert client.post(f"/api/consents/{consent['id']}/withdraw", headers=headers_a).status_code == 200


def test_cross_hospital_isolation_and_decision_rules(env_client):
    client, *_ = env_client
    hosp_admin = _login(client, "hospital@pulseroute.demo")  # Assigned to hosp-hyd-banjara-cardiac
    headers_h = {"Authorization": f"Bearer {hosp_admin['token']}"}

    # Can update own hospital (hosp-hyd-banjara-cardiac)
    ok_patch = client.patch("/api/hospitals/hosp-hyd-banjara-cardiac", headers=headers_h, json={"available_beds": 20})
    assert ok_patch.status_code == 200

    # CANNOT update another hospital (hosp-hyd-secbad-trauma)
    deny_patch = client.patch("/api/hospitals/hosp-hyd-secbad-trauma", headers=headers_h, json={"available_beds": 0})
    assert deny_patch.status_code == 403

    # Patient creates request for hosp-hyd-secbad-trauma
    pat = _login(client, "patient@pulseroute.demo")
    headers_p = {"Authorization": f"Bearer {pat['token']}"}
    req = client.post(
        "/api/emergency-requests",
        headers=headers_p,
        json={
            "patient_name": "Aarav Menon",
            "age": 42,
            "contact_number": "+91 90000 11111",
            "location_label": "Secunderabad",
            "category": "trauma",
            "description": "Minor road injury test",
            "selected_hospital_id": "hosp-hyd-secbad-trauma",
            "transport_mode": "self",
        },
    ).json()["request"]

    # Banjara Hills admin CANNOT decide Secunderabad's request
    assert client.post(
        f"/api/emergency-requests/{req['id']}/decision",
        headers=headers_h,
        json={"decision": "accept", "reason": "Unauthorized"},
    ).status_code == 403

    # Platform admin rejects without reason -> 400
    admin = _login(client, "admin@pulseroute.demo")
    headers_admin = {"Authorization": f"Bearer {admin['token']}"}
    assert client.post(
        f"/api/emergency-requests/{req['id']}/decision",
        headers=headers_admin,
        json={"decision": "reject", "reason": ""},
    ).status_code == 400

    # Accept succeeds
    acc = client.post(
        f"/api/emergency-requests/{req['id']}/decision",
        headers=headers_admin,
        json={"decision": "accept", "reason": "Bay ready"},
    )
    assert acc.status_code == 200 and acc.json()["request"]["status"] == "Accepted"


def test_demo_reset_restricted_and_audit_log_sanitized(env_client):
    client, _, _, _, audit_copy = env_client
    pat = _login(client, "patient@pulseroute.demo")
    admin = _login(client, "admin@pulseroute.demo")

    # Patient denied
    assert client.post("/api/demo/reset", headers={"Authorization": f"Bearer {pat['token']}"}).status_code == 403
    # Admin ALSO denied because ALLOW_DEMO_RESET=false
    assert client.post("/api/demo/reset", headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 403

    # Audit log readable by admin only
    assert client.get("/api/audit-logs", headers={"Authorization": f"Bearer {pat['token']}"}).status_code == 403
    logs = client.get("/api/audit-logs", headers={"Authorization": f"Bearer {admin['token']}"})
    assert logs.status_code == 200
    events = logs.json()["events"]
    assert len(events) >= 3
    raw_audit = audit_copy.read_text(encoding="utf-8")
    assert '"demo"' not in raw_audit
    assert admin["token"] not in raw_audit
    assert "argon2" not in raw_audit.lower()


def test_csrf_cross_origin_cookie_blocked(env_client):
    client, *_ = env_client
    # Log in via browser cookie flow
    r = client.post("/api/auth/login", json={"email": "patient@pulseroute.demo", "password": "demo"})
    assert r.status_code == 200

    # Cross-origin mutating request using cookie must be blocked (403)
    bad = client.post(
        "/api/saved-hospitals/toggle",
        headers={"Origin": "https://evil.example.com"},
        json={"hospital_id": "hosp-hyd-malakpet-maternity"},
    )
    assert bad.status_code == 403


def test_login_rate_limiting_triggers_429(env_client):
    client, *_ = env_client
    statuses = []
    for _ in range(15):
        r = client.post("/api/auth/login", json={"email": "patient@pulseroute.demo", "password": "wrong"})
        statuses.append(r.status_code)
    assert 429 in statuses, f"Expected rate limit 429 in {statuses}"
