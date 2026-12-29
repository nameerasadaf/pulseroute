"""
PULSEROUTE FastAPI Backend — Stage 0.2 Checkpoint A (Security Foundation).

NOTE: This prototype is NOT yet production-ready for real patient data.
PostgreSQL + PostGIS, Redis-backed rate limiting/sessions, and external
clinical integrations are scheduled for subsequent stages.
"""

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

load_dotenv()

from assistant import generate_assistant_reply
from matching import rank_hospitals
from security import (
    APP_ENV,
    IS_PRODUCTION,
    SecurityHeadersMiddleware,
    clear_session_cookie,
    create_access_token,
    decode_and_validate_token,
    extract_token_from_request,
    has_permission,
    hash_password,
    install_qr_log_redaction,
    is_argon2_hash,
    limiter,
    password_needs_rehash,
    read_audit_events,
    record_audit_event,
    revoke_session,
    set_session_cookie,
    verify_csrf_origin,
    verify_password,
)
from seed_data import DEFAULT_PATIENT_LOCATION, EMERGENCY_CATEGORIES, build_initial_store
from app.schemas.dto import (
    build_consent_summary,
    project_audit_event,
    project_consent_event,
    project_doctor,
    project_hospital,
    project_user,
)
from app.repositories.postgres_repo import PostgresRepository
from app.repositories.postgres_ops import PostgresOpsRepository

STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "json").strip().lower()
PUBLIC_DEMO_MODE = os.getenv("PUBLIC_DEMO_MODE", "false").strip().lower() == "true"
if PUBLIC_DEMO_MODE and STORAGE_BACKEND == "postgres":
    raise RuntimeError(
        "CRITICAL: PUBLIC_DEMO_MODE refuses STORAGE_BACKEND=postgres to prevent public demo access to real databases."
    )
DEMO_MODE = (
    (PUBLIC_DEMO_MODE or not IS_PRODUCTION)
    and (STORAGE_BACKEND != "postgres")
    and os.getenv("DEMO_MODE", "true").strip().lower() == "true"
)
_PG_REPO: Optional[PostgresRepository] = None
_PG_OPS: Optional[PostgresOpsRepository] = None


import logging
logger = logging.getLogger("pulseroute")


def _log_pg_error(op: str, exc: Exception) -> None:
    """Log only exception class name for diagnosis — never credentials, URIs, or PII."""
    logger.warning("PG operation %s failed: %s", op, type(exc).__name__)


def _is_pg() -> bool:
    return STORAGE_BACKEND == "postgres"


def _pg_repo() -> PostgresRepository:
    global _PG_REPO
    if _PG_REPO is None:
        _PG_REPO = PostgresRepository()
    return _PG_REPO


def _pg_ops() -> PostgresOpsRepository:
    global _PG_OPS
    if _PG_OPS is None:
        _PG_OPS = PostgresOpsRepository()
    return _PG_OPS

DATA_DIR = Path(__file__).parent / "data"
DATA_FILE = Path(os.getenv("STORE_PATH") or (DATA_DIR / "store.json"))
ALLOW_DEMO_RESET = os.getenv("ALLOW_DEMO_RESET", "false").strip().lower() == "true"
_LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_store() -> Dict[str, Any]:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        store = build_initial_store()
        DATA_FILE.write_text(json.dumps(store, indent=2), encoding="utf-8")
        return store
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def save_store(store: Dict[str, Any]) -> None:
    if PUBLIC_DEMO_MODE:
        # Defense in depth: public showcase store is strictly immutable on disk
        return
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(store, indent=2), encoding="utf-8")


def sanitize_user(user: Dict[str, Any]) -> Dict[str, Any]:
    return project_user(user)


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def get_user_saved_hospitals(store: Dict[str, Any], user_id: str) -> List[str]:
    by_user = store.get("saved_hospitals_by_user")
    if isinstance(by_user, dict):
        return list(by_user.get(user_id, []))
    # Backward-compatible read-only fallback for legacy unmigrated dev store
    if user_id == "user-patient-1":
        return list(store.get("saved_hospitals", []))
    return []


def push_notification(
    store: Dict[str, Any],
    recipient_role: str,
    title: str,
    message: str,
    severity: str = "info",
    channel: str = "in_app",
    is_simulated: bool = True,
    recipient_id: Optional[str] = None,
    hospital_id: Optional[str] = None,
) -> Dict[str, Any]:
    notif = {
        "id": f"notif-{uuid.uuid4().hex[:12]}",
        "recipient_role": recipient_role,
        "recipient_id": recipient_id,
        "hospital_id": hospital_id,
        "channel": channel,
        "title": title,
        "message": message,
        "severity": severity,
        "is_read": False,
        "is_simulated": is_simulated,
        "created_at": now_iso(),
    }
    store.setdefault("notifications", []).insert(0, notif)
    store["notifications"] = store["notifications"][:200]
    return notif


def _scoped_notifications(store: Dict[str, Any], user: Dict[str, Any]) -> List[Dict[str, Any]]:
    role = user["role"]
    uid = user["id"]
    hid = user.get("hospital_id")
    items = store.get("notifications", [])
    if role == "platform_admin":
        return items
    result = []
    for n in items:
        if n.get("recipient_id") == uid:
            result.append(n)
        elif role == "patient" and n.get("recipient_role") == "patient" and not n.get("recipient_id"):
            result.append(n)
        elif role == "hospital_admin" and n.get("recipient_role") == "hospital_admin":
            if not n.get("hospital_id") or n.get("hospital_id") == hid:
                result.append(n)
        elif role == "doctor" and n.get("recipient_role") == "doctor":
            if not n.get("hospital_id") or n.get("hospital_id") == hid:
                result.append(n)
        elif role == "ambulance_operator" and n.get("recipient_role") == "ambulance_operator":
            if not n.get("hospital_id") or n.get("hospital_id") == hid:
                result.append(n)
        elif n.get("recipient_role") == "all":
            result.append(n)
    return result


def _scoped_requests(store: Dict[str, Any], user: Dict[str, Any]) -> List[Dict[str, Any]]:
    role = user["role"]
    reqs = store.get("emergency_requests", [])
    if role == "platform_admin":
        return reqs
    if role == "patient":
        return [r for r in reqs if r.get("patient_id") == user["id"]]
    if role in ("hospital_admin", "doctor"):
        hid = user.get("hospital_id")
        if not hid:
            return []
        return [r for r in reqs if r.get("selected_hospital_id") == hid]
    if role == "ambulance_operator":
        hid = user.get("hospital_id")
        return [
            {
                "id": r.get("id"),
                "patient_id": r.get("patient_id"),
                "patient_name": r.get("patient_name"),
                "location_label": r.get("location_label"),
                "lat": r.get("lat"),
                "lng": r.get("lng"),
                "category": r.get("category"),
                "selected_hospital_id": r.get("selected_hospital_id"),
                "selected_hospital_name": r.get("selected_hospital_name"),
                "transport_mode": r.get("transport_mode"),
                "status": r.get("status"),
                "status_history": r.get("status_history", []),
                "is_simulated": r.get("is_simulated", True),
                "updated_at": r.get("updated_at"),
            }
            for r in reqs
            if (not hid or r.get("selected_hospital_id") == hid)
        ]
    return []


def _scoped_ambulances(store: Dict[str, Any], user: Dict[str, Any]) -> List[Dict[str, Any]]:
    role = user["role"]
    ambs = store.get("ambulances", [])
    if role == "platform_admin":
        return ambs
    if role == "patient":
        return [a for a in ambs if a.get("patient_id") == user["id"]]
    if role in ("hospital_admin", "doctor", "ambulance_operator"):
        hid = user.get("hospital_id")
        if not hid:
            return ambs if role == "ambulance_operator" else []
        return [a for a in ambs if a.get("destination_hospital_id") == hid]
    return []


def _scoped_consultations(store: Dict[str, Any], user: Dict[str, Any]) -> List[Dict[str, Any]]:
    role = user["role"]
    items = store.get("consultations", [])
    if role == "platform_admin":
        return items
    if role == "patient":
        return [c for c in items if c.get("patient_id") == user["id"]]
    if role == "doctor":
        matched_doc_ids = {
            d["id"] for d in store.get("doctors", [])
            if d.get("name") == user.get("name") or d.get("hospital_id") == user.get("hospital_id")
        }
        return [c for c in items if c.get("doctor_id") in matched_doc_ids]
    return []


