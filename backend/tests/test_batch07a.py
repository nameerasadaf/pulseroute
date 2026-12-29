"""Focused tests for Batch 07A: Hospital-published docs & Diet/Nutrition."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _client(tmp_path: Path) -> tuple[TestClient, Path]:
    os.environ["APP_ENV"] = "development"
    os.environ["STORAGE_BACKEND"] = "json"
    os.environ["JWT_SECRET_KEY"] = "test-batch07a-secret-at-least-32-chars-ok"
    os.environ["COOKIE_SECURE"] = "false"
    sc = tmp_path / "store.json"
    shutil.copy(BACKEND_DIR / "data" / "store.json", sc)
    os.environ["STORE_PATH"] = str(sc)
    os.environ["SESSIONS_PATH"] = str(tmp_path / "sessions.json")
    os.environ["AUDIT_LOG_PATH"] = str(tmp_path / "audit.jsonl")
    import main as main_mod
    import security as sec_mod
    importlib.reload(sec_mod)
    importlib.reload(main_mod)
    main_mod.DATA_FILE = sc
    sec_mod.SESSIONS_FILE = tmp_path / "sessions.json"
    sec_mod.AUDIT_LOG_FILE = tmp_path / "audit.jsonl"
    return TestClient(main_mod.app), sc


def _reg(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    r = client.post("/api/auth/register", json={"name": "B7A", "email": email, "password": "SafePassword!123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user"]["id"]


def test_hospital_published_doc_and_diet_nutrition(tmp_path: Path) -> None:
    client, store_path = _client(tmp_path)
    p_hdr, p_id = _reg(client, "b7-pat@example.test")
    d_hdr, d_id = _reg(client, "b7-doc@example.test")
    data = json.loads(store_path.read_text())
    for u in data["users"]:
        if u["id"] == d_id:
            u["role"] = "doctor"
    store_path.write_text(json.dumps(data, indent=2))

    # Patient cannot publish hospital report or clinician diet plan
    assert client.post(
        "/api/care/documents/hospital-publish",
        json={"patient_id": p_id, "title": "CBC Report", "category": "Laboratory reports", "document_date": "2026-12-27"},
        headers=p_hdr,
    ).status_code == 403
    assert client.post(
        "/api/services/diet/plans",
        json={"patient_id": p_id, "title": "Low Sodium", "guidelines": "Limit salt intake"},
        headers=p_hdr,
    ).status_code == 403

    # Doctor publishes hospital report -> auto-appears in patient records distinguished by source_type
    pub = client.post(
        "/api/care/documents/hospital-publish",
        json={"patient_id": p_id, "title": "CBC Report", "category": "Laboratory reports", "document_date": "2026-12-27", "hospital_name": "Demo Hospital"},
        headers=d_hdr,
    )
    assert pub.status_code == 200
    assert pub.json()["document"]["source_type"] == "hospital_published"
    docs = client.get("/api/care/documents", headers=p_hdr).json()["documents"]
    assert any(d["source_type"] == "hospital_published" and d["title"] == "CBC Report" for d in docs)

    # Doctor publishes diet plan, patient logs meal & water
    dp = client.post(
        "/api/services/diet/plans",
        json={"patient_id": p_id, "title": "Cardiac Recovery Diet", "restrictions": ["Low sodium"], "guidelines": "Balanced meals", "hydration_target_glasses": 8},
        headers=d_hdr,
    )
    assert dp.status_code == 200
    ml = client.post(
        "/api/services/diet/logs",
        json={"meal_note": "Oats and fruit", "water_glasses": 2, "restrictions_followed": True},
        headers=p_hdr,
    )
    assert ml.status_code == 200
    hub = client.get("/api/services/diet", headers=p_hdr).json()
    assert len(hub["diet_plans"]) == 1
    assert hub["hydration_glasses_recent"] == 2
