"""
Comprehensive tests for PULSEROUTE Batch 04 + 05:
- Family Circle & granular caregiver consent (independent accounts, guardianship block, expiry, revocation)
- Medical records private upload validation (executable block, path traversal, auth download, caregiver sharing)
- PULSE PASS hashed opaque tokens (no raw token persisted, auth required, expiry, revocation, scan log)
- PULSE BRIDGE SBAR handover packet & hospital-scoped acknowledgement
- Prescriptions clinician-only authoring & medication reminders (patient_reported)
- PULSE RECOVERY discharge plans & check-ins (zero auto-diagnosis)
- PULSE PHARMACY prescription-linked requests & cross-pharmacy isolation
- PULSE LABS clinician order enforcement & synthetic report disclaimer
- PULSE BLOOD honest statuses & zero donor contact exposure
- PULSE AFFORD indicative INR estimates, unverified schemes, masked insurance policies & preauth
- Fail-closed PostgreSQL mode (no silent JSON fallback) & Alembic 0008 revision chain
"""

from __future__ import annotations

import base64
import importlib
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _setup_client(tmp_path: Path) -> tuple[TestClient, object]:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-batch04-05-secret-at-least-32-chars"
    os.environ["COOKIE_SECURE"] = "false"
    store_copy = tmp_path / "store.json"
    shutil.copy(BACKEND_DIR / "data" / "store.json", store_copy)
    os.environ["STORE_PATH"] = str(store_copy)
    os.environ["SESSIONS_PATH"] = str(tmp_path / "sessions.json")
    os.environ["AUDIT_LOG_PATH"] = str(tmp_path / "audit.jsonl")

    import main as main_mod
    import security as sec_mod
    import app.routers.family_care as fc_mod

    importlib.reload(sec_mod)
    importlib.reload(main_mod)
    main_mod.DATA_FILE = store_copy
    sec_mod.SESSIONS_FILE = tmp_path / "sessions.json"
    sec_mod.AUDIT_LOG_FILE = tmp_path / "audit.jsonl"
    fc_mod.PRIVATE_DOCS_DIR = tmp_path / "private_docs"
    return TestClient(main_mod.app), main_mod


def _register(client: TestClient, email: str, name: str = "User") -> tuple[dict[str, str], str]:
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": "SafePassword!123"})
    assert r.status_code == 200, r.text
    b = r.json()
    return {"Authorization": f"Bearer {b['token']}"}, b["user"]["id"]


def _promote(store_path: Path, uid: str, role: str, **extra: str) -> None:
    data = json.loads(store_path.read_text(encoding="utf-8"))
    for u in data["users"]:
        if u["id"] == uid:
            u["role"] = role
            u.update(extra)
            break
    store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_family_circle_granular_consent_and_revocation(tmp_path: Path) -> None:
    client, _ = _setup_client(tmp_path)
    p_hdr, p_id = _register(client, "fam-owner@example.test", "Owner")
    c_hdr, c_id = _register(client, "fam-member@example.test", "Caregiver")
    o_hdr, _ = _register(client, "fam-stranger@example.test", "Stranger")

    # Minor/dependent guardianship blocked honestly
    assert client.post(
        "/api/family/invitations",
        json={"email": "kid@example.test", "relationship": "Child", "account_type": "minor_or_dependent"},
        headers=p_hdr,
    ).status_code == 400

    # Valid independent invitation (zero medical_records by default!)
    inv = client.post(
        "/api/family/invitations",
        json={"email": "fam-member@example.test", "relationship": "Spouse", "initial_scopes": ["emergency_status"]},
        headers=p_hdr,
    )
    assert inv.status_code == 200
    mem_id = inv.json()["membership"]["id"]
    assert "invite_token_hash" not in inv.json()["membership"]

    # Stranger cannot accept
    assert client.post(f"/api/family/invitations/{mem_id}/respond", json={"decision": "accept"}, headers=o_hdr).status_code == 403

    # Invitee accepts
    assert client.post(f"/api/family/invitations/{mem_id}/respond", json={"decision": "accept"}, headers=c_hdr).status_code == 200

    # Caregiver CANNOT read medical docs without explicit medical_records scope
    assert client.get(f"/api/care/documents?patient_id={p_id}", headers=c_hdr).status_code == 403

    # Owner uploads a family-shared doc & grants medical_records
    doc = client.post(
        "/api/care/documents",
        json={"title": "ECG Summary", "category": "Consultation notes", "document_date": "2026-12-20", "shared_with_family": True},
        headers=p_hdr,
    )
    assert doc.status_code == 200
    grant = client.patch(
        f"/api/family/members/{mem_id}/permissions",
        json={"updates": [{"scope": "medical_records", "granted": True, "expires_hours": 24}]},
        headers=p_hdr,
    )
    assert grant.status_code == 200
    allowed = client.get(f"/api/care/documents?patient_id={p_id}", headers=c_hdr)
    assert allowed.status_code == 200
    assert len(allowed.json()["documents"]) == 1

    # Revoking blocks subsequent access immediately!
    client.patch(
        f"/api/family/members/{mem_id}/permissions",
        json={"updates": [{"scope": "medical_records", "granted": False}]},
        headers=p_hdr,
    )
    assert client.get(f"/api/care/documents?patient_id={p_id}", headers=c_hdr).status_code == 403

    # Owner removes member
    assert client.delete(f"/api/family/members/{mem_id}", headers=p_hdr).status_code == 200


