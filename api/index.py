"""
Official Vercel Python Serverless Function ASGI entrypoint for PULSEROUTE v1.0.

Enforces the isolated, read-only public synthetic showcase on Vercel Hobby/Pro:
- Writes runtime state strictly under `/tmp/pulseroute-demo-runtime` (Vercel deployment dir is read-only).
- Forces `PUBLIC_DEMO_MODE=true`, `STORAGE_BACKEND=json`, `ALLOW_DEMO_RESET=false`, `WHATSAPP_ENABLED=false`.
- Explicitly clears any accidentally injected PostgreSQL or WhatsApp secrets.
- Uses `JWT_SECRET_KEY` from Vercel Environment Variables so all serverless instances verify tokens consistently.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Hard-lock public read-only synthetic showcase BEFORE importing `main`
os.environ.setdefault("APP_ENV", "production")
os.environ["PUBLIC_DEMO_MODE"] = "true"
os.environ["STORAGE_BACKEND"] = "json"
os.environ["DEMO_MODE"] = "true"
os.environ["ALLOW_DEMO_RESET"] = "false"
os.environ["WHATSAPP_ENABLED"] = "false"
os.environ.setdefault("COOKIE_SECURE", "true")
os.environ.setdefault("COOKIE_SAMESITE", "lax")
os.environ.setdefault("ACCESS_TOKEN_MINUTES", "30")

for _blocked_key in (
    "DATABASE_URL",
    "MIGRATION_DATABASE_URL",
    "ADMIN_SETUP_DATABASE_URL",
    "WHATSAPP_ACCESS_TOKEN",
    "WHATSAPP_PHONE_NUMBER_ID",
    "WHATSAPP_APP_SECRET",
    "WHATSAPP_WEBHOOK_VERIFY_TOKEN",
):
    os.environ.pop(_blocked_key, None)

_RUNTIME_DIR = Path(os.getenv("DEMO_RUNTIME_DIR") or "/tmp/pulseroute-demo-runtime")
_RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
os.environ["SHOWCASE_OUT_DIR"] = str(_RUNTIME_DIR)
os.environ["STORE_PATH"] = str(_RUNTIME_DIR / "store.json")
os.environ["SESSIONS_PATH"] = str(_RUNTIME_DIR / "sessions.json")
os.environ["AUDIT_LOG_PATH"] = str(_RUNTIME_DIR / "audit.jsonl")

# Seed isolated synthetic showcase store into writable /tmp on cold start
if not (_RUNTIME_DIR / "store.json").is_file():
    from scripts.build_demo_showcase import build as _build_showcase
    _build_showcase()

from main import app  # noqa: E402, F401