def _scoped_patient_list(items: List[Dict[str, Any]], user: Dict[str, Any], store: Dict[str, Any]) -> List[Dict[str, Any]]:
    role = user["role"]
    if role == "platform_admin":
        return items
    if role == "patient":
        return [x for x in items if x.get("patient_id") == user["id"]]
    if role == "doctor":
        hid = user.get("hospital_id")
        hosp_name = next((h["name"] for h in store.get("hospitals", []) if h["id"] == hid), None)
        return [
            x for x in items
            if x.get("doctor_name") == user.get("name") or (hosp_name and x.get("hospital_name") == hosp_name)
        ]
    return []


# --- App Initialization & Middleware ---

_PUBLIC_DEMO_ALLOWED_MUTATIONS = frozenset({
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/match"),
    ("POST", "/api/assistant"),
    ("POST", "/api/platform/assistant"),
    ("POST", "/api/plan-book/ambulance/estimate"),
})

app = FastAPI(
    title="PULSEROUTE API",
    description="Emergency Healthcare Coordination Platform API (Stage 0.2 Security Foundation)",
    version="0.2.0",
)

if PUBLIC_DEMO_MODE:
    @app.middleware("http")
    async def public_demo_read_only_guard(request: Request, call_next):
        """
        Default-deny write guard for public demonstration deployments.
        Prevents cross-visitor store pollution and blocks submission of real personal
        or medical information while keeping role login, read-only browsing, and stateless
        previews working cleanly.
        """
        method = request.method.upper()
        path = request.url.path.rstrip("/") or "/"
        if (
            method not in ("GET", "HEAD", "OPTIONS")
            and path.startswith("/api/")
            and (method, path) not in _PUBLIC_DEMO_ALLOWED_MUTATIONS
        ):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": (
                        "Public showcase is read-only to isolate visitors and prevent submission "
                        "of real personal or medical information. Run PULSEROUTE locally for the "
                        "full interactive demo."
                    )
                },
            )
        return await call_next(request)

app.state.limiter = limiter
install_qr_log_redaction()
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

cors_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:5175,http://127.0.0.1:5175,http://localhost:4173",
    ).split(",")
    if o.strip()
]

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
)


# --- Authentication & Authorization Dependencies (single source of truth via security.py) ---

def get_current_user(request: Request) -> Dict[str, Any]:
    verify_csrf_origin(request, cors_origins)
    token, _ = extract_token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    payload = decode_and_validate_token(token)
    if _is_pg():
        try:
            sess = _pg_repo().lookup_session_by_jti(payload["jti"])
            if not sess or sess["revoked_at"] is not None or not sess["user_is_active"]:
                raise HTTPException(status_code=401, detail="Session expired or revoked.")
            if sess["expires_at"] and sess["expires_at"] < datetime.now(timezone.utc):
                raise HTTPException(status_code=401, detail="Session expired.")
            profile = _pg_ops().get_user_profile(
                user_id=str(sess["user_id"]),
                role=sess["primary_role"],
                hospital_id=str(sess["hospital_id"]) if sess["hospital_id"] else None,
            )
            if not profile:
                raise HTTPException(status_code=401, detail="Account no longer exists.")
            return {**profile, "_jti": payload["jti"], "_exp": payload["exp"]}
        except HTTPException:
            raise
        except Exception as exc:
            _log_pg_error("get_current_user", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        user = next((u for u in store.get("users", []) if u["id"] == payload["sub"]), None)
    if not user:
        raise HTTPException(status_code=401, detail="Account no longer exists.")
    return {**sanitize_user(user), "_jti": payload["jti"], "_exp": payload["exp"]}


def require_permission(permission: str):
    def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if not has_permission(user["role"], permission):
            raise HTTPException(status_code=403, detail="Insufficient permissions for this action.")
        return user
    return _checker


def require_roles(*allowed_roles: str):
    def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient role privileges.")
        return user
    return _checker


# --- Pydantic Schemas ---

class LoginPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class RegisterPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=256)
    phone: str = Field(default="", max_length=32)
    age: Optional[int] = Field(default=None, ge=0, le=120)


class ProfileUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=32)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    blood_group: Optional[str] = Field(default=None, max_length=8)
    allergies: Optional[List[str]] = None
    conditions: Optional[List[str]] = None
    medications: Optional[List[str]] = None
    emergency_contacts: Optional[List[Dict[str, Any]]] = None


class MatchPayload(BaseModel):
    category: str = Field(..., min_length=1, max_length=64)
    lat: float = Field(default=DEFAULT_PATIENT_LOCATION["lat"], ge=-90, le=90)
    lng: float = Field(default=DEFAULT_PATIENT_LOCATION["lng"], ge=-180, le=180)
    required_speciality: Optional[str] = Field(default=None, max_length=120)


class HospitalCapacityUpdate(BaseModel):
    available_beds: Optional[int] = Field(default=None, ge=0, le=10000)
    total_beds: Optional[int] = Field(default=None, ge=0, le=10000)
    icu_available: Optional[int] = Field(default=None, ge=0, le=5000)
    icu_total: Optional[int] = Field(default=None, ge=0, le=5000)
    er_available: Optional[int] = Field(default=None, ge=0, le=1000)
    er_capacity: Optional[int] = Field(default=None, ge=0, le=1000)
    ventilators_available: Optional[int] = Field(default=None, ge=0, le=2000)
    doctors_on_duty: Optional[int] = Field(default=None, ge=0, le=2000)
    doctor_availability: Optional[str] = Field(default=None, max_length=200)
    specialities: Optional[List[str]] = None
    facilities: Optional[List[str]] = None
    equipment: Optional[List[str]] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    address: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=1000)


class EmergencyRequestCreate(BaseModel):
    patient_name: str = Field(..., min_length=2, max_length=120)
    age: int = Field(..., ge=0, le=120)
    contact_number: str = Field(..., min_length=6, max_length=32)
    location_label: str = Field(..., min_length=2, max_length=240)
    lat: float = Field(default=DEFAULT_PATIENT_LOCATION["lat"], ge=-90, le=90)
    lng: float = Field(default=DEFAULT_PATIENT_LOCATION["lng"], ge=-180, le=180)
    category: str = Field(..., min_length=1, max_length=64)
    required_speciality: Optional[str] = Field(default=None, max_length=120)
    description: str = Field(..., min_length=4, max_length=1500)
    medical_history: Optional[str] = Field(default="", max_length=1000)
    allergies: Optional[str] = Field(default="", max_length=500)
    emergency_contact: Optional[str] = Field(default="", max_length=200)
    selected_hospital_id: Optional[str] = Field(default=None, max_length=64)
    transport_mode: str = Field(default="ambulance", pattern="^(ambulance|self)$")
    match_score: Optional[int] = Field(default=None, ge=0, le=100)


class EmergencyDecisionPayload(BaseModel):
    decision: str = Field(..., pattern="^(accept|reject)$")
    reason: Optional[str] = Field(default="", max_length=500)


class AmbulanceCreatePayload(BaseModel):
    emergency_request_id: Optional[str] = Field(default=None, max_length=64)
    pickup_label: str = Field(..., min_length=2, max_length=240)
    pickup_lat: float = Field(default=DEFAULT_PATIENT_LOCATION["lat"], ge=-90, le=90)
    pickup_lng: float = Field(default=DEFAULT_PATIENT_LOCATION["lng"], ge=-180, le=180)
    destination_hospital_id: str = Field(..., min_length=2, max_length=64)
    vehicle_type: str = Field(default="Advanced Life Support (ALS) — Simulated", max_length=120)


class AmbulanceStatusPayload(BaseModel):
    status: str
    eta_mins: Optional[int] = Field(default=None, ge=0, le=240)
    current_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    current_lng: Optional[float] = Field(default=None, ge=-180, le=180)


class ConsultationCreatePayload(BaseModel):
    doctor_id: str = Field(..., min_length=2, max_length=64)
    reason: str = Field(..., min_length=3, max_length=800)
    preferred_time: str = Field(default="Tomorrow Morning", max_length=120)