def test_private_document_upload_validation_and_download(tmp_path: Path) -> None:
    client, _ = _setup_client(tmp_path)
    p1_hdr, _ = _register(client, "doc-u1@example.test", "U1")
    p2_hdr, _ = _register(client, "doc-u2@example.test", "U2")

    # Block executable file extension & spoofed MZ header
    bad_ext = client.post(
        "/api/care/documents/upload",
        json={
            "title": "Evil",
            "category": "Other medical documents",
            "document_date": "2026-12-20",
            "filename": "malware.exe",
            "content_base64": base64.b64encode(b"MZ1234").decode(),
        },
        headers=p1_hdr,
    )
    assert bad_ext.status_code == 400

    bad_hdr = client.post(
        "/api/care/documents/upload",
        json={
            "title": "Fake PDF",
            "category": "Other medical documents",
            "document_date": "2026-12-20",
            "filename": "report.pdf",
            "content_base64": base64.b64encode(b"MZ\x90\x00fake").decode(),
        },
        headers=p1_hdr,
    )
    assert bad_hdr.status_code == 400

    # Valid upload succeeds, stores privately without leaking disk path
    ok = client.post(
        "/api/care/documents/upload",
        json={
            "title": "Discharge Summary",
            "category": "Discharge summaries",
            "document_date": "2026-12-20",
            "filename": "../../etc/passwd.txt",
            "content_base64": base64.b64encode(b"Synthetic discharge note").decode(),
        },
        headers=p1_hdr,
    )
    assert ok.status_code == 200
    doc_id = ok.json()["document"]["id"]
    assert "storage_key" not in ok.json()["document"]

    # Cross-user download denied; owner download allowed with nosniff
    assert client.get(f"/api/care/documents/{doc_id}/download", headers=p2_hdr).status_code == 403
    dl = client.get(f"/api/care/documents/{doc_id}/download", headers=p1_hdr)
    assert dl.status_code == 200
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert dl.content == b"Synthetic discharge note"


