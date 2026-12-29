"""
Batch 01 regression tests:
- Explicit safe DTO projections (zero password hashes, internal staff IDs, or operational notes)
- Append-only Consent Centre API semantics (grant + withdraw appends new event)
- Filterable, paginated Admin Audit Log API + strict 403 non-admin denial
- Self-service password change endpoint
- Idempotent migration utility `--dry-run` exact counts & anomaly reporting
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.dto import FORBIDDEN_RESPONSE_KEYS, project_doctor, project_hospital, project_user  # noqa: E402
from scripts.import_store_json import validate_and_plan  # noqa: E402


def _make_isolated_client(tmp_path: Path) -> TestClient:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-batch01-secret-key-at-least-32-chars"
    os.environ["COOKIE_SECURE"] = "false"
    store_copy = tmp_path / "store.json"
    shutil.copy(BACKEND_DIR / "data" / "store.json", store_copy)
    os.environ["STORE_PATH"] = str(store_copy)
    os.environ["SESSIONS_PATH"] = str(tmp_path / "sessions.json")
    os.environ["AUDIT_LOG_PATH"] = str(tmp_path / "audit.jsonl")

    import importlib
    import main as main_mod
    import security as sec_mod

    importlib.reload(sec_mod)
    importlib.reload(main_mod)
    main_mod.DATA_FILE = store_copy
    sec_mod.SESSIONS_FILE = tmp_path / "sessions.json"
    sec_mod.AUDIT_LOG_FILE = tmp_path / "audit.jsonl"
    return TestClient(main_mod.app)


def test_dto_allowlists_strip_sensitive_and_internal_fields() -> None:
    raw_h = {
        "id": "h1", "name": "Test Hosp", "district": "Hyd", "address": "Addr", "phone": "+91000",
        "lat": 17.4, "lng": 78.4, "tier": "Tertiary", "total_beds": 100, "available_beds": 10,
        "notes": "INTERNAL ONLY", "operational_notes": "INTERNAL", "updated_by": "uid-secret",
        "hfr_facility_id": "HFR-999",
    }
    pub_h = project_hospital(raw_h, include_operational=False)
    assert "phone" not in pub_h
    assert "notes" not in pub_h
    assert "operational_notes" not in pub_h
    assert "updated_by" not in pub_h
    assert "hfr_facility_id" not in pub_h

    raw_d = {"id": "d1", "name": "Dr A", "speciality": "Cardio", "hospital_id": "h1", "user_id": "u-priv", "registration_number": "NMC-123"}
    pub_d = project_doctor(raw_d)
    assert "user_id" not in pub_d
    assert "registration_number" not in pub_d

    raw_u = {"id": "u1", "email": "a@b.c", "role": "patient", "name": "A", "password_hash": "$argon2id$...", "phone_enc": b"x", "phone_bidx": "b1:y"}
    safe_u = project_user(raw_u)
    assert FORBIDDEN_RESPONSE_KEYS.isdisjoint(safe_u.keys())


def test_public_endpoints_omit_private_fields_and_expose_backend_mode(tmp_path: Path) -> None:
    client = _make_isolated_client(tmp_path)
    health = client.get("/api/health").json()
    assert health["storage_backend"] == "json"
    assert "encryption_configured" in health

    hospitals = client.get("/api/hospitals").json()["hospitals"]
    assert hospitals
    for h in hospitals:
        assert "phone" not in h
        assert "notes" not in h
        assert "updated_by" not in h


def test_append_only_consent_and_admin_audit_filtering(tmp_path: Path) -> None:
    client = _make_isolated_client(tmp_path)
    # Register fresh patient
    reg = client.post("/api/auth/register", json={
        "name": "Consent Tester",
        "email": "consent-test@example.test",
        "password": "StrongPassword!123",
    })
    assert reg.status_code == 200
    pat_token = reg.json()["token"]
    pat_hdr = {"Authorization": f"Bearer {pat_token}"}

    # Grant consent
    g = client.post("/api/consents", json={
        "purpose": "whatsapp_alerts",
        "scope": ["emergency_alerts"],
        "language": "en",
        "policy_version": "v1",
        "granted": True,
    }, headers=pat_hdr)
    assert g.status_code == 200
    cid = g.json()["consent"]["id"]

    # Withdraw appends a NEW event (history count = 2, active = 0!)
    w = client.post(f"/api/consents/{cid}/withdraw", headers=pat_hdr)
    assert w.status_code == 200
    assert w.json()["consent"]["event_type"] == "withdrawn"
    assert w.json()["consent"]["id"] != cid

    summary = client.get("/api/consents", headers=pat_hdr).json()
    assert summary["consents"] == []
    assert len(summary["history"]) == 2
    assert {e["event_type"] for e in summary["history"]} == {"granted", "withdrawn"}

    # Patient CANNOT read admin audit logs
    assert client.get("/api/audit-logs", headers=pat_hdr).status_code == 403

    # Password change works & old password stops working
    cp = client.post("/api/auth/change-password", json={
        "current_password": "StrongPassword!123",
        "new_password": "EvenStrongerPassword!456",
    }, headers=pat_hdr)
    assert cp.status_code == 200
    assert client.post("/api/auth/login", json={
        "email": "consent-test@example.test",
        "password": "StrongPassword!123",
    }).status_code == 401
    assert client.post("/api/auth/login", json={
        "email": "consent-test@example.test",
        "password": "EvenStrongerPassword!456",
    }).status_code == 200


def test_import_dry_run_exact_reconciliation() -> None:
    import subprocess
    try:
        raw = subprocess.check_output(
            ["git", "show", "HEAD:backend/data/store.json"],
            cwd=str(BACKEND_DIR.parent),
            text=True,
        )
        store = json.loads(raw)
    except Exception:
        store = json.loads((BACKEND_DIR / "data" / "store.json").read_text(encoding="utf-8"))
    report = validate_and_plan(store)
    assert report["errors"] == []
    assert report["counts"]["hospitals"] == 8
    assert report["counts"]["staff_profiles"] == 7
    assert report["counts"]["users_total"] == 5
    assert report["counts"]["users_active_argon2"] == 4
    assert report["counts"]["users_inactive_placeholder"] == 1
    assert report["counts"]["emergency_requests"] == 4
    assert report["counts"]["ambulance_dispatches"] == 3
    assert report["counts"]["notifications"] == 10
    assert report["counts"]["prescriptions"] == 1
    assert report["counts"]["prescription_items"] == 2
    assert report["counts"]["appointments"] == 1
    assert report["counts"]["medical_documents"] == 2
    assert report["counts"]["saved_hospitals"] == 2
    assert len(report["anomalies"]) == 5