class ConsentCreatePayload(BaseModel):
    purpose: str = Field(..., min_length=2, max_length=120)
    scope: List[str] = Field(default_factory=list, max_length=20)
    language: str = Field(default="en", max_length=16)
    policy_version: str = Field(default="v1", max_length=32)
    granted: bool = True


class ChangePasswordPayload(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=256)


class AssistantPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    context: Optional[Dict[str, Any]] = None


class SavedHospitalPayload(BaseModel):
    hospital_id: str = Field(..., min_length=2, max_length=64)


# --- Public Non-Sensitive Routes ---

@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "PULSEROUTE API",
        "app_env": APP_ENV,
        "storage_backend": STORAGE_BACKEND,
        "demo_mode": DEMO_MODE,
        "public_demo_mode": PUBLIC_DEMO_MODE,
        "read_only": PUBLIC_DEMO_MODE,
        "demo_reset_enabled": (not PUBLIC_DEMO_MODE) and DEMO_MODE and ALLOW_DEMO_RESET,
        "whatsapp_enabled": os.getenv("WHATSAPP_ENABLED", "false").strip().lower() == "true",
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "encryption_configured": bool(os.getenv("FIELD_ENCRYPTION_KEY", "").strip() and os.getenv("BLIND_INDEX_HMAC_KEY", "").strip()),
        "helpline": "112",
    }