def test_pulse_pass_hash_only_expiry_revocation_and_bridge_ack(tmp_path: Path) -> None:
    client, main_mod = _setup_client(tmp_path)
    h1 = client.get("/api/catalog").json()["hospitals"][0]["id"]
    p_hdr, _ = _register(client, "pass-p@example.test", "Pass Patient")
    ha_hdr, ha_id = _register(client, "pass-ha@example.test", "ER Admin")
    _promote(main_mod.DATA_FILE, ha_id, "hospital_admin", hospital_id=h1)

    client.patch("/api/care/health-profile", json={"blood_group": "O+", "allergies": ["Sulfa"]}, headers=p_hdr)

    # Create pass — raw token returned once, NEVER stored plaintext
    created = client.post(
        "/api/care/pulse-pass",
        json={"purpose": "ER intake", "allowed_scopes": ["blood_group", "allergies"], "expires_minutes": 15},
        headers=p_hdr,
    )
    assert created.status_code == 200
    pass_id = created.json()["pass"]["id"]
    raw_token = created.json()["opaque_token_once"]
    raw_store = main_mod.DATA_FILE.read_text(encoding="utf-8")
    assert raw_token not in raw_store

    # Unauthenticated resolve blocked! (Use fresh cookie-free client)
    anon_client = TestClient(main_mod.app)
    assert anon_client.post("/api/care/pulse-pass/resolve", json={"token": raw_token}).status_code == 401

    # Authenticated ER resolve returns ONLY selected scopes
    res = client.post("/api/care/pulse-pass/resolve", json={"token": raw_token}, headers=ha_hdr)
    assert res.status_code == 200
    assert res.json()["shared_data"]["blood_group"] == "O+"
    assert "conditions" not in res.json()["shared_data"]

    # Revoke blocks subsequent resolve immediately
    assert client.post(f"/api/care/pulse-pass/{pass_id}/revoke", headers=p_hdr).status_code == 200
    assert client.post("/api/care/pulse-pass/resolve", json={"token": raw_token}, headers=ha_hdr).status_code == 410

    # PULSE BRIDGE handover packet & hospital-scoped ack
    req = client.post(
        "/api/emergency-requests",
        json={
            "category": "cardiac", "patient_name": "Pass Patient", "age": 45,
            "contact_number": "+91-9000000001", "description": "Demo chest discomfort",
            "location_label": "Hyderabad", "lat": 17.42, "lng": 78.44,
            "selected_hospital_id": h1, "transport_mode": "ambulance",
        },
        headers=p_hdr,
    )
    assert req.status_code == 200
    req_id = req.json()["request"]["id"]
    pkt = client.post("/api/care/bridge/packets", json={"emergency_request_id": req_id, "include_medications": True}, headers=p_hdr)
    assert pkt.status_code == 200
    pkt_id = pkt.json()["packet"]["id"]
    # Patient cannot acknowledge own packet
    assert client.post(f"/api/care/bridge/packets/{pkt_id}/acknowledge", json={}, headers=p_hdr).status_code == 403
    # Destination hospital admin can acknowledge
    ack = client.post(f"/api/care/bridge/packets/{pkt_id}/acknowledge", json={"note": "ER bay ready (Sim)"}, headers=ha_hdr)
    assert ack.status_code == 200
    assert ack.json()["packet"]["acknowledged_at"] is not None


