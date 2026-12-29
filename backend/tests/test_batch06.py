"""Focused tests for PULSEROUTE Batch 06: Assistant, EN/HI/TE, Prefs, WhatsApp Readiness, Offline Sync, Help & Rev 0009."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _setup_client(tmp_path: Path) -> TestClient:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-batch06-secret-at-least-32-chars-ok"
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


def _register(client: TestClient, email: str) -> dict[str, str]:
    r = client.post("/api/auth/register", json={"name": "B6 User", "email": email, "password": "SafePassword!123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_safe_navigation_assistant_en_hi_te(tmp_path: Path) -> None:
    client = _setup_client(tmp_path)
    # Red-flag emergency redirects to 112 without diagnosis
    em = client.post("/api/platform/assistant", json={"message": "severe chest pain right now", "language": "en"}).json()
    assert em["call_112"] is True
    assert em["medical_diagnosis"] is False
    assert em["prescription_generated"] is False

    # Diagnosis & prescription request safely refused in EN, HI, TE
    for lang, msg in (("en", "diagnose my fever and prescribe antibiotic"), ("hi", "दवा बताओ"), ("te", "మందు చెప్పండి")):
        res = client.post("/api/platform/assistant", json={"message": msg, "language": lang}).json()
        assert res["intent"] == "medical_safety_refusal"
        assert res["medical_diagnosis"] is False
        assert res["prescription_generated"] is False

    # Navigation query routes cleanly
    nav = client.post("/api/platform/assistant", json={"message": "How do I book an appointment?", "language": "en"}).json()
    assert nav["suggested_route"] == "/plan-book"


def test_prefs_whatsapp_readiness_reminders_offline_sync_and_feedback(tmp_path: Path) -> None:
    client = _setup_client(tmp_path)
    hdr = _register(client, "b6-user@example.test")

    # Language & accessibility preferences
    pr = client.patch(
        "/api/platform/preferences",
        json={"preferred_language": "te", "font_scale": 1.2, "high_contrast": True, "reduced_motion": True},
        headers=hdr,
    )
    assert pr.status_code == 200
    assert pr.json()["preferences"]["preferred_language"] == "te"
    assert client.get("/api/platform/preferences", headers=hdr).json()["preferences"]["high_contrast"] is True

    # WhatsApp readiness MUST stay unconnected
    wa = client.post(
        "/api/platform/whatsapp/preferences",
        json={"consent_opt_in": True, "category_prefs": {"appointment_reminders": True}},
        headers=hdr,
    )
    assert wa.status_code == 200
    assert wa.json()["connected"] is False
    assert wa.json()["status_label"] == "DEMO / NOT CONNECTED"
    assert client.get("/api/platform/whatsapp/readiness", headers=hdr).json()["phi_allowed_in_whatsapp"] is False

    # Internal reminders explicitly in-app only
    rem = client.get("/api/platform/reminders", headers=hdr).json()
    assert rem["in_app_only"] is True
    assert rem["external_delivery_enabled"] is False

    # Offline sync idempotency & non-dispatched status
    s1 = client.post(
        "/api/platform/offline-sync",
        json={"client_device_id": "dev-1", "idempotency_key": "idem-b6-1", "entity_type": "note", "summary": "Draft note"},
        headers=hdr,
    )
    assert s1.status_code == 200
    assert s1.json()["event"]["sync_status"] == "sent"
    s2 = client.post(
        "/api/platform/offline-sync",
        json={"client_device_id": "dev-1", "idempotency_key": "idem-b6-1", "entity_type": "note", "summary": "Draft note"},
        headers=hdr,
    )
    assert s2.status_code == 200
    assert s2.json()["idempotent_replay"] is True

    # Help FAQ multilingual + feedback safety flag
    assert len(client.get("/api/platform/help?language=hi").json()["faq"]) >= 3
    fb = client.post("/api/platform/feedback", json={"rating": 4, "comment": "Helpful", "is_safety_flag": True}, headers=hdr)
    assert fb.status_code == 200
    assert fb.json()["feedback"]["is_safety_flag"] is True


def test_alembic_0009_chain_and_locked_tables() -> None:
    src = (BACKEND_DIR / "alembic" / "versions" / "0009_batch06_activation.py").read_text(encoding="utf-8")
    assert 'revision = "0009"' in src
    assert 'down_revision = "0008"' in src
    for tbl in ("user_preferences", "feedback_entries", "whatsapp_bindings", "notification_deliveries", "offline_sync_events"):
        assert tbl in src
    assert "external_identity_links" in src  # kept locked
    assert "video_sessions" in src  # kept locked


def test_cross_user_isolation_replay_and_full_i18n_coverage(tmp_path: Path) -> None:
    client = _setup_client(tmp_path)
    hdr_a = _register(client, "iso-a@example.test")
    hdr_b = _register(client, "iso-b@example.test")

    # User A sets Telugu prefs, submits feedback, WhatsApp prefs, and offline event
    client.patch("/api/platform/preferences", json={"preferred_language": "te", "high_contrast": True}, headers=hdr_a)
    client.post("/api/platform/feedback", json={"rating": 5, "comment": "User A private note", "is_safety_flag": True}, headers=hdr_a)
    client.post("/api/platform/whatsapp/preferences", json={"consent_opt_in": True, "category_prefs": {"emergency_status": True}}, headers=hdr_a)
    ev_a = client.post(
        "/api/platform/offline-sync",
        json={"client_device_id": "dev-a", "idempotency_key": "shared-key-1", "entity_type": "note", "summary": "A draft"},
        headers=hdr_a,
    ).json()
    assert ev_a["event"]["sync_status"] == "sent"

    # User B MUST remain completely isolated
    assert client.get("/api/platform/preferences", headers=hdr_b).json()["preferences"]["preferred_language"] == "en"
    assert client.get("/api/platform/preferences", headers=hdr_b).json()["preferences"]["high_contrast"] is False
    assert client.get("/api/platform/feedback", headers=hdr_b).json()["feedback"] == []
    assert client.get("/api/platform/offline-sync", headers=hdr_b).json()["events"] == []
    assert client.get("/api/platform/whatsapp/readiness", headers=hdr_b).json()["binding"]["opt_in_status"] == "not_connected"

    # Same idempotency key for User B creates a distinct record (per-user scope)
    ev_b = client.post(
        "/api/platform/offline-sync",
        json={"client_device_id": "dev-b", "idempotency_key": "shared-key-1", "entity_type": "note", "summary": "B draft"},
        headers=hdr_b,
    ).json()
    assert ev_b["idempotent_replay"] is False
    assert ev_b["event"]["id"] != ev_a["event"]["id"]

    # EN / HI / TE coverage across help FAQ & frontend i18n dictionary
    for lang in ("en", "hi", "te"):
        faq = client.get(f"/api/platform/help?language={lang}").json()["faq"]
        assert len(faq) == 4
        assert all(f["question"] and f["answer"] for f in faq)

    i18n_src = (BACKEND_DIR.parent / "frontend" / "src" / "lib" / "i18n.jsx").read_text(encoding="utf-8")
    for block in ("en:", "hi:", "te:"):
        assert block in i18n_src
    for key in ("nav_patient", "nav_plan", "nav_family", "nav_care", "nav_services", "nav_support", "call_112"):
        assert i18n_src.count(f"{key}:") == 3

    # Verify zero unwired `_fail_if_pg` calls remain in platform_support.py
    ps_src = (BACKEND_DIR / "app" / "routers" / "platform_support.py").read_text(encoding="utf-8")
    assert "_fail_if_pg(is_postgres)" not in ps_src
    # Lazy import of postgres_platform_support opens no DB engine
    import app.repositories.postgres_platform_support as pg_ps
    import app.db.session as db_sess
    assert hasattr(pg_ps, "PostgresPlatformSupportRepository")
    assert db_sess._RUNTIME_ENGINE is None