@app.get("/api/catalog")
def public_catalog():
    """Public non-sensitive catalog only (NO user accounts, requests, records, or notifications)."""
    if _is_pg():
        try:
            hospitals = _pg_repo().list_hospitals(include_operational=False)
            doctors = _pg_repo().list_doctors()
        except Exception as exc:
            _log_pg_error("catalog", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {
            "categories": EMERGENCY_CATEGORIES,
            "default_location": DEFAULT_PATIENT_LOCATION,
            "hospitals": hospitals,
            "doctors": doctors,
            "meta": {"demo_mode": False, "helpline": "112", "storage_backend": "postgres"},
            "is_simulated": any(bool(h.get("is_simulated")) for h in hospitals) or any(bool(d.get("is_simulated")) for d in doctors),
        }
    with _LOCK:
        store = load_store()
    return {
        "categories": EMERGENCY_CATEGORIES,
        "default_location": DEFAULT_PATIENT_LOCATION,
        "hospitals": [project_hospital(h, include_operational=False) for h in store.get("hospitals", [])],
        "doctors": [project_doctor(d) for d in store.get("doctors", [])],
        "meta": {"demo_mode": DEMO_MODE, "public_demo_mode": PUBLIC_DEMO_MODE, "read_only": PUBLIC_DEMO_MODE, "helpline": "112", "storage_backend": "json"},
        "is_simulated": True,
    }


@app.get("/api/hospitals")
def list_hospitals(search: Optional[str] = Query(default=None), speciality: Optional[str] = Query(default=None)):
    if _is_pg():
        try:
            items = _pg_repo().list_hospitals(search=search, speciality=speciality, include_operational=False)
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {"hospitals": items, "count": len(items), "is_simulated": any(bool(h.get("is_simulated")) for h in items)}
    with _LOCK:
        store = load_store()
    items = store.get("hospitals", [])
    if search:
        q = search.lower()
        items = [
            h for h in items
            if q in h["name"].lower()
            or q in h["district"].lower()
            or any(q in s.lower() for s in h.get("specialities", []))
        ]
    if speciality:
        sp = speciality.lower()
        items = [h for h in items if any(sp in s.lower() for s in h.get("specialities", []))]
    safe_items = [project_hospital(h, include_operational=False) for h in items]
    return {"hospitals": safe_items, "count": len(safe_items), "is_simulated": True}


@app.get("/api/hospitals/{hospital_id}")
def get_hospital(hospital_id: str):
    if _is_pg():
        try:
            hospitals = _pg_repo().list_hospitals(include_operational=False)
            doctors = _pg_repo().list_doctors()
        except Exception as exc:
            _log_pg_error("catalog", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        for h in hospitals:
            if h["id"] == hospital_id:
                docs = [d for d in doctors if d["hospital_id"] == hospital_id]
                return {"hospital": h, "doctors": docs, "is_simulated": True}
        raise HTTPException(status_code=404, detail="Hospital not found.")
    with _LOCK:
        store = load_store()
    for h in store.get("hospitals", []):
        if h["id"] == hospital_id:
            docs = [project_doctor(d) for d in store.get("doctors", []) if d["hospital_id"] == hospital_id]
            return {"hospital": project_hospital(h, include_operational=False), "doctors": docs, "is_simulated": True}
    raise HTTPException(status_code=404, detail="Hospital not found.")


@app.get("/api/doctors")
def list_doctors():
    if _is_pg():
        try:
            docs = _pg_repo().list_doctors()
            return {"doctors": docs, "is_simulated": any(bool(d.get("is_simulated")) for d in docs)}
        except Exception as exc:
            _log_pg_error("list_doctors", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    return {"doctors": [project_doctor(d) for d in store.get("doctors", [])], "is_simulated": True}


@app.post("/api/match")
@limiter.limit("45/minute")
def match_hospitals_endpoint(request: Request, payload: MatchPayload):
    if _is_pg():
        try:
            hospitals = _pg_repo().list_hospitals(include_operational=True)
        except Exception as exc:
            _log_pg_error("match_hospitals", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    else:
        with _LOCK:
            store = load_store()
        hospitals = store.get("hospitals", [])
    # STRICT SAFETY RULE: New match searches never auto-confirm from past unrelated requests.
    return rank_hospitals(
        hospitals=hospitals,
        category_id=payload.category,
        lat=payload.lat,
        lng=payload.lng,
        required_speciality=payload.required_speciality,
        accepted_hospital_ids=[],
    )


@app.post("/api/assistant")
@limiter.limit("20/minute")
async def assistant_endpoint(request: Request, payload: AssistantPayload):
    return await generate_assistant_reply(payload.message, payload.context)


# --- Authentication Endpoints ---

@app.post("/api/auth/register")
@limiter.limit("10/minute")
def register(request: Request, response: Response, payload: RegisterPayload):
    if PUBLIC_DEMO_MODE:
        raise HTTPException(
            status_code=403,
            detail="Self-registration is disabled in public demo mode. Use the synthetic @showcase.demo accounts and do not enter real medical information.",
        )
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please provide a valid email address.")
    if _is_pg():
        try:
            existing = _pg_repo().lookup_user_for_login(email)
            if existing:
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            user = _pg_repo().register_patient(
                email=email,
                password_hash=hash_password(payload.password),
                full_name=payload.name.strip(),
                phone=payload.phone.strip(),
                age=payload.age,
            )
            session = create_access_token(user, request.headers.get("User-Agent", ""))
            _pg_repo().create_session_record(
                user_id=user["id"],
                role="patient",
                jti=session["jti"],
                expires_at=datetime.fromisoformat(session["expires_at"]),
                user_agent=request.headers.get("User-Agent", ""),
                ip=get_client_ip(request) if get_client_ip(request) != "unknown" else None,
            )
            set_session_cookie(response, session["token"], session["max_age"])
            return {"user": project_user(user), "token": session["token"], "expires_at": session["expires_at"]}
        except HTTPException:
            raise
        except Exception as exc:
            _log_pg_error("login", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        if any(u.get("email", "").lower() == email for u in store.get("users", [])):
            record_audit_event(
                "auth", "register", outcome="conflict",
                ip_address=get_client_ip(request),
                metadata={"reason": "duplicate_email"},
            )
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        user = {
            "id": f"user-pat-{uuid.uuid4().hex[:12]}",
            "email": email,
            "password_hash": hash_password(payload.password),
            "role": "patient",  # Self-registration is strictly least-privilege patient role
            "name": payload.name.strip(),
            "phone": payload.phone.strip(),
            "age": payload.age,
            "blood_group": "",
            "allergies": [],
            "conditions": [],
            "medications": [],
            "hospital_id": None,
            "emergency_contacts": [],
            "created_at": now_iso(),
        }
        store.setdefault("users", []).append(user)
        save_store(store)

    session = create_access_token(user, request.headers.get("User-Agent", ""))
    set_session_cookie(response, session["token"], session["max_age"])
    record_audit_event(
        "auth", "register", outcome="success",
        actor_id=user["id"], actor_role="patient",
        resource_type="user", resource_id=user["id"],
        ip_address=get_client_ip(request),
    )
    return {
        "user": sanitize_user(user),
        "token": session["token"],
        "expires_at": session["expires_at"],
    }


@app.post("/api/auth/login")
@limiter.limit("12/minute")
def login(request: Request, response: Response, payload: LoginPayload):
    email = payload.email.strip().lower()
    if _is_pg():
        try:
            user = _pg_repo().lookup_user_for_login(email)
            if not user or not user.get("is_active") or not verify_password(payload.password, user.get("password_hash") or ""):
                _pg_repo().record_audit(
                    event_id=f"evt-{uuid.uuid4().hex[:16]}",
                    event_type="auth",
                    action="login",
                    outcome="failure",
                    ip_address=get_client_ip(request) if get_client_ip(request) != "unknown" else None,
                    metadata={"reason": "invalid_credentials"},
                )
                raise HTTPException(status_code=401, detail="Invalid email or password.")
            session = create_access_token(user, request.headers.get("User-Agent", ""))
            client_ip = get_client_ip(request)
            safe_ip = client_ip if client_ip != "unknown" else None
            _pg_repo().create_session_and_audit(
                user_id=user["id"],
                role=user["role"],
                jti=session["jti"],
                expires_at=datetime.fromisoformat(session["expires_at"]),
                event_id=f"evt-{uuid.uuid4().hex[:16]}",
                user_agent=request.headers.get("User-Agent", ""),
                ip=safe_ip,
            )
            set_session_cookie(response, session["token"], session["max_age"])
            return {"user": project_user(user), "token": session["token"], "expires_at": session["expires_at"]}
        except HTTPException:
            raise
        except Exception as exc:
            _log_pg_error("login", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        user = next((u for u in store.get("users", []) if u.get("email", "").lower() == email), None)
        if not user:
            record_audit_event(
                "auth", "login", outcome="failure",
                ip_address=get_client_ip(request),
                metadata={"reason": "invalid_credentials"},
            )
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        stored_hash = user.get("password_hash")
        if not stored_hash or not is_argon2_hash(stored_hash):
            record_audit_event(
                "auth", "login", outcome="failure",
                actor_id=user["id"], actor_role=user["role"],
                ip_address=get_client_ip(request),
                metadata={"reason": "account_password_not_migrated"},
            )
            raise HTTPException(
                status_code=401,
                detail="Account credentials require Argon2id migration before login.",
            )

        if not verify_password(payload.password, stored_hash):
            record_audit_event(
                "auth", "login", outcome="failure",
                actor_id=user["id"], actor_role=user["role"],
                ip_address=get_client_ip(request),
                metadata={"reason": "invalid_password"},
            )
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        if password_needs_rehash(stored_hash):
            user["password_hash"] = hash_password(payload.password)
            save_store(store)

    session = create_access_token(user, request.headers.get("User-Agent", ""))
    set_session_cookie(response, session["token"], session["max_age"])
    record_audit_event(
        "auth", "login", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="session", resource_id=session["jti"][:12],
        ip_address=get_client_ip(request),
    )
    return {
        "user": sanitize_user(user),
        "token": session["token"],
        "expires_at": session["expires_at"],
    }


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            _pg_repo().revoke_session_by_jti(user_id=user["id"], role=user["role"], jti=user["_jti"])
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    revoke_session(user["_jti"], user.get("_exp"))
    clear_session_cookie(response)
    record_audit_event(
        "auth", "logout", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="session", resource_id=user["_jti"][:12],
        ip_address=get_client_ip(request),
    )
    return {"ok": True}


@app.get("/api/auth/me")
def get_me(user: Dict[str, Any] = Depends(get_current_user)):
    return {"user": {k: v for k, v in user.items() if not k.startswith("_")}}


@app.patch("/api/auth/me")
def update_me(
    request: Request,
    payload: ProfileUpdatePayload,
    user: Dict[str, Any] = Depends(require_permission("profile:update_own")),
):
    updates = payload.model_dump(exclude_none=True)
    if _is_pg():
        try:
            return {"user": _pg_ops().update_own_profile(user=user, updates=updates)}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        target = next((u for u in store.get("users", []) if u["id"] == user["id"]), None)
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        target.update(updates)
        target["updated_at"] = now_iso()
        save_store(store)
    record_audit_event(
        "profile", "update_own", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="user", resource_id=user["id"],
        ip_address=get_client_ip(request),
        metadata={"fields_updated": list(updates.keys())},
    )
    return {"user": sanitize_user(target)}


# --- Authenticated Scoped Bootstrap ---

@app.get("/api/bootstrap")
def bootstrap_state(request: Request, user: Dict[str, Any] = Depends(get_current_user)):
    """Strictly authenticated & scoped bootstrap — NEVER leaks other patients' PHI or user lists."""
    if _is_pg():
        try:
            clean_user = {k: v for k, v in user.items() if not k.startswith("_")}
            recs = _pg_ops().list_records(user=user)
            return {
                "user": clean_user,
                "categories": EMERGENCY_CATEGORIES,
                "default_location": DEFAULT_PATIENT_LOCATION,
                "hospitals": _pg_repo().list_hospitals(include_operational=user["role"] in ("hospital_admin", "platform_admin")),
                "doctors": _pg_repo().list_doctors(),
                "users": [clean_user],
                "emergency_requests": _pg_ops().list_emergency_requests(user=user),
                "ambulances": _pg_ops().list_ambulances(user=user),
                "notifications": _pg_ops().list_notifications(user=user),
                "consultations": [],
                "prescriptions": recs["prescriptions"],
                "appointments": recs["appointments"],
                "medical_documents": recs["medical_documents"],
                "saved_hospitals": _pg_repo().get_saved_hospitals(user=user),
                "meta": {"demo_mode": False, "helpline": "112", "storage_backend": "postgres"},
            }
        except Exception as exc:
            _log_pg_error("bootstrap", exc)
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    role = user["role"]
    safe_users = [sanitize_user(u) for u in store.get("users", [])] if role == "platform_admin" else [
        {k: v for k, v in user.items() if not k.startswith("_")}
    ]
    return {
        "user": {k: v for k, v in user.items() if not k.startswith("_")},
        "categories": EMERGENCY_CATEGORIES,
        "default_location": DEFAULT_PATIENT_LOCATION,
        "hospitals": [project_hospital(h, include_operational=role in ("hospital_admin", "platform_admin")) for h in store.get("hospitals", [])],
        "doctors": [project_doctor(d) for d in store.get("doctors", [])],
        "users": safe_users,
        "emergency_requests": _scoped_requests(store, user),
        "ambulances": _scoped_ambulances(store, user),
        "notifications": _scoped_notifications(store, user),
        "consultations": _scoped_consultations(store, user),
        "prescriptions": _scoped_patient_list(store.get("prescriptions", []), user, store),
        "appointments": _scoped_patient_list(store.get("appointments", []), user, store),
        "medical_documents": _scoped_patient_list(store.get("medical_documents", []), user, store),
        "saved_hospitals": get_user_saved_hospitals(store, user["id"]),
        "meta": {
            **store.get("meta", {"demo_mode": DEMO_MODE, "helpline": "112"}),
            "demo_mode": DEMO_MODE,
            "public_demo_mode": PUBLIC_DEMO_MODE,
            "read_only": PUBLIC_DEMO_MODE,
            "storage_backend": "json",
        },
    }


# --- Protected Hospital Management ---

@app.patch("/api/hospitals/{hospital_id}")
@limiter.limit("30/minute")
def update_hospital(
    request: Request,
    hospital_id: str,
    payload: HospitalCapacityUpdate,
    user: Dict[str, Any] = Depends(require_roles("hospital_admin", "platform_admin")),
):
    if user["role"] == "hospital_admin" and user.get("hospital_id") != hospital_id:
        record_audit_event(
            "hospital", "update_denied", outcome="forbidden",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="hospital", resource_id=hospital_id,
            ip_address=get_client_ip(request),
        )
        raise HTTPException(status_code=403, detail="You may only update your assigned hospital.")
    if _is_pg():
        try:
            updated = _pg_ops().update_hospital_capacity(user=user, raw_hospital_id=hospital_id, updates=payload.model_dump(exclude_none=True))
            if not updated:
                raise HTTPException(status_code=404, detail="Hospital not found or access denied.")
            return {"hospital": updated}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")

    with _LOCK:
        store = load_store()
        target = next((h for h in store.get("hospitals", []) if h["id"] == hospital_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Hospital not found.")
        updates = payload.model_dump(exclude_none=True)
        target.update(updates)
        target["updated_at"] = now_iso()
        target["updated_by"] = user["id"]
        push_notification(
            store,
            "platform_admin",
            f"Capacity Updated: {target['name']}",
            f"Beds: {target['available_beds']}/{target['total_beds']}, ICU: {target['icu_available']}/{target['icu_total']}, ER: {target['er_available']}/{target['er_capacity']}.",
            severity="info",
            hospital_id=hospital_id,
        )
        save_store(store)
    record_audit_event(
        "hospital", "update_capacity", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="hospital", resource_id=hospital_id,
        ip_address=get_client_ip(request),
        metadata={"fields_updated": list(updates.keys())},
    )
    return {"hospital": target}


# --- Protected Emergency Requests ---

@app.get("/api/emergency-requests")
def list_emergency_requests(request: Request, user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            reqs = _pg_ops().list_emergency_requests(user=user)
            return {"requests": reqs}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    reqs = _scoped_requests(store, user)
    record_audit_event(
        "emergency", "list", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="emergency_request",
        ip_address=get_client_ip(request),
        metadata={"count": len(reqs)},
    )
    return {"requests": reqs}


@app.get("/api/emergency-requests/{request_id}")
def get_emergency_request(request: Request, request_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            req = _pg_ops().get_emergency_request(user=user, display_code=request_id)
            if not req:
                raise HTTPException(status_code=404, detail="Emergency request not found.")
            return {"request": req}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    scoped = _scoped_requests(store, user)
    req = next((r for r in scoped if r["id"] == request_id), None)
    if not req:
        exists_any = any(r["id"] == request_id for r in store.get("emergency_requests", []))
        if exists_any:
            record_audit_event(
                "emergency", "read_denied", outcome="forbidden",
                actor_id=user["id"], actor_role=user["role"],
                resource_type="emergency_request", resource_id=request_id,
                ip_address=get_client_ip(request),
            )
            raise HTTPException(status_code=403, detail="Access denied to this emergency request.")
        raise HTTPException(status_code=404, detail="Emergency request not found.")
    return {"request": req}


@app.post("/api/emergency-requests")
@limiter.limit("15/minute")
def create_emergency_request(
    request: Request,
    payload: EmergencyRequestCreate,
    user: Dict[str, Any] = Depends(require_roles("patient", "platform_admin")),
):
    if _is_pg():
        try:
            idem = request.headers.get("Idempotency-Key")
            rec = _pg_ops().create_emergency_request(user=user, payload=payload.model_dump(), idempotency_key=idem)
            return {"request": rec}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == payload.selected_hospital_id), None)
        if payload.selected_hospital_id and not hosp:
            raise HTTPException(status_code=404, detail="Selected hospital not found.")
        req_id = f"REQ-2026-{uuid.uuid4().hex[:8].upper()}"
        record = {
            "id": req_id,
            "patient_id": user["id"],  # Bound strictly to authenticated identity
            **payload.model_dump(),
            "selected_hospital_name": hosp["name"] if hosp else "Not Selected Yet",
            "status": "Pending Hospital Confirmation" if hosp else "Submitted",
            "hospital_response_reason": None,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "is_simulated": True,
        }
        store.setdefault("emergency_requests", []).insert(0, record)

        push_notification(
            store,
            "patient",
            f"Emergency Request {req_id} Submitted",
            (
                f"Sent to {hosp['name']}. Status: Pending Hospital Confirmation. Call 112 for immediate dispatch."
                if hosp
                else f"Request {req_id} saved. Please select a clinically suitable hospital."
            ),
            severity="warning",
            recipient_id=user["id"],
        )
        if hosp:
            push_notification(
                store,
                "hospital_admin",
                f"Incoming {payload.category.title()} Emergency: {req_id}",
                f"New {payload.category} request awaiting confirmation at {hosp['name']}.",
                severity="critical",
                hospital_id=hosp["id"],
            )
        save_store(store)
    record_audit_event(
        "emergency", "create", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="emergency_request", resource_id=req_id,
        ip_address=get_client_ip(request),
        metadata={"category": payload.category, "hospital_id": payload.selected_hospital_id},
    )
    return {"request": record}


@app.post("/api/emergency-requests/{request_id}/decision")
@limiter.limit("30/minute")
def decide_emergency_request(
    request: Request,
    request_id: str,
    payload: EmergencyDecisionPayload,
    user: Dict[str, Any] = Depends(require_roles("hospital_admin", "platform_admin")),
):
    if _is_pg():
        if payload.decision == "reject" and not (payload.reason and payload.reason.strip()):
            raise HTTPException(status_code=400, detail="A reason is required when unable to accept a request.")
        try:
            res = _pg_ops().decide_emergency_request(user=user, display_code=request_id, decision=payload.decision, reason=payload.reason or "")
            if not res:
                raise HTTPException(status_code=404, detail="Emergency request not found or access denied.")
            return {"request": res}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        req = next((r for r in store.get("emergency_requests", []) if r["id"] == request_id), None)
        if not req:
            raise HTTPException(status_code=404, detail="Emergency request not found.")

        if user["role"] == "hospital_admin" and req.get("selected_hospital_id") != user.get("hospital_id"):
            record_audit_event(
                "emergency", "decision_denied", outcome="forbidden",
                actor_id=user["id"], actor_role=user["role"],
                resource_type="emergency_request", resource_id=request_id,
                ip_address=get_client_ip(request),
            )
            raise HTTPException(status_code=403, detail="You may only respond to requests for your assigned hospital.")

        if payload.decision == "reject" and not (payload.reason and payload.reason.strip()):
            raise HTTPException(status_code=400, detail="A reason is required when unable to accept a request.")

        req["status"] = "Accepted" if payload.decision == "accept" else "Rejected"
        req["hospital_response_reason"] = (payload.reason or "").strip() or (
            "Emergency bay & specialist team alerted (Demo confirmation)." if payload.decision == "accept" else ""
        )
        req["hospital_responded_by"] = user["id"]
        req["hospital_responded_at"] = now_iso()
        req["updated_at"] = now_iso()
        req.setdefault("status_history", []).append({
            "status": req["status"],
            "at": req["updated_at"],
            "note": req["hospital_response_reason"],
        })

        hosp_name = req.get("selected_hospital_name", "Hospital")
        push_notification(
            store,
            "patient",
            f"Hospital {'Confirmed' if payload.decision == 'accept' else 'Unable to Accept'}: {hosp_name}",
            f"Request {request_id} {req['status']}. Note: {req['hospital_response_reason']}",
            severity="success" if payload.decision == "accept" else "critical",
            recipient_id=req.get("patient_id"),
        )
        # Notify ambulance operators on hospital acceptance
        if payload.decision == "accept":
            push_notification(
                store,
                "ambulance_operator",
                f"Request Accepted — Ready for Dispatch: {request_id}",
                f"{hosp_name} accepted {request_id} ({req.get('location_label', '')}). Demo only — not live dispatch.",
                severity="info",
                hospital_id=req.get("selected_hospital_id"),
            )
        # Notify consented active Family Circle members (respects revocation & expiry)
        now_dt = datetime.now(timezone.utc)
        for mem in store.get("family_memberships", []):
            if mem.get("status") != "active" or mem.get("owner_patient_id") != req.get("patient_id"):
                continue
            member_uid = mem.get("member_user_id")
            if not member_uid:
                continue
            perms = mem.get("permissions") or {}
            can_notify = False
            for sc in ("emergency_status", "emergency_notifications"):
                pm = perms.get(sc)
                if not pm or not pm.get("granted") or pm.get("revoked_at"):
                    continue
                exp = pm.get("expires_at")
                if exp:
                    try:
                        if datetime.fromisoformat(str(exp).replace("Z", "+00:00")) <= now_dt:
                            continue
                    except ValueError:
                        continue
                can_notify = True
                break
            if can_notify:
                push_notification(
                    store,
                    "patient",
                    f"Family Update: {hosp_name} {req['status']}",
                    f"Shared request {request_id} was {req['status'].lower()} (simulated demo update).",
                    severity="success" if payload.decision == "accept" else "critical",
                    recipient_id=member_uid,
                )
        save_store(store)
    record_audit_event(
        "emergency", f"decision_{payload.decision}", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="emergency_request", resource_id=request_id,
        ip_address=get_client_ip(request),
        metadata={"hospital_id": req.get("selected_hospital_id"), "decision": payload.decision},
    )
    return {"request": req}


# --- Protected Ambulance Endpoints ---

@app.get("/api/ambulances")
def list_ambulances(user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            return {"ambulances": _pg_ops().list_ambulances(user=user), "is_simulated": True}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    return {"ambulances": _scoped_ambulances(store, user), "is_simulated": True}


@app.post("/api/ambulances")
@limiter.limit("15/minute")
def create_ambulance(
    request: Request,
    payload: AmbulanceCreatePayload,
    user: Dict[str, Any] = Depends(require_roles("patient", "platform_admin")),
):
    if _is_pg():
        try:
            amb = _pg_ops().create_ambulance(user=user, payload=payload.model_dump())
            return {"ambulance": amb}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == payload.destination_hospital_id), None)
        if not hosp:
            raise HTTPException(status_code=404, detail="Destination hospital not found.")
        if payload.emergency_request_id:
            req_obj = next((r for r in store.get("emergency_requests", []) if r["id"] == payload.emergency_request_id), None)
            if not req_obj or (user["role"] == "patient" and req_obj.get("patient_id") != user["id"]):
                raise HTTPException(status_code=403, detail="Emergency request not accessible.")
        amb_id = f"AMB-SIM-{uuid.uuid4().hex[:6].upper()}"
        mid_lat = (payload.pickup_lat + hosp["lat"]) / 2
        mid_lng = (payload.pickup_lng + hosp["lng"]) / 2
        amb = {
            "id": amb_id,
            "emergency_request_id": payload.emergency_request_id,
            "patient_id": user["id"],
            "pickup_label": payload.pickup_label,
            "pickup_lat": payload.pickup_lat,
            "pickup_lng": payload.pickup_lng,
            "destination_hospital_id": hosp["id"],
            "destination_hospital_name": hosp["name"],
            "status": "Request submitted",
            "unit_code": f"PR-ALS-{uuid.uuid4().hex[:4].upper()} (Simulated)",
            "vehicle_type": payload.vehicle_type,
            "driver_name": "Sample Driver (Demo)",
            "driver_phone": "+91 00000 00108 (Demo)",
            "paramedic_name": "Sample EMT (Demo)",
            "current_lat": round(mid_lat + 0.006, 5),
            "current_lng": round(mid_lng - 0.004, 5),
            "eta_mins": 7,
            "is_simulated": True,
            "updated_at": now_iso(),
        }
        store.setdefault("ambulances", []).insert(0, amb)
        push_notification(
            store,
            "patient",
            f"Simulated Ambulance Request {amb_id}",
            f"Pickup: {payload.pickup_label} → {hosp['name']}. Demo only — call 112 for real dispatch.",
            severity="info",
            recipient_id=user["id"],
        )
        save_store(store)
    record_audit_event(
        "ambulance", "create", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="ambulance", resource_id=amb_id,
        ip_address=get_client_ip(request),
    )
    return {"ambulance": amb}


@app.patch("/api/ambulances/{amb_id}")
@limiter.limit("30/minute")
def update_ambulance_status(
    request: Request,
    amb_id: str,
    payload: AmbulanceStatusPayload,
    user: Dict[str, Any] = Depends(get_current_user),
):
    valid_statuses = [
        "Request submitted",
        "Awaiting ambulance confirmation",
        "Ambulance assigned",
        "Ambulance on the way",
        "Patient picked up",
        "Arrived at hospital",
    ]
    if payload.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status. Choose from {valid_statuses}")
    if _is_pg():
        try:
            amb = _pg_ops().update_ambulance_status(user=user, amb_code=amb_id, status_label=payload.status, eta_mins=payload.eta_mins)
            if not amb:
                raise HTTPException(status_code=404, detail="Ambulance request not found or access denied.")
            return {"ambulance": amb}
        except HTTPException:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        amb = next((a for a in store.get("ambulances", []) if a["id"] == amb_id), None)
        if not amb:
            raise HTTPException(status_code=404, detail="Ambulance request not found.")
        allowed = (
            user["role"] == "platform_admin"
            or (user["role"] == "patient" and amb.get("patient_id") == user["id"])
            or (user["role"] in ("hospital_admin", "ambulance_operator") and (not user.get("hospital_id") or amb.get("destination_hospital_id") == user.get("hospital_id")))
        )
        if not allowed:
            raise HTTPException(status_code=403, detail="Access denied to this ambulance request.")
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == amb["destination_hospital_id"]), None)
        amb["status"] = payload.status
        amb["gps_source"] = "simulated_demo"
        amb["live_tracking_connected"] = False
        p_lat, p_lng = amb["pickup_lat"], amb["pickup_lng"]
        h_lat, h_lng = (hosp["lat"], hosp["lng"]) if hosp else (p_lat + 0.02, p_lng + 0.02)
        if payload.current_lat is not None and payload.current_lng is not None:
            amb["current_lat"] = round(payload.current_lat, 5)
            amb["current_lng"] = round(payload.current_lng, 5)
            if payload.eta_mins is not None:
                amb["eta_mins"] = payload.eta_mins
        elif payload.status == "Ambulance on the way":
            amb["current_lat"] = round((p_lat * 0.7) + (h_lat * 0.3), 5)
            amb["current_lng"] = round((p_lng * 0.7) + (h_lng * 0.3), 5)
            amb["eta_mins"] = payload.eta_mins if payload.eta_mins is not None else 4
        elif payload.status == "Patient picked up":
            amb["current_lat"] = round((p_lat + h_lat) / 2, 5)
            amb["current_lng"] = round((p_lng + h_lng) / 2, 5)
            amb["eta_mins"] = payload.eta_mins if payload.eta_mins is not None else 6
        elif payload.status == "Arrived at hospital":
            amb["current_lat"] = h_lat
            amb["current_lng"] = h_lng
            amb["eta_mins"] = 0
        elif payload.eta_mins is not None:
            amb["eta_mins"] = payload.eta_mins
        amb["updated_at"] = now_iso()
        save_store(store)
    record_audit_event(
        "ambulance", "status_update", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="ambulance", resource_id=amb_id,
        ip_address=get_client_ip(request),
        metadata={"status": payload.status},
    )
    return {"ambulance": amb}


# --- Protected Consultations & Medical Records ---

@app.get("/api/consultations")
def list_consultations(user: Dict[str, Any] = Depends(get_current_user)):
    with _LOCK:
        store = load_store()
    return {"consultations": _scoped_consultations(store, user)}


@app.post("/api/consultations")
@limiter.limit("15/minute")
def create_consultation(
    request: Request,
    payload: ConsultationCreatePayload,
    user: Dict[str, Any] = Depends(require_roles("patient", "platform_admin")),
):
    if _is_pg():
        try:
            item = _pg_ops().create_consultation(user=user, payload=payload.model_dump(), idempotency_key=request.headers.get("Idempotency-Key"))
            return {"consultation": item}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        doc = next((d for d in store.get("doctors", []) if d["id"] == payload.doctor_id), None)
        if not doc:
            raise HTTPException(status_code=404, detail="Doctor not found.")
        item = {
            "id": f"CONS-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "patient_name": user["name"],
            "doctor_id": doc["id"],
            "doctor_name": doc["name"],
            "speciality": doc["speciality"],
            "hospital_name": doc["hospital_name"],
            "reason": payload.reason,
            "preferred_time": payload.preferred_time,
            "status": "Requested (Demo)",
            "created_at": now_iso(),
            "is_simulated": True,
        }
        store.setdefault("consultations", []).insert(0, item)
        store.setdefault("appointments", []).insert(0, {
            "id": f"APT-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "doctor_id": doc["id"],
            "doctor_name": doc["name"],
            "speciality": doc["speciality"],
            "hospital_name": doc["hospital_name"],
            "date_time": payload.preferred_time,
            "mode": "Follow-Up / Tele-Consult",
            "status": "Requested (Demo)",
            "notes": payload.reason,
            "is_simulated": True,
        })
        push_notification(
            store,
            "doctor",
            f"New Consultation Request: {item['id']}",
            f"Appointment requested for {payload.preferred_time}.",
            severity="info",
            hospital_id=doc.get("hospital_id"),
        )
        save_store(store)
    record_audit_event(
        "consultation", "create", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="consultation", resource_id=item["id"],
        ip_address=get_client_ip(request),
    )
    return {"consultation": item}


@app.get("/api/records")
def list_medical_records(request: Request, user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            return _pg_ops().list_records(user=user)
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    data = {
        "prescriptions": _scoped_patient_list(store.get("prescriptions", []), user, store),
        "appointments": _scoped_patient_list(store.get("appointments", []), user, store),
        "medical_documents": _scoped_patient_list(store.get("medical_documents", []), user, store),
    }
    record_audit_event(
        "medical_record", "read", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="medical_records",
        ip_address=get_client_ip(request),
    )
    return data


# --- Protected Notifications (query-string role IGNORED!) ---

@app.get("/api/notifications")
def list_notifications(user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            return {"notifications": _pg_ops().list_notifications(user=user)}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    return {"notifications": _scoped_notifications(store, user)}


@app.post("/api/notifications/mark-read")
def mark_notifications_read(user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            _pg_ops().mark_notifications_read(user=user)
            return {"ok": True}
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        visible_ids = {n["id"] for n in _scoped_notifications(store, user)}
        for n in store.get("notifications", []):
            if n["id"] in visible_ids:
                n["is_read"] = True
        save_store(store)
    return {"ok": True}


# --- Per-User Saved Hospitals ---

@app.post("/api/saved-hospitals/toggle")
def toggle_saved_hospital(
    payload: SavedHospitalPayload,
    user: Dict[str, Any] = Depends(get_current_user),
):
    if _is_pg():
        try:
            saved, action = _pg_ops().toggle_saved_hospital(user=user, raw_hospital_id=payload.hospital_id)
            return {"saved_hospitals": saved, "action": action}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
        if not any(h["id"] == payload.hospital_id for h in store.get("hospitals", [])):
            raise HTTPException(status_code=404, detail="Hospital not found.")
        by_user = store.setdefault("saved_hospitals_by_user", {})
        current = list(by_user.get(user["id"], get_user_saved_hospitals(store, user["id"])))
        if payload.hospital_id in current:
            current.remove(payload.hospital_id)
            action = "removed"
        else:
            current.append(payload.hospital_id)
            action = "saved"
        by_user[user["id"]] = current
        save_store(store)
    return {"saved_hospitals": current, "action": action}


@app.post("/api/auth/change-password")
@limiter.limit("8/minute")
def change_password(
    request: Request,
    payload: ChangePasswordPayload,
    user: Dict[str, Any] = Depends(get_current_user),
):
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=400, detail="New password must differ from current password.")
    if _is_pg():
        try:
            auth_user = _pg_repo().lookup_user_for_login(user["email"])
            if not auth_user or not verify_password(payload.current_password, auth_user.get("password_hash") or ""):
                raise HTTPException(status_code=401, detail="Current password is incorrect.")
            new_hash = hash_password(payload.new_password)
            _pg_repo().change_password(user_id=user["id"], role=user["role"], new_password_hash=new_hash)
            _pg_repo().record_audit(
                event_id=f"evt-{uuid.uuid4().hex[:16]}",
                event_type="auth",
                action="change_password",
                outcome="success",
                actor_user_id=user["id"],
                actor_role=user["role"],
                subject_user_id=user["id"],
                resource_type="user",
                resource_id=user["id"],
                ip_address=get_client_ip(request),
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {"ok": True}

    with _LOCK:
        store = load_store()
        target = next((u for u in store.get("users", []) if u["id"] == user["id"]), None)
        if not target or not verify_password(payload.current_password, target.get("password_hash") or ""):
            record_audit_event(
                "auth", "change_password", outcome="failure",
                actor_id=user["id"], actor_role=user["role"],
                resource_type="user", resource_id=user["id"],
                ip_address=get_client_ip(request),
            )
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
        target["password_hash"] = hash_password(payload.new_password)
        target["updated_at"] = now_iso()
        save_store(store)
    record_audit_event(
        "auth", "change_password", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="user", resource_id=user["id"],
        ip_address=get_client_ip(request),
    )
    return {"ok": True}


# --- Consent Management (DPDP Append-Only Proof History) ---

@app.get("/api/consents")
def list_consents(user: Dict[str, Any] = Depends(get_current_user)):
    if _is_pg():
        try:
            return _pg_repo().list_consents(user=user)
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    items = [c for c in store.get("consents", []) if c.get("user_id") == user["id"]]
    return build_consent_summary(items)


@app.post("/api/consents")
def record_consent(
    request: Request,
    payload: ConsentCreatePayload,
    user: Dict[str, Any] = Depends(get_current_user),
):
    event_type = "granted" if payload.granted else "withdrawn"
    if _is_pg():
        try:
            consent = _pg_repo().append_consent_event(
                user=user,
                purpose=payload.purpose,
                scope=payload.scope,
                language=payload.language,
                policy_version=payload.policy_version,
                event_type=event_type,
            )
            _pg_repo().record_audit(
                event_id=f"evt-{uuid.uuid4().hex[:16]}",
                event_type="consent",
                action=event_type,
                outcome="success",
                actor_user_id=user["id"],
                actor_role=user["role"],
                subject_user_id=user["id"],
                resource_type="consent",
                resource_id=consent["id"],
                ip_address=get_client_ip(request),
                metadata={"purpose": payload.purpose, "scope": payload.scope},
            )
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {"consent": consent}

    consent = project_consent_event({
        "id": f"CNS-{uuid.uuid4().hex[:10].upper()}",
        "user_id": user["id"],
        "purpose": payload.purpose,
        "scope": payload.scope,
        "language": payload.language,
        "policy_version": payload.policy_version,
        "event_type": event_type,
        "channel": "web_portal",
        "created_at": now_iso(),
    })
    with _LOCK:
        store = load_store()
        store.setdefault("consents", []).insert(0, consent)
        save_store(store)
    record_audit_event(
        "consent", event_type, outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="consent", resource_id=consent["id"],
        ip_address=get_client_ip(request),
        metadata={"purpose": payload.purpose, "scope": payload.scope},
    )
    return {"consent": consent}


@app.post("/api/consents/{consent_id}/withdraw")
def withdraw_consent(
    request: Request,
    consent_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    if _is_pg():
        try:
            summary = _pg_repo().list_consents(user=user)
            target = next((c for c in summary["history"] if c["id"] == consent_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Consent record not found.")
            withdrawn_event = _pg_repo().append_consent_event(
                user=user,
                purpose=target["purpose"],
                scope=target["scope"],
                language=target.get("language", "en"),
                policy_version=target.get("policy_version", "v1"),
                event_type="withdrawn",
            )
            _pg_repo().record_audit(
                event_id=f"evt-{uuid.uuid4().hex[:16]}",
                event_type="consent",
                action="withdrawn",
                outcome="success",
                actor_user_id=user["id"],
                actor_role=user["role"],
                subject_user_id=user["id"],
                resource_type="consent",
                resource_id=withdrawn_event["id"],
                ip_address=get_client_ip(request),
                metadata={"purpose": target["purpose"], "supersedes": consent_id},
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {"consent": withdrawn_event}

    with _LOCK:
        store = load_store()
        target = next((c for c in store.get("consents", []) if c["id"] == consent_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Consent record not found.")
        if target.get("user_id") != user["id"]:
            raise HTTPException(status_code=403, detail="Cannot withdraw another user's consent.")
        # Append-only semantics: append a NEW 'withdrawn' event instead of overwriting history!
        withdrawn_event = project_consent_event({
            "id": f"CNS-{uuid.uuid4().hex[:10].upper()}",
            "user_id": user["id"],
            "purpose": target["purpose"],
            "scope": target.get("scope", []),
            "language": target.get("language", "en"),
            "policy_version": target.get("policy_version", "v1"),
            "event_type": "withdrawn",
            "channel": "web_portal",
            "created_at": now_iso(),
        })
        store.setdefault("consents", []).insert(0, withdrawn_event)
        save_store(store)
    record_audit_event(
        "consent", "withdrawn", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="consent", resource_id=withdrawn_event["id"],
        ip_address=get_client_ip(request),
        metadata={"purpose": target["purpose"], "supersedes": consent_id},
    )
    return {"consent": withdrawn_event}


# --- Platform Admin Endpoints (strict server-side role check) ---

@app.get("/api/admin/overview")
def admin_overview(
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("platform_admin")),
):
    if _is_pg():
        try:
            return _pg_ops().admin_overview(user=user)
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")
    with _LOCK:
        store = load_store()
    hospitals = store.get("hospitals", [])
    reqs = store.get("emergency_requests", [])
    record_audit_event(
        "admin", "view_overview", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        resource_type="admin_overview",
        ip_address=get_client_ip(request),
    )
    return {
        "stats": {
            "total_hospitals": len(hospitals),
            "total_beds": sum(h["total_beds"] for h in hospitals),
            "available_beds": sum(h["available_beds"] for h in hospitals),
            "total_icu": sum(h["icu_total"] for h in hospitals),
            "available_icu": sum(h["icu_available"] for h in hospitals),
            "total_er_open": sum(h["er_available"] for h in hospitals),
            "requests_total": len(reqs),
            "requests_pending": len([r for r in reqs if "Pending" in r["status"]]),
            "requests_accepted": len([r for r in reqs if r["status"] == "Accepted"]),
            "requests_rejected": len([r for r in reqs if r["status"] == "Rejected"]),
            "active_ambulances": len(store.get("ambulances", [])),
            "doctors_listed": len(store.get("doctors", [])),
        },
        "is_simulated": not IS_PRODUCTION,
    }


@app.get("/api/audit-logs")
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=5000),
    action: Optional[str] = Query(default=None, max_length=64),
    outcome: Optional[str] = Query(default=None, max_length=32),
    actor: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[str] = Query(default=None, max_length=64),
    date_to: Optional[str] = Query(default=None, max_length=64),
    q: Optional[str] = Query(default=None, max_length=120),
    user: Dict[str, Any] = Depends(require_roles("platform_admin")),
):
    if _is_pg():
        try:
            return _pg_repo().list_audit_logs(
                user=user,
                limit=limit,
                offset=offset,
                action=action,
                outcome=outcome,
                actor=actor,
                date_from=date_from,
                date_to=date_to,
                search=q,
            )
        except Exception:
            raise HTTPException(status_code=503, detail="Database service unavailable.")

    raw_events = [project_audit_event(e) for e in read_audit_events(limit=500)]
    filtered = raw_events
    if action:
        act_l = action.strip().lower()
        filtered = [e for e in filtered if (e.get("action") or "").lower() == act_l]
    if outcome:
        out_l = outcome.strip().lower()
        filtered = [e for e in filtered if (e.get("outcome") or "").lower() == out_l]
    if actor:
        actor_l = actor.strip().lower()
        filtered = [
            e for e in filtered
            if actor_l in (e.get("actor_id") or "").lower()
            or actor_l in (e.get("actor_role") or "").lower()
        ]
    if date_from:
        filtered = [e for e in filtered if str(e.get("timestamp") or "") >= date_from]
    if date_to:
        filtered = [e for e in filtered if str(e.get("timestamp") or "") <= date_to + "T23:59:59Z"]
    if q:
        ql = q.strip().lower()
        filtered = [
            e for e in filtered
            if ql in (e.get("event_type") or "").lower()
            or ql in (e.get("action") or "").lower()
            or ql in (e.get("resource_type") or "").lower()
            or ql in (e.get("resource_id") or "").lower()
        ]
    total = len(filtered)
    page = filtered[offset:offset + limit]
    return {"events": page, "total": total, "limit": limit, "offset": offset}


@app.post("/api/demo/reset")
def reset_demo_data(
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("platform_admin")),
):
    if _is_pg():
        raise HTTPException(
            status_code=403,
            detail="Demo reset is disabled in PostgreSQL mode to prevent destructive database wipes.",
        )
    if PUBLIC_DEMO_MODE or IS_PRODUCTION or not ALLOW_DEMO_RESET:
        record_audit_event(
            "admin", "demo_reset_blocked", outcome="forbidden",
            actor_id=user["id"], actor_role=user["role"],
            ip_address=get_client_ip(request),
        )
        raise HTTPException(
            status_code=403,
            detail="Demo reset is disabled in public/production demo mode.",
        )
    with _LOCK:
        store = build_initial_store()
        save_store(store)
    record_audit_event(
        "admin", "demo_reset", outcome="success",
        actor_id=user["id"], actor_role=user["role"],
        ip_address=get_client_ip(request),
    )
    return {"ok": True, "message": "Development store reset to initial sample state."}


# --- Plan & Book Router (Non-Emergency Scheduled Ambulance + Doctor Appointments) ---
from app.routers.plan_book import create_plan_book_router
from app.routers.coordination import create_coordination_router
from app.routers.family_care import create_family_care_router
from app.routers.services_afford import create_services_afford_router

app.include_router(
    create_plan_book_router(
        load_store=load_store,
        save_store=save_store,
        push_notification=push_notification,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
    )
)

# --- Emergency Coordination, Readiness, Ambulance Ops & Control Centre Router (Batch 03) ---
app.include_router(
    create_coordination_router(
        load_store=load_store,
        save_store=save_store,
        push_notification=push_notification,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
    )
)

# --- Family Circle, Medical Records, PULSE PASS & PULSE BRIDGE Router (Batch 04) ---
app.include_router(
    create_family_care_router(
        load_store=load_store,
        save_store=save_store,
        push_notification=push_notification,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
        limiter=limiter,
    )
)

# --- Prescriptions, Recovery, Pharmacy, Labs, Blood & Affordability Router (Batch 05) ---
app.include_router(
    create_services_afford_router(
        load_store=load_store,
        save_store=save_store,
        push_notification=push_notification,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
    )
)

# --- Batch 06: Safe Navigation Assistant, Preferences, Offline Sync & Help Centre ---
from app.routers.platform_support import create_platform_support_router

app.include_router(
    create_platform_support_router(
        load_store=load_store,
        save_store=save_store,
        push_notification=push_notification,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
    )
)

# --- Production Onboarding & Admin Verification Router ---
from app.routers.onboarding import create_onboarding_router

app.include_router(
    create_onboarding_router(
        load_store=load_store,
        save_store=save_store,
        get_current_user=get_current_user,
        record_audit_event=record_audit_event,
        is_postgres=_is_pg,
    )
)

# --- Same-Origin Built React SPA Serving (Public Demo / Single-Service Deploy) ---
_DEFAULT_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
FRONTEND_DIST_DIR = Path(os.getenv("FRONTEND_DIST_DIR") or _DEFAULT_FRONTEND_DIST).resolve()
if (FRONTEND_DIST_DIR / "index.html").is_file():
    _assets_dir = FRONTEND_DIST_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        # Never swallow unknown /api/* routes into index.html
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        if full_path:
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if candidate.is_relative_to(FRONTEND_DIST_DIR) and candidate.is_file():
                resp = FileResponse(candidate)
                if full_path == "sw.js":
                    resp.headers["Cache-Control"] = "no-cache"
                return resp
        resp = FileResponse(FRONTEND_DIST_DIR / "index.html")
        if full_path.startswith("emergency-pass/"):
            resp.headers["Cache-Control"] = "no-store, private"
            resp.headers["Referrer-Policy"] = "no-referrer"
        return resp