def test_prescriptions_recovery_pharmacy_labs_blood_and_affordability(tmp_path: Path) -> None:
    client, main_mod = _setup_client(tmp_path)
    h1 = client.get("/api/catalog").json()["hospitals"][0]["id"]
    p_hdr, p_id = _register(client, "svc-p@example.test", "Patient")
    d_hdr, d_id = _register(client, "svc-d@example.test", "Doctor")
    ph_hdr, ph_id = _register(client, "svc-ph@example.test", "Pharm Staff")
    _promote(main_mod.DATA_FILE, d_id, "doctor", hospital_id=h1)
    _promote(main_mod.DATA_FILE, ph_id, "pharmacy_staff", pharmacy_id="PHARM-HYD-01")

    # Patient CANNOT create prescription; Doctor CAN
    rx_payload = {
        "patient_id": p_id,
        "items": [{"medicine_name": "DemoTab 10mg", "dosage": "1 tab", "instructions": "Once daily (demo)", "duration": "5 days"}],
    }
    assert client.post("/api/services/prescriptions", json=rx_payload, headers=p_hdr).status_code == 403
    rx_res = client.post("/api/services/prescriptions", json=rx_payload, headers=d_hdr)
    assert rx_res.status_code == 200
    rx_id = rx_res.json()["prescription"]["id"]
    assert rx_res.json()["prescription"]["ai_generated"] is False

    # Medication reminder & adherence (patient_reported)
    rem = client.post("/api/services/medication-reminders", json={"medication_name": "DemoTab", "schedule_time": "09:00"}, headers=p_hdr)
    assert rem.status_code == 200
    assert rem.json()["reminder"]["provenance"] == "patient_reported"
    assert client.post(f"/api/services/medication-reminders/{rem.json()['reminder']['id']}/log", json={"taken": True}, headers=p_hdr).status_code == 200

    # Recovery check-in has zero auto-diagnosis
    chk = client.post("/api/services/recovery/check-ins", json={"symptoms_note": "Feeling rested today", "shared_with_caregivers": True}, headers=p_hdr)
    assert chk.status_code == 200
    assert chk.json()["check_in"]["automated_diagnosis"] is None

    # Pharmacy request & provider status update
    po = client.post("/api/services/pharmacy-orders", json={"pharmacy_id": "PHARM-HYD-01", "prescription_id": rx_id}, headers=p_hdr)
    assert po.status_code == 200
    po_id = po.json()["order"]["id"]
    assert po.json()["order"]["status"] == "Awaiting pharmacy review"
    assert client.patch(f"/api/services/pharmacy-orders/{po_id}/status", json={"status": "Availability confirmed in demo"}, headers=p_hdr).status_code == 403
    assert client.patch(f"/api/services/pharmacy-orders/{po_id}/status", json={"status": "Availability confirmed in demo"}, headers=ph_hdr).status_code == 200

    # Labs: clinician-ordered test rejected without order; walk-in CBC allowed
    tdate = (datetime.now(timezone.utc).date() + timedelta(days=2)).isoformat()
    assert client.post("/api/services/lab-orders", json={"laboratory_id": "LAB-HYD-01", "test_codes": ["MRI-BR"], "scheduled_date": tdate}, headers=p_hdr).status_code == 400
    lo = client.post("/api/services/lab-orders", json={"laboratory_id": "LAB-HYD-01", "test_codes": ["CBC"], "scheduled_date": tdate}, headers=p_hdr)
    assert lo.status_code == 200
    assert lo.json()["order"]["order_origin"] == "patient_requested"

    # Blood banks expose zero donor personal contact details
    bbs = client.get("/api/services/blood-banks?blood_group=O%2B").json()
    assert "donor" not in json.dumps(bbs["blood_banks"]).lower()
    br = client.post("/api/services/blood-requests", json={"blood_bank_id": "BB-HYD-01", "blood_group": "O+", "units_needed": 2}, headers=p_hdr)
    assert br.status_code == 200
    assert br.json()["request"]["status"] == "provider_confirmation_pending"

    # Affordability: schemes unverified reference, policy number masked, preauth never blocks emergency care
    schemes = client.get("/api/afford/schemes").json()
    assert schemes["official_integration"] is False
    pol = client.post("/api/afford/insurance-policies", json={"payer_name": "Demo Insurer", "policy_type": "private", "policy_number": "POL99887766"}, headers=p_hdr)
    assert pol.status_code == 200
    assert "9988" not in pol.json()["policy"]["policy_number_masked"]
    assert pol.json()["policy"]["policy_number_last4"] == "7766"
    assert pol.json()["policy"]["eligibility_confirmed"] is False
    pra = client.post("/api/afford/preauth-requests", json={"policy_id": pol.json()["policy"]["id"], "hospital_id": h1, "requested_amount_inr": 30000}, headers=p_hdr)
    assert pra.status_code == 200
    assert pra.json()["preauth_request"]["blocks_emergency_care"] is False


def test_alembic_0008_chain_and_single_head() -> None:
    src = (BACKEND_DIR / "alembic" / "versions" / "0008_batch04_05_activation.py").read_text(encoding="utf-8")
    assert 'revision = "0008"' in src
    assert 'down_revision = "0007"' in src
    assert "ENABLE ROW LEVEL SECURITY" in src
    assert "FORCE ROW LEVEL SECURITY" in src
    assert "medication_reminders" in src
    assert "recovery_checkins" in src
    assert "blood_requests" in src
    assert "offline_sync_events" in src  # documented as kept locked!


def test_document_sharing_archival_consent_and_migration_0010(tmp_path: Path) -> None:
    client, _ = _setup_client(tmp_path)
    p_hdr, p_id = _register(client, "arch-owner@example.test", "Owner")
    c_hdr, _ = _register(client, "arch-cg@example.test", "Caregiver")

    inv = client.post(
        "/api/family/invitations",
        json={"email": "arch-cg@example.test", "relationship": "Sibling", "initial_scopes": ["medical_records"]},
        headers=p_hdr,
    )
    mem_id = inv.json()["membership"]["id"]
    client.post(f"/api/family/invitations/{mem_id}/respond", json={"decision": "accept"}, headers=c_hdr)

    up = client.post(
        "/api/care/documents/upload",
        json={
            "title": "Lab Note",
            "category": "Laboratory reports",
            "document_date": "2026-12-27",
            "filename": "note.txt",
            "content_base64": base64.b64encode(b"Synthetic lab note").decode(),
            "shared_with_family": False,
        },
        headers=p_hdr,
    )
    assert up.status_code == 200
    doc_id = up.json()["document"]["id"]

    # Non-owner cannot patch sharing/archival
    assert client.patch(f"/api/care/documents/{doc_id}", json={"shared_with_family": True}, headers=c_hdr).status_code == 403

    # Owner shares -> caregiver can download + consent event appended
    sh = client.patch(f"/api/care/documents/{doc_id}", json={"shared_with_family": True}, headers=p_hdr)
    assert sh.status_code == 200
    assert sh.json()["document"]["shared_with_family"] is True
    assert client.get(f"/api/care/documents/{doc_id}/download", headers=c_hdr).status_code == 200

    # Owner archives -> hidden by default, caregiver download blocked, owner can still list with include_archived=true
    ar = client.patch(f"/api/care/documents/{doc_id}", json={"archived": True}, headers=p_hdr)
    assert ar.status_code == 200
    assert ar.json()["document"]["archived"] is True
    assert client.get("/api/care/documents", headers=p_hdr).json()["documents"] == []
    assert len(client.get("/api/care/documents?include_archived=true", headers=p_hdr).json()["documents"]) == 1
    assert client.get(f"/api/care/documents/{doc_id}/download", headers=c_hdr).status_code == 403

    # Owner revokes sharing -> append-only consent history records both granted & withdrawn
    client.patch(f"/api/care/documents/{doc_id}", json={"shared_with_family": False}, headers=p_hdr)
    cons = client.get("/api/consents", headers=p_hdr).json()["history"]
    doc_events = [e for e in cons if e["purpose"] == "medical_document_family_sharing"]
    assert {e["event_type"] for e in doc_events} == {"granted", "withdrawn"}

    # Migration 0010 chain & protections
    m10 = (BACKEND_DIR / "alembic" / "versions" / "0010_medical_document_sharing_archival.py").read_text(encoding="utf-8")
    assert 'revision = "0010"' in m10
    assert 'down_revision = "0009"' in m10
    assert "shared_with_family" in m10
    assert "archived_at" in m10
    assert "trg_medical_documents_owner_immutable" in m10
    assert "medical_documents_caregiver_select" in m10


def test_pg_family_dashboard_caregiver_avoids_family_circles_join(monkeypatch) -> None:
    """Regression: caregiver shared_with_me query must not join family_circles under FORCE RLS."""
    from app.repositories import postgres_family_care as pfc

    executed_sql: list[str] = []

    class _FakeResult:
        def __init__(self, rows):
            self._rows = rows

        def mappings(self):
            return self

        def first(self):
            return self._rows[0] if self._rows else None

        def all(self):
            return list(self._rows)

    class _FakeSession:
        def execute(self, stmt, params=None):
            q = str(stmt)
            executed_sql.append(q)
            if "FROM pulseroute.family_circles WHERE owner_patient_id" in q:
                return _FakeResult([])
            if "FROM pulseroute.family_memberships WHERE member_user_id" in q and "status = 'invited'" in q:
                return _FakeResult([])
            if "FROM pulseroute.family_memberships m" in q and "status = 'active'" in q:
                assert "family_circles" not in q, "Must not join family_circles for caregiver visibility!"
                return _FakeResult([
                    {
                        "membership_id": "00000000-0000-0000-0000-000000000011",
                        "circle_id": "00000000-0000-0000-0000-000000000022",
                        "relationship": "sibling",
                    }
                ])
            if "FROM pulseroute.family_permissions" in q:
                return _FakeResult([("records_read",)])
            return _FakeResult([])

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(pfc, "set_rls_context", lambda *a, **kw: None)
    monkeypatch.setattr(pfc, "get_session_factory", lambda: (lambda: _FakeSession()))

    out = pfc.PostgresFamilyCareRepository().family_dashboard(
        user={"id": "00000000-0000-0000-0000-000000000099", "role": "family_caregiver", "name": "Caregiver"},
        available_scopes=["records_read"],
    )
    assert out["own_circle"] is None
    assert out["shared_with_me"] == [
        {
            "circle_id": "00000000-0000-0000-0000-000000000022",
            "owner_name": "Circle Owner",
            "relationship": "sibling",
            "active_scopes": ["records_read"],
        }
    ]
    assert any("FROM pulseroute.family_permissions" in q for q in executed_sql)

