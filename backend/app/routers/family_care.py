"""
PULSEROUTE Family Circle, Medical Records, PULSE PASS & PULSE BRIDGE Router (Batch 04).

Covers Parts B, C, and D:
- Part B: Family Circle management, independent account invitations (hashed opaque tokens),
  and 8 granular caregiver consent scopes with expiry, revocation, and audit trails.
- Part C: Personal medical record management with protected private local storage
  (outside frontend/public/), strict upload type/size/path-traversal validation,
  patient-entered vs provider-verified health profile distinction, and consultation history.
- Part D: PULSE PASS (cryptographically random opaque QR tokens, SHA-256 hash stored ONLY,
  authenticated resolution with expiry/revocation/scope enforcement & access log) and
  PULSE BRIDGE (structured SBAR emergency handover packets & authorized ER acknowledgement).

Fail-closed note: When STORAGE_BACKEND=postgres is active, endpoints explicitly return
HTTP 503 until Alembic revision 0008 SQL adapters are wired — zero silent JSON fallback.
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

_FC_LOCK = threading.Lock()

PRIVATE_DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "private_documents"
ALLOWED_DOC_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".txt"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

DOCUMENT_CATEGORIES = (
    "Prescriptions",
    "Laboratory reports",
    "Discharge summaries",
    "Consultation notes",
    "Vaccination records",
    "Other medical documents",
)

GRANULAR_SCOPES = (
    "emergency_status",
    "ambulance_tracking",
    "hospital_destination",
    "appointments",
    "medical_records",
    "medication_reminders",
    "recovery_updates",
    "emergency_notifications",
)

PASS_ALLOWED_SCOPES = (
    "blood_group",
    "allergies",
    "current_medications",
    "conditions",
    "emergency_contacts",
    "accessibility_requirements",
)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _is_perm_active(perm: dict[str, Any] | None) -> bool:
    if not perm or not perm.get("granted") or perm.get("revoked_at"):
        return False
    exp = perm.get("expires_at")
    if exp:
        try:
            if datetime.fromisoformat(str(exp).replace("Z", "+00:00")) <= datetime.now(timezone.utc):
                return False
        except ValueError:
            return False
    return True


def has_caregiver_scope(
    store: dict[str, Any], viewer_id: str, patient_id: str, scope: str
) -> bool:
    """Backend enforcement: verify active membership + active non-expired granular permission."""
    if viewer_id == patient_id:
        return True
    for mem in store.get("family_memberships", []):
        if mem.get("status") != "active":
            continue
        if mem.get("member_user_id") != viewer_id:
            continue
        circle = next(
            (c for c in store.get("family_circles", []) if c["id"] == mem.get("circle_id")),
            None,
        )
        if not circle or circle.get("owner_patient_id") != patient_id:
            continue
        perm = mem.get("permissions", {}).get(scope)
        if _is_perm_active(perm):
            return True
    return False


def _build_pass_emergency_summary(
    store: dict[str, Any],
    patient: dict[str, Any],
    allowed_scopes: list[str],
) -> dict[str, Any]:
    """Build strictly consent-scoped emergency summary without exposing full records."""
    scope_set = set(allowed_scopes or [])
    summary: dict[str, Any] = {
        "patient_display_name": patient.get("name") or "Patient",
    }
    if "blood_group" in scope_set:
        summary["blood_group"] = patient.get("blood_group") or None
    if "allergies" in scope_set:
        raw = patient.get("allergies")
        summary["allergies"] = list(raw) if isinstance(raw, list) else ([str(raw)] if raw else [])
    if "current_medications" in scope_set or "medications" in scope_set:
        raw = patient.get("current_medications")
        if raw is None:
            raw = patient.get("medications")
        summary["current_medications"] = list(raw) if isinstance(raw, list) else ([str(raw)] if raw else [])
    if "conditions" in scope_set:
        raw = patient.get("conditions")
        summary["conditions"] = list(raw) if isinstance(raw, list) else ([str(raw)] if raw else [])
    if "accessibility_requirements" in scope_set:
        raw = patient.get("accessibility_requirements")
        summary["accessibility_requirements"] = list(raw) if isinstance(raw, list) else ([str(raw)] if raw else [])
    if "emergency_contacts" in scope_set:
        contacts: list[dict[str, str]] = []
        seen_phones: set[str] = set()
        # 1) Authorized active family circle members with emergency notification/status consent
        patient_id = patient.get("id")
        circle_ids = {
            c.get("id")
            for c in store.get("family_circles", [])
            if c.get("owner_patient_id") == patient_id
        }
        users_by_id = {u.get("id"): u for u in store.get("users", [])}
        for mem in store.get("family_memberships", []):
            if mem.get("status") != "active" or mem.get("circle_id") not in circle_ids:
                continue
            perms = mem.get("permissions") or {}
            if not (
                _is_perm_active(perms.get("emergency_status"))
                or _is_perm_active(perms.get("emergency_notifications"))
            ):
                continue
            member_user = users_by_id.get(mem.get("member_user_id"))
            phone = (member_user.get("phone") if member_user else None) or mem.get("phone")
            if not phone:
                continue
            phone_key = re.sub(r"\D+", "", str(phone))
            if phone_key in seen_phones:
                continue
            seen_phones.add(phone_key)
            contacts.append({
                "name": str(mem.get("member_name") or (member_user.get("name") if member_user else "Family Contact")),
                "relation": str(mem.get("relationship") or "Authorized Family Member"),
                "phone": str(phone),
                "source": "authorized_family",
            })
        # 2) Patient-designated emergency contacts (strip internal IDs & notification flags)
        for ec in (patient.get("emergency_contacts") or []):
            if not isinstance(ec, dict):
                continue
            phone = ec.get("phone")
            if not phone:
                continue
            phone_key = re.sub(r"\D+", "", str(phone))
            if phone_key in seen_phones:
                continue
            seen_phones.add(phone_key)
            contacts.append({
                "name": str(ec.get("name") or "Emergency Contact"),
                "relation": str(ec.get("relation") or "Contact"),
                "phone": str(phone),
                "source": "patient_emergency_contact",
            })
        summary["emergency_contacts"] = contacts
    return summary


def _sanitize_doc_view(doc: dict[str, Any]) -> dict[str, Any]:
    """Never expose server filesystem paths to clients."""
    return {
        "id": doc["id"],
        "patient_id": doc.get("patient_id"),
        "title": doc.get("title"),
        "category": doc.get("category"),
        "document_date": doc.get("document_date") or doc.get("date"),
        "provider_name": doc.get("provider_name") or doc.get("provider") or "Self-uploaded",
        "mime_type": doc.get("mime_type"),
        "size_bytes": doc.get("size_bytes"),
        "has_file": bool(doc.get("storage_key")),
        "sha256_checksum": doc.get("sha256_checksum"),
        "shared_with_family": bool(doc.get("shared_with_family", False)),
        "archived": bool(doc.get("archived", False)),
        "source_type": doc.get("source_type", "patient_uploaded"),
        "verification_status": doc.get("verification_status", "patient_entered"),
        "is_simulated": bool(doc.get("is_simulated", True)),
        "created_at": doc.get("created_at"),
    }


def _fail_if_pg(is_postgres: Callable[[], bool]) -> None:
    if is_postgres():
        raise HTTPException(
            status_code=503,
            detail="Family/Care PostgreSQL SQL adapter requires Alembic revision 0008 activation. No JSON fallback executed.",
        )


# --- Pydantic Models ---

class InviteMemberPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    relationship: str = Field(..., min_length=2, max_length=64)
    account_type: str = Field(default="adult_independent", pattern="^(adult_independent|minor_or_dependent)$")
    initial_scopes: list[str] = Field(default_factory=list)


class RespondInvitePayload(BaseModel):
    decision: str = Field(..., pattern="^(accept|decline)$")


class PermissionUpdateItem(BaseModel):
    scope: str
    granted: bool
    expires_hours: Optional[int] = Field(default=None, ge=1, le=8760)


class PermissionsUpdatePayload(BaseModel):
    updates: list[PermissionUpdateItem] = Field(..., min_length=1, max_length=16)


class DocumentMetaPayload(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    category: str
    document_date: str = Field(..., min_length=8, max_length=32)
    provider_name: str = Field(default="Patient Uploaded", max_length=120)
    shared_with_family: bool = False


class DocumentUploadPayload(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    category: str
    document_date: str = Field(..., min_length=8, max_length=32)
    provider_name: str = Field(default="Self-uploaded", max_length=120)
    shared_with_family: bool = False
    filename: str = Field(..., min_length=1, max_length=200)
    content_base64: str = Field(..., min_length=1)


class DocumentPatchPayload(BaseModel):
    shared_with_family: Optional[bool] = None
    archived: Optional[bool] = None


class HospitalPublishDocPayload(BaseModel):
    patient_id: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=160)
    category: str
    document_date: str = Field(..., min_length=8, max_length=32)
    hospital_name: str = Field(default="PULSEROUTE Demo Hospital", max_length=120)


class HealthProfilePatchPayload(BaseModel):
    blood_group: Optional[str] = Field(default=None, max_length=16)
    allergies: Optional[list[str]] = None
    conditions: Optional[list[str]] = None
    medications: Optional[list[str]] = None
    accessibility_requirements: Optional[list[str]] = None
    communication_preferences: Optional[dict[str, Any]] = None


class PulsePassCreatePayload(BaseModel):
    purpose: str = Field(..., min_length=3, max_length=200)
    allowed_scopes: list[str] = Field(default_factory=lambda: ["blood_group", "allergies", "emergency_contacts"])
    expires_minutes: int = Field(default=30, ge=5, le=1440)


class PulsePassResolvePayload(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


class BridgePacketCreatePayload(BaseModel):
    emergency_request_id: str = Field(..., min_length=2, max_length=64)
    include_medications: bool = False
    include_conditions: bool = False
    operational_notes: str = Field(default="", max_length=600)


class BridgeAckPayload(BaseModel):
    note: str = Field(default="", max_length=400)


def create_family_care_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    push_notification: Callable[..., dict[str, Any]],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., dict[str, Any]],
    is_postgres: Callable[[], bool] = lambda: False,
    limiter: Any = None,
) -> APIRouter:
    def _limit(rule: str):
        if limiter is not None:
            return limiter.limit(rule)
        return lambda fn: fn
    router = APIRouter(tags=["Family, Medical Records, PULSE PASS & BRIDGE"])
    _pg_fc_cache: dict[str, Any] = {}

    def _pg_fc():
        if "repo" not in _pg_fc_cache:
            from app.repositories.postgres_family_care import PostgresFamilyCareRepository
            _pg_fc_cache["repo"] = PostgresFamilyCareRepository()
        return _pg_fc_cache["repo"]

    def _ensure_circle(store: dict[str, Any], owner_id: str, owner_name: str) -> dict[str, Any]:
        circles = store.setdefault("family_circles", [])
        circle = next((c for c in circles if c.get("owner_patient_id") == owner_id), None)
        if not circle:
            circle = {
                "id": f"FAM-{uuid.uuid4().hex[:8].upper()}",
                "owner_patient_id": owner_id,
                "name": f"{owner_name}'s Family Circle",
                "created_at": _now_iso(),
            }
            circles.append(circle)
        return circle

    # =========================================================================
    # PART B: FAMILY CIRCLE & GRANULAR CAREGIVER PERMISSIONS
    # =========================================================================

    @router.post("/api/family/circles")
    def create_family_circle(user: dict[str, Any] = Depends(get_current_user)):
        if user["role"] not in ("patient", "family_caregiver", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only patient/caregiver accounts may create a family circle.")
        if is_postgres():
            try:
                return {"circle": _pg_fc().ensure_circle(user=user)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            circle = _ensure_circle(store, user["id"], user.get("name", "Member"))
            save_store(store)
        return {"circle": circle}

    @router.post("/api/family/invitations")
    def invite_family_member(
        payload: InviteMemberPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if payload.account_type == "minor_or_dependent":
            raise HTTPException(
                status_code=400,
                detail="Guardianship verification for minors or dependent adults is not yet supported. Every active member requires an independent adult account.",
            )
        clean_email = payload.email.strip().lower()
        if clean_email == (user.get("email") or "").lower():
            raise HTTPException(status_code=400, detail="You cannot invite your own account.")

        invalid_scopes = [s for s in payload.initial_scopes if s not in GRANULAR_SCOPES]
        if invalid_scopes:
            raise HTTPException(status_code=400, detail=f"Invalid permission scopes: {invalid_scopes}")
        if is_postgres():
            try:
                mem = _pg_fc().invite_member(
                    user=user,
                    email=clean_email,
                    relationship=payload.relationship,
                    invite_token_hash=_hash_token(secrets.token_urlsafe(24)),
                    initial_scopes=payload.initial_scopes,
                )
                return {"membership": mem, "demo_note": "No external email sent — invite visible inside the member's Family dashboard if registered."}
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")

        with _FC_LOCK:
            store = load_store()
            circle = _ensure_circle(store, user["id"], user.get("name", "Member"))
            memberships = store.setdefault("family_memberships", [])
            dup = next(
                (
                    m for m in memberships
                    if m["circle_id"] == circle["id"]
                    and m.get("invited_email") == clean_email
                    and m.get("status") in ("invited", "active")
                ),
                None,
            )
            if dup:
                raise HTTPException(status_code=409, detail="An active or pending invitation already exists for this email.")

            target_user = next(
                (u for u in store.get("users", []) if (u.get("email") or "").lower() == clean_email),
                None,
            )
            raw_token = secrets.token_urlsafe(24)
            now = _now_iso()
            # Never grant medical_records by default even if caller forgets to opt in!
            perms = {
                sc: {
                    "granted": sc in payload.initial_scopes,
                    "granted_at": now if sc in payload.initial_scopes else None,
                    "expires_at": None,
                    "revoked_at": None,
                }
                for sc in GRANULAR_SCOPES
            }
            mem = {
                "id": f"FM-{uuid.uuid4().hex[:8].upper()}",
                "circle_id": circle["id"],
                "owner_patient_id": user["id"],
                "invited_email": clean_email,
                "member_user_id": target_user["id"] if target_user else None,
                "member_name": target_user.get("name") if target_user else clean_email,
                "relationship": payload.relationship.strip(),
                "invite_token_hash": _hash_token(raw_token),
                "invite_expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
                "status": "invited",
                "permissions": perms,
                "created_at": now,
                "updated_at": now,
            }
            memberships.insert(0, mem)
            if target_user:
                push_notification(
                    store,
                    target_user.get("role", "patient"),
                    "Family Circle Invitation",
                    f"{user['name']} invited you to join their Family Circle ({mem['relationship']}). Review before accepting.",
                    severity="info",
                    recipient_id=target_user["id"],
                )
            save_store(store)

        record_audit_event(
            "family", "invitation_sent", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="family_membership", resource_id=mem["id"],
            metadata={"relationship": mem["relationship"], "requested_scopes": payload.initial_scopes},
        )
        safe_mem = {k: v for k, v in mem.items() if k != "invite_token_hash"}
        return {"membership": safe_mem, "demo_note": "No external email sent — invite visible inside the member's Family dashboard if registered."}

    @router.post("/api/family/invitations/{membership_id}/respond")
    def respond_family_invitation(
        membership_id: str,
        payload: RespondInvitePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"membership": _pg_fc().respond_invitation(user=user, membership_id=membership_id, decision=payload.decision)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            mem = next((m for m in store.get("family_memberships", []) if m["id"] == membership_id), None)
            if not mem:
                raise HTTPException(status_code=404, detail="Invitation not found.")
            is_invitee = (
                mem.get("member_user_id") == user["id"]
                or (mem.get("invited_email") or "").lower() == (user.get("email") or "").lower()
            )
            if not is_invitee:
                raise HTTPException(status_code=403, detail="Only the invited independent account may respond.")
            if mem.get("status") != "invited":
                raise HTTPException(status_code=409, detail=f"Invitation is already {mem.get('status')}.")
            exp = mem.get("invite_expires_at")
            if exp and datetime.fromisoformat(exp.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
                raise HTTPException(status_code=410, detail="Invitation has expired.")

            now = _now_iso()
            mem["member_user_id"] = user["id"]
            mem["member_name"] = user.get("name", mem.get("invited_email"))
            mem["status"] = "active" if payload.decision == "accept" else "declined"
            mem["updated_at"] = now
            push_notification(
                store,
                "patient",
                f"Family Invitation {mem['status'].title()}",
                f"{user['name']} {mem['status']} your Family Circle invitation.",
                severity="success" if payload.decision == "accept" else "info",
                recipient_id=mem.get("owner_patient_id"),
            )
            save_store(store)
        record_audit_event(
            "family", f"invitation_{mem['status']}", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="family_membership", resource_id=membership_id,
        )
        return {"membership": {k: v for k, v in mem.items() if k != "invite_token_hash"}}

    @router.patch("/api/family/members/{membership_id}/permissions")
    def update_caregiver_permissions(
        membership_id: str,
        payload: PermissionsUpdatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"membership": _pg_fc().update_permissions(user=user, membership_id=membership_id, updates=[u.model_dump() for u in payload.updates])}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            mem = next((m for m in store.get("family_memberships", []) if m["id"] == membership_id), None)
            if not mem:
                raise HTTPException(status_code=404, detail="Family membership not found.")
            if mem.get("owner_patient_id") != user["id"] and user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="Only the circle owner may modify caregiver permissions.")
            now_dt = datetime.now(timezone.utc)
            now = now_dt.isoformat()
            perms = mem.setdefault("permissions", {})
            for item in payload.updates:
                if item.scope not in GRANULAR_SCOPES:
                    raise HTTPException(status_code=400, detail=f"Invalid permission scope: {item.scope}")
                if item.granted:
                    exp = (now_dt + timedelta(hours=item.expires_hours)).isoformat() if item.expires_hours else None
                    perms[item.scope] = {"granted": True, "granted_at": now, "expires_at": exp, "revoked_at": None}
                    ev_type = "granted"
                else:
                    prev = perms.get(item.scope, {})
                    perms[item.scope] = {
                        "granted": False,
                        "granted_at": prev.get("granted_at"),
                        "expires_at": None,
                        "revoked_at": now,
                    }
                    ev_type = "withdrawn"
                store.setdefault("consents", []).insert(0, {
                    "id": f"CNS-{uuid.uuid4().hex[:10].upper()}",
                    "user_id": user["id"],
                    "purpose": f"family_circle:{item.scope}",
                    "scope": [item.scope, f"member:{membership_id}"],
                    "language": "en",
                    "policy_version": "v1",
                    "event_type": ev_type,
                    "channel": "family_circle",
                    "created_at": now,
                })
            mem["updated_at"] = now
            if mem.get("member_user_id"):
                push_notification(
                    store,
                    "patient",
                    "Family Permissions Updated",
                    f"{user['name']} updated your Family Circle sharing permissions.",
                    severity="info",
                    recipient_id=mem["member_user_id"],
                )
            save_store(store)
        record_audit_event(
            "consent", "family_permissions_updated", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="family_membership", resource_id=membership_id,
            metadata={"scopes": [u.scope for u in payload.updates]},
        )
        return {"membership": {k: v for k, v in mem.items() if k != "invite_token_hash"}}

    @router.delete("/api/family/members/{membership_id}")
    def remove_family_member(membership_id: str, user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                _pg_fc().remove_member(user=user, membership_id=membership_id)
                return {"ok": True, "membership_id": membership_id}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            mem = next((m for m in store.get("family_memberships", []) if m["id"] == membership_id), None)
            if not mem:
                raise HTTPException(status_code=404, detail="Family membership not found.")
            if mem.get("owner_patient_id") != user["id"] and user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="Only the circle owner may remove members.")
            now = _now_iso()
            mem["status"] = "revoked"
            mem["revoked_at"] = now
            mem["updated_at"] = now
            for sc in list(mem.get("permissions", {}).keys()):
                mem["permissions"][sc]["granted"] = False
                mem["permissions"][sc]["revoked_at"] = now
            save_store(store)
        record_audit_event(
            "family", "member_removed", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="family_membership", resource_id=membership_id,
        )
        return {"ok": True, "membership_id": membership_id}

    @router.post("/api/family/circles/{circle_id}/leave")
    def leave_family_circle(circle_id: str, user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                _pg_fc().leave_circle(user=user, circle_id=circle_id)
                return {"ok": True, "circle_id": circle_id}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            mem = next(
                (
                    m for m in store.get("family_memberships", [])
                    if m.get("circle_id") == circle_id and m.get("member_user_id") == user["id"] and m.get("status") == "active"
                ),
                None,
            )
            if not mem:
                raise HTTPException(status_code=404, detail="Active membership in this circle not found.")
            now = _now_iso()
            mem["status"] = "left"
            mem["revoked_at"] = now
            mem["updated_at"] = now
            for sc in list(mem.get("permissions", {}).keys()):
                mem["permissions"][sc]["granted"] = False
                mem["permissions"][sc]["revoked_at"] = now
            save_store(store)
        return {"ok": True, "circle_id": circle_id}

    @router.get("/api/family/dashboard")
    def family_dashboard(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_fc().family_dashboard(user=user, available_scopes=list(GRANULAR_SCOPES))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        own_circle = next((c for c in store.get("family_circles", []) if c.get("owner_patient_id") == user["id"]), None)
        own_members = [
            {k: v for k, v in m.items() if k != "invite_token_hash"}
            for m in store.get("family_memberships", [])
            if m.get("owner_patient_id") == user["id"]
        ]
        pending_invitations = [
            {k: v for k, v in m.items() if k != "invite_token_hash"}
            for m in store.get("family_memberships", [])
            if m.get("status") == "invited"
            and (
                m.get("member_user_id") == user["id"]
                or (m.get("invited_email") or "").lower() == (user.get("email") or "").lower()
            )
        ]
        # Circles where signed-in user is an active caregiver member — STRICTLY scoped by active permissions!
        shared_views = []
        for m in store.get("family_memberships", []):
            if m.get("member_user_id") != user["id"] or m.get("status") != "active":
                continue
            pid = m.get("owner_patient_id")
            owner = next((u for u in store.get("users", []) if u["id"] == pid), None)
            active_scopes = [sc for sc, p in (m.get("permissions") or {}).items() if _is_perm_active(p)]
            view: dict[str, Any] = {
                "circle_id": m.get("circle_id"),
                "owner_name": owner.get("name") if owner else "Member",
                "relationship": m.get("relationship"),
                "active_scopes": active_scopes,
            }
            if "emergency_status" in active_scopes or "hospital_destination" in active_scopes:
                reqs = [r for r in store.get("emergency_requests", []) if r.get("patient_id") == pid]
                view["shared_emergencies"] = [
                    {
                        "id": r["id"],
                        "status": r.get("status") if "emergency_status" in active_scopes else "Hidden by permission",
                        "selected_hospital_name": r.get("selected_hospital_name") if "hospital_destination" in active_scopes else "Hidden by permission",
                        "hospital_response_reason": r.get("hospital_response_reason") if "emergency_status" in active_scopes else None,
                        "updated_at": r.get("updated_at"),
                        "is_simulated": True,
                    }
                    for r in reqs[:5]
                ]
            if "ambulance_tracking" in active_scopes:
                ambs = [a for a in store.get("ambulances", []) if a.get("patient_id") == pid]
                hospitals_by_id = {h["id"]: h for h in store.get("hospitals", [])}
                shared_ambs = []
                for a in ambs[:5]:
                    hosp = hospitals_by_id.get(a.get("destination_hospital_id"))
                    shared_ambs.append({
                        "id": a["id"],
                        "unit_code": a.get("unit_code"),
                        "status": a.get("status"),
                        "eta_mins": a.get("eta_mins"),
                        "pickup_label": a.get("pickup_label"),
                        "pickup_lat": a.get("pickup_lat"),
                        "pickup_lng": a.get("pickup_lng"),
                        "current_lat": a.get("current_lat"),
                        "current_lng": a.get("current_lng"),
                        "destination_hospital_id": a.get("destination_hospital_id"),
                        "destination_hospital_name": a.get("destination_hospital_name") if "hospital_destination" in active_scopes else "Destination hidden by permission",
                        "destination_lat": hosp.get("lat") if (hosp and "hospital_destination" in active_scopes) else None,
                        "destination_lng": hosp.get("lng") if (hosp and "hospital_destination" in active_scopes) else None,
                        "gps_source": "simulated_demo",
                        "live_tracking_connected": False,
                        "updated_at": a.get("updated_at"),
                        "is_simulated": True,
                    })
                view["shared_ambulances"] = shared_ambs
            if "appointments" in active_scopes:
                apts = [a for a in store.get("appointments", []) if a.get("patient_id") == pid]
                view["shared_appointments"] = [
                    {"id": a["id"], "doctor_name": a.get("doctor_name"), "date_time": a.get("date_time"), "status": a.get("status")}
                    for a in apts[:5]
                ]
            if "medication_reminders" in active_scopes:
                rems = [r for r in store.get("medication_reminders", []) if r.get("patient_id") == pid]
                view["shared_medication_reminders"] = [
                    {"id": r["id"], "medication_name": r.get("medication_name"), "schedule_time": r.get("schedule_time")}
                    for r in rems[:5]
                ]
            if "recovery_updates" in active_scopes:
                chks = [c for c in store.get("recovery_checkins", []) if c.get("patient_id") == pid and c.get("shared_with_caregivers")]
                view["shared_recovery_updates"] = chks[:5]
            if "medical_records" in active_scopes:
                docs = [d for d in store.get("medical_documents", []) if d.get("patient_id") == pid and d.get("shared_with_family")]
                view["shared_documents"] = [_sanitize_doc_view(d) for d in docs[:10]]
            shared_views.append(view)

        return {
            "own_circle": own_circle,
            "own_members": own_members,
            "pending_invitations": pending_invitations,
            "shared_with_me": shared_views,
            "available_scopes": list(GRANULAR_SCOPES),
            "guardianship_notice": "Independent adult accounts only. Minor/dependent guardianship verification is not yet enabled.",
            "is_simulated": True,
        }

    # =========================================================================
    # PART C: MEDICAL RECORDS, SECURE PRIVATE DOCUMENTS & HEALTH PROFILE
    # =========================================================================

    @router.get("/api/care/documents")
    def list_documents(
        category: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None),
        patient_id: Optional[str] = Query(default=None),
        include_archived: bool = Query(default=False),
        user: dict[str, Any] = Depends(get_current_user),
    ):
        target_pid = patient_id or user["id"]
        if is_postgres():
            try:
                return {
                    "documents": _pg_fc().list_documents_meta(user=user, category=category, q=q, include_archived=include_archived),
                    "categories": list(DOCUMENT_CATEGORIES),
                    "is_simulated": True,
                }
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        if target_pid != user["id"]:
            is_authorized_caregiver = has_caregiver_scope(store, user["id"], target_pid, "medical_records")
            if user["role"] != "doctor" and not is_authorized_caregiver:
                raise HTTPException(status_code=403, detail="Access denied to this patient's medical documents.")
            docs = [
                d for d in store.get("medical_documents", [])
                if d.get("patient_id") == target_pid and (d.get("shared_with_family") or user["role"] == "doctor")
            ]
        else:
            docs = [d for d in store.get("medical_documents", []) if d.get("patient_id") == user["id"]]

        out = []
        for d in docs:
            if not include_archived and d.get("archived"):
                continue
            if category and (d.get("category") or "").lower() != category.lower():
                continue
            if q and q.lower() not in f"{d.get('title', '')} {d.get('provider_name', d.get('provider', ''))} {d.get('category', '')}".lower():
                continue
            out.append(_sanitize_doc_view(d))
        return {"documents": out, "categories": list(DOCUMENT_CATEGORIES), "is_simulated": True}

    @router.post("/api/care/documents/upload")
    def upload_document(
        payload: DocumentUploadPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        """
        Accepts base64-encoded JSON upload (zero `python-multipart` dependency required)
        with strict extension allowlist, size limit (5 MB), magic-byte executable block,
        path-traversal prevention, and private non-public storage.
        """
        if payload.category not in DOCUMENT_CATEGORIES:
            raise HTTPException(status_code=400, detail=f"Invalid category. Choose from: {', '.join(DOCUMENT_CATEGORIES)}")
        orig_name = Path(payload.filename or "").name
        ext = Path(orig_name).suffix.lower()
        if ext not in ALLOWED_DOC_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: PDF, PNG, JPG, TXT.")
        try:
            b64_data = payload.content_base64.split(",", 1)[-1]
            raw = base64.b64decode(b64_data, validate=True)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid base64 document payload.")
        if len(raw) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds 5 MB maximum upload size.")
        # Reject basic executable/script headers even if renamed
        if raw[:2] == b"MZ" or raw[:4] == b"\x7fELF" or raw[:2] == b"#!":
            raise HTTPException(status_code=400, detail="Executable content is strictly forbidden.")

        PRIVATE_DOCS_DIR.mkdir(parents=True, exist_ok=True)
        doc_id = f"DOC-{uuid.uuid4().hex[:8].upper()}"
        safe_key = f"{doc_id}_{secrets.token_hex(8)}{ext}"
        dest = (PRIVATE_DOCS_DIR / safe_key).resolve()
        if dest.parent != PRIVATE_DOCS_DIR.resolve():
            raise HTTPException(status_code=400, detail="Invalid storage path.")
        dest.write_bytes(raw)
        checksum = hashlib.sha256(raw).hexdigest()
        mime = mimetypes.guess_type(orig_name)[0] or "application/octet-stream"
        if is_postgres():
            try:
                doc = _pg_fc().create_document_meta(
                    user=user,
                    title=payload.title.strip()[:160],
                    category=payload.category,
                    shared_with_family=payload.shared_with_family,
                    storage_key=safe_key,
                    mime_type=mime,
                    size_bytes=len(raw),
                    sha256_checksum=checksum,
                )
                return {"document": doc}
            except Exception:
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=503, detail="Database service unavailable.")

        doc = {
            "id": doc_id,
            "patient_id": user["id"],
            "title": payload.title.strip()[:160],
            "category": payload.category,
            "document_date": payload.document_date.strip()[:32],
            "provider_name": payload.provider_name.strip()[:120],
            "storage_key": safe_key,
            "mime_type": mime,
            "size_bytes": len(raw),
            "sha256_checksum": checksum,
            "shared_with_family": bool(payload.shared_with_family),
            "archived": False,
            "verification_status": "patient_entered",
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _FC_LOCK:
            store = load_store()
            store.setdefault("medical_documents", []).insert(0, doc)
            save_store(store)
        record_audit_event(
            "medical_record", "document_uploaded", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="medical_document", resource_id=doc_id,
            metadata={"category": payload.category, "ext": ext, "size_bytes": len(raw)},
        )
        return {"document": _sanitize_doc_view(doc)}

    @router.post("/api/care/documents")
    def create_document_metadata(
        payload: DocumentMetaPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if payload.category not in DOCUMENT_CATEGORIES:
            raise HTTPException(status_code=400, detail="Invalid document category.")
        if is_postgres():
            try:
                return {"document": _pg_fc().create_document_meta(user=user, title=payload.title, category=payload.category, shared_with_family=payload.shared_with_family)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        doc = {
            "id": f"DOC-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "title": payload.title.strip(),
            "category": payload.category,
            "document_date": payload.document_date.strip(),
            "provider_name": payload.provider_name.strip(),
            "storage_key": None,
            "mime_type": None,
            "size_bytes": 0,
            "sha256_checksum": None,
            "shared_with_family": payload.shared_with_family,
            "archived": False,
            "verification_status": "patient_entered",
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _FC_LOCK:
            store = load_store()
            store.setdefault("medical_documents", []).insert(0, doc)
            save_store(store)
        return {"document": _sanitize_doc_view(doc)}

    @router.post("/api/care/documents/hospital-publish")
    def hospital_publish_document(
        payload: HospitalPublishDocPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        """Authorized hospital/clinician publishes a simulated report directly into a patient's records."""
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized hospital staff or clinicians may publish hospital reports.")
        if payload.category not in DOCUMENT_CATEGORIES:
            raise HTTPException(status_code=400, detail="Invalid document category.")
        if is_postgres():
            try:
                doc = _pg_fc().publish_hospital_document(
                    user=user,
                    patient_id=payload.patient_id,
                    title=payload.title,
                    category=payload.category,
                    hospital_name=payload.hospital_name,
                )
                return {"document": doc}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        doc = {
            "id": f"HDOC-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": payload.patient_id,
            "title": payload.title.strip(),
            "category": payload.category,
            "document_date": payload.document_date.strip(),
            "provider_name": payload.hospital_name.strip(),
            "storage_key": None,
            "mime_type": None,
            "size_bytes": 0,
            "sha256_checksum": None,
            "shared_with_family": False,
            "archived": False,
            "source_type": "hospital_published",
            "verification_status": "hospital_published_simulated",
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _FC_LOCK:
            store = load_store()
            store.setdefault("medical_documents", []).insert(0, doc)
            push_notification(
                store,
                "patient",
                f"New Hospital Report: {doc['title']}",
                f"Published by {doc['provider_name']} (Simulated). View in Medical Records.",
                severity="info",
                recipient_id=payload.patient_id,
            )
            save_store(store)
        return {"document": _sanitize_doc_view(doc)}

    @router.get("/api/care/documents/{doc_id}/download")
    def download_document(doc_id: str, user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                doc = _pg_fc().get_document_for_download(user=user, doc_id=doc_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
            key = doc.get("object_storage_key")
            if not key:
                raise HTTPException(status_code=404, detail="No binary file attached to this metadata record.")
            target = (PRIVATE_DOCS_DIR / Path(key).name).resolve()
            if target.parent != PRIVATE_DOCS_DIR.resolve() or not target.exists():
                raise HTTPException(status_code=404, detail="Stored document file not found.")
            return FileResponse(path=str(target), media_type=doc.get("mime_type") or "application/octet-stream", filename=f"{doc_id}{target.suffix}", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
        with _FC_LOCK:
            store = load_store()
        doc = next((d for d in store.get("medical_documents", []) if d["id"] == doc_id), None)
        if not doc:
            raise HTTPException(status_code=404, detail="Medical document not found.")
        allowed = doc.get("patient_id") == user["id"] or (
            bool(doc.get("shared_with_family"))
            and not bool(doc.get("archived"))
            and has_caregiver_scope(store, user["id"], doc.get("patient_id", ""), "medical_records")
        )
        if not allowed:
            raise HTTPException(status_code=403, detail="Not authorized to download this document.")
        key = doc.get("storage_key")
        if not key:
            raise HTTPException(status_code=404, detail="No binary file attached to this metadata record.")
        target = (PRIVATE_DOCS_DIR / Path(key).name).resolve()
        if target.parent != PRIVATE_DOCS_DIR.resolve() or not target.exists():
            raise HTTPException(status_code=404, detail="Stored document file not found.")
        safe_title = _SAFE_FILENAME_RE.sub("_", doc.get("title", doc_id))[:60]
        record_audit_event(
            "medical_record", "document_downloaded", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="medical_document", resource_id=doc_id,
        )
        return FileResponse(
            path=str(target),
            media_type=doc.get("mime_type") or "application/octet-stream",
            filename=f"{safe_title}{target.suffix}",
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
        )

    @router.patch("/api/care/documents/{doc_id}")
    def patch_document(
        doc_id: str,
        payload: DocumentPatchPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                updated = _pg_fc().patch_document(
                    user=user,
                    doc_id=doc_id,
                    shared_with_family=payload.shared_with_family,
                    archived=payload.archived,
                )
                return {"document": updated}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            doc = next((d for d in store.get("medical_documents", []) if d["id"] == doc_id), None)
            if not doc:
                raise HTTPException(status_code=404, detail="Document not found.")
            if doc.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Only the document owner may modify sharing or archival.")
            if payload.shared_with_family is not None:
                prev_shared = bool(doc.get("shared_with_family", False))
                doc["shared_with_family"] = payload.shared_with_family
                if payload.shared_with_family != prev_shared:
                    store.setdefault("consents", []).insert(0, {
                        "id": f"CNS-{uuid.uuid4().hex[:10].upper()}",
                        "user_id": user["id"],
                        "purpose": "medical_document_family_sharing",
                        "scope": [f"document:{doc_id}", "records_read"],
                        "language": "en",
                        "policy_version": "v1",
                        "event_type": "granted" if payload.shared_with_family else "withdrawn",
                        "channel": "web_portal",
                        "created_at": _now_iso(),
                    })
            if payload.archived is not None:
                doc["archived"] = payload.archived
                doc["archived_at"] = _now_iso() if payload.archived else None
            save_store(store)
        return {"document": _sanitize_doc_view(doc)}

    @router.get("/api/care/health-profile")
    def get_health_profile(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"profile": _pg_fc().get_health_profile(user=user), "note": "Patient-entered self-reported profile. Verified clinical records are distinguished separately."}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        u = next((x for x in store.get("users", []) if x["id"] == user["id"]), {})
        return {
            "profile": {
                "blood_group": u.get("blood_group") or "",
                "allergies": u.get("allergies") or [],
                "conditions": u.get("conditions") or [],
                "medications": u.get("medications") or [],
                "emergency_contacts": u.get("emergency_contacts") or [],
                "accessibility_requirements": u.get("accessibility_requirements") or [],
                "communication_preferences": u.get("communication_preferences") or {"preferred_language": "en", "in_app": True, "whatsapp_connected": False},
                "data_provenance": "patient_entered",
                "provider_verified": False,
            },
            "note": "Patient-entered self-reported profile. Verified clinical records are distinguished separately.",
        }

    @router.patch("/api/care/health-profile")
    def update_health_profile(
        payload: HealthProfilePatchPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                fields = _pg_fc().update_health_profile(user=user, updates=payload.model_dump(exclude_none=True))
                return {"ok": True, "updated_fields": fields, "data_provenance": "patient_entered"}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            u = next((x for x in store.get("users", []) if x["id"] == user["id"]), None)
            if not u:
                raise HTTPException(status_code=404, detail="User not found.")
            updates = payload.model_dump(exclude_none=True)
            for k, v in updates.items():
                u[k] = v
            u["profile_provenance"] = "patient_entered"
            u["updated_at"] = _now_iso()
            save_store(store)
        return {"ok": True, "updated_fields": list(updates.keys()), "data_provenance": "patient_entered"}

    @router.get("/api/care/consultations")
    def list_care_consultations(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_fc().list_care_consultations(user=user)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        pid = user["id"]
        is_clinician = user["role"] in ("doctor", "hospital_admin", "platform_admin")
        cons = [c for c in store.get("consultations", []) if c.get("patient_id") == pid or is_clinician]
        apts = [a for a in store.get("appointments", []) if a.get("patient_id") == pid or is_clinician]
        rx = [p for p in store.get("prescriptions", []) if p.get("patient_id") == pid or is_clinician]
        docs = [_sanitize_doc_view(d) for d in store.get("medical_documents", []) if d.get("patient_id") == pid]
        return {
            "consultations": cons,
            "appointments": apts,
            "related_prescriptions": rx,
            "related_documents": docs,
            "is_simulated": True,
        }

    # =========================================================================
    # PART D: PULSE PASS (HASHED OPAQUE QR TOKENS) & PULSE BRIDGE (ER HANDOVER)
    # =========================================================================

    @router.post("/api/care/pulse-pass")
    def create_pulse_pass(
        payload: PulsePassCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        invalid = [s for s in payload.allowed_scopes if s not in PASS_ALLOWED_SCOPES]
        if invalid or not payload.allowed_scopes:
            raise HTTPException(status_code=400, detail=f"Allowed scopes must come from: {', '.join(PASS_ALLOWED_SCOPES)}")
        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(raw_token)
        now_dt = datetime.now(timezone.utc)
        if is_postgres():
            try:
                pass_rec = _pg_fc().create_qr_token(
                    user=user,
                    token_hash=token_hash,
                    allowed_scopes=list(dict.fromkeys(payload.allowed_scopes)),
                    expires_at=now_dt + timedelta(minutes=payload.expires_minutes),
                )
                return {
                    "pass": {**pass_rec, "purpose": payload.purpose.strip()},
                    "opaque_token_once": raw_token,
                    "security_note": "QR stores ONLY an opaque token — zero PHI encoded. Token hash stored server-side.",
                }
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        pass_rec = {
            "id": f"PASS-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "purpose": payload.purpose.strip(),
            "allowed_scopes": list(dict.fromkeys(payload.allowed_scopes)),
            "token_hash": token_hash,
            "created_at": now_dt.isoformat(),
            "expires_at": (now_dt + timedelta(minutes=payload.expires_minutes)).isoformat(),
            "revoked_at": None,
            "access_history": [],
            "scan_count": 0,
        }
        with _FC_LOCK:
            store = load_store()
            store.setdefault("qr_tokens", []).insert(0, pass_rec)
            save_store(store)
        record_audit_event(
            "pulse_pass", "created", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="qr_token", resource_id=pass_rec["id"],
            metadata={"scopes": pass_rec["allowed_scopes"], "expires_minutes": payload.expires_minutes},
        )
        # Raw opaque token returned ONCE for immediate QR rendering — NEVER stored in plaintext!
        return {
            "pass": {k: v for k, v in pass_rec.items() if k != "token_hash"},
            "opaque_token_once": raw_token,
            "security_note": "QR stores ONLY an opaque token — zero PHI encoded. Token hash stored server-side.",
        }

    @router.get("/api/care/pulse-pass")
    def list_pulse_passes(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"passes": _pg_fc().list_qr_tokens(user=user), "available_scopes": list(PASS_ALLOWED_SCOPES)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        items = [
            {k: v for k, v in p.items() if k != "token_hash"}
            for p in store.get("qr_tokens", [])
            if p.get("patient_id") == user["id"]
        ]
        return {"passes": items, "available_scopes": list(PASS_ALLOWED_SCOPES)}

    @router.post("/api/care/pulse-pass/{pass_id}/revoke")
    def revoke_pulse_pass(pass_id: str, user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_fc().revoke_qr_token(user=user, pass_id=pass_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            p = next((x for x in store.get("qr_tokens", []) if x["id"] == pass_id), None)
            if not p:
                raise HTTPException(status_code=404, detail="Pass not found.")
            if p.get("patient_id") != user["id"] and user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="Only the pass owner may revoke it.")
            p["revoked_at"] = _now_iso()
            save_store(store)
        record_audit_event(
            "pulse_pass", "revoked", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="qr_token", resource_id=pass_id,
        )
        return {"ok": True, "pass_id": pass_id, "revoked_at": p["revoked_at"]}

    @router.post("/api/care/pulse-pass/resolve")
    def resolve_pulse_pass(
        payload: PulsePassResolvePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        """Authenticated resolution ONLY — scanning a QR never exposes PHI without auth + checks."""
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin", "family_caregiver", "patient"):
            raise HTTPException(status_code=403, detail="Authorized recipient authentication required.")
        digest = _hash_token(payload.token.strip())
        if is_postgres():
            try:
                res = _pg_fc().resolve_qr_token(user=user, token_hash=digest)
                return {**res, "data_provenance": "patient_entered"}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=410, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            p = next((x for x in store.get("qr_tokens", []) if x.get("token_hash") == digest), None)
            if not p:
                raise HTTPException(status_code=404, detail="Invalid or unrecognized pass token.")
            if p.get("revoked_at"):
                raise HTTPException(status_code=410, detail="This PULSE PASS has been revoked.")
            exp = datetime.fromisoformat(p["expires_at"].replace("Z", "+00:00"))
            if exp <= datetime.now(timezone.utc):
                raise HTTPException(status_code=410, detail="This PULSE PASS has expired.")
            patient = next((u for u in store.get("users", []) if u["id"] == p.get("patient_id")), None)
            if not patient:
                raise HTTPException(status_code=404, detail="Associated patient record unavailable.")
            shared_data = _build_pass_emergency_summary(store, patient, p.get("allowed_scopes", []))
            now = _now_iso()
            p["scan_count"] = int(p.get("scan_count", 0)) + 1
            p.setdefault("access_history", []).insert(0, {
                "viewer_id": user["id"],
                "viewer_role": user["role"],
                "at": now,
            })
            save_store(store)
        record_audit_event(
            "pulse_pass", "resolved", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="qr_token", resource_id=p["id"],
        )
        return {
            "pass_id": p["id"],
            "purpose": p["purpose"],
            "allowed_scopes": p["allowed_scopes"],
            "data_provenance": "patient_entered",
            "shared_data": shared_data,
            "expires_at": p["expires_at"],
            "is_simulated": bool(patient.get("is_simulated", True)),
        }

    @router.get("/api/care/pulse-pass/public/{raw_token}")
    @_limit("20/minute")
    def get_public_emergency_pass(request: Request, response: Response, raw_token: str):
        """
        Consent-based public emergency summary for phone-camera QR scans.
        No scanner login required. Protected by:
        - Cryptographically random token (only SHA-256 hash stored server-side)
        - Rate limiting (20/min/IP)
        - Strict expiry & revocation checks
        - Scope allow-list (selected patient fields + authorized emergency contacts only)
        - Full medical records, documents, prescriptions, emails & IDs remain strictly private.
        """
        privacy_headers = {
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
            "Referrer-Policy": "no-referrer",
        }
        response.headers.update(privacy_headers)
        tok = (raw_token or "").strip()
        if len(tok) < 16 or len(tok) > 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", tok):
            return JSONResponse(status_code=404, content={"detail": "Emergency pass not found or invalid."}, headers=privacy_headers)
        digest = _hash_token(tok)
        if is_postgres():
            try:
                return _pg_fc().resolve_public_qr_pass(token_hash=digest)
            except (LookupError, RuntimeError):
                return JSONResponse(
                    status_code=404,
                    content={"detail": "This Emergency Health QR Pass is invalid or no longer active."},
                    headers=privacy_headers,
                )
            except Exception:
                return JSONResponse(status_code=503, content={"detail": "Database service unavailable."}, headers=privacy_headers)
        with _FC_LOCK:
            store = load_store()
            p = next((x for x in store.get("qr_tokens", []) if x.get("token_hash") == digest), None)
            if not p:
                return JSONResponse(status_code=404, content={"detail": "Emergency pass not found or invalid."}, headers=privacy_headers)
            if p.get("revoked_at"):
                raise HTTPException(status_code=410, detail="This Emergency Health QR Pass has been revoked by the patient.")
            exp_raw = p.get("expires_at")
            try:
                exp = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                raise HTTPException(status_code=410, detail="This Emergency Health QR Pass has expired.")
            if exp <= datetime.now(timezone.utc):
                raise HTTPException(status_code=410, detail="This Emergency Health QR Pass has expired.")
            patient = next((u for u in store.get("users", []) if u.get("id") == p.get("patient_id")), None)
            if not patient:
                raise HTTPException(status_code=404, detail="Associated emergency summary is unavailable.")
            allowed_scopes = [
                sc for sc in (p.get("allowed_scopes") or [])
                if sc in PASS_ALLOWED_SCOPES or sc == "medications"
            ]
            shared_data = _build_pass_emergency_summary(store, patient, allowed_scopes)
            now = _now_iso()
            p["scan_count"] = int(p.get("scan_count", 0)) + 1
            p.setdefault("access_history", []).insert(0, {
                "viewer_role": "public_qr_scan",
                "at": now,
            })
            # Cap inline history list so repeated scans cannot grow store.json unboundedly
            p["access_history"] = p["access_history"][:50]
            save_store(store)
        record_audit_event(
            "pulse_pass", "public_scanned", outcome="success",
            actor_id="anonymous_qr_scanner", actor_role="public",
            resource_type="qr_token", resource_id=p["id"],
            metadata={"scopes_shared": allowed_scopes},
        )
        canonical_scopes = [
            "current_medications" if sc == "medications" else sc
            for sc in allowed_scopes
        ]
        return {
            "pass_id": p["id"],
            "purpose": p.get("purpose") or "Emergency Summary",
            "allowed_scopes": list(dict.fromkeys(canonical_scopes)),
            "data_provenance": "patient_entered",
            "shared_data": shared_data,
            "expires_at": p["expires_at"],
            "is_simulated": bool(patient.get("is_simulated", True)),
            "privacy_notice": "Consent-based emergency summary only. Full medical records remain private.",
        }

    @router.get("/api/care/bridge/packets")
    def list_bridge_packets(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"packets": _pg_fc().list_handover_packets(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
        all_p = store.get("er_handover_packets", [])
        if user["role"] == "platform_admin":
            scoped = all_p
        elif user["role"] in ("hospital_admin", "doctor"):
            scoped = [p for p in all_p if p.get("destination_hospital_id") == user.get("hospital_id")]
        else:
            scoped = [p for p in all_p if p.get("patient_id") == user["id"]]
        return {"packets": scoped, "is_simulated": True}

    @router.post("/api/care/bridge/packets")
    def create_bridge_packet(
        payload: BridgePacketCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"packet": _pg_fc().create_handover_packet(user=user, emergency_request_code=payload.emergency_request_id, operational_notes=payload.operational_notes)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            req = next((r for r in store.get("emergency_requests", []) if r["id"] == payload.emergency_request_id), None)
            if not req:
                raise HTTPException(status_code=404, detail="Emergency request not found.")
            allowed = (
                user["role"] == "platform_admin"
                or req.get("patient_id") == user["id"]
                or (user["role"] in ("hospital_admin", "doctor") and req.get("selected_hospital_id") == user.get("hospital_id"))
            )
            if not allowed:
                raise HTTPException(status_code=403, detail="Not authorized to prepare a handover packet for this request.")
            patient = next((u for u in store.get("users", []) if u["id"] == req.get("patient_id")), {})
            disp = next((a for a in store.get("ambulances", []) if a.get("emergency_request_id") == req["id"]), None)
            pkt = {
                "id": f"BRG-{uuid.uuid4().hex[:8].upper()}",
                "emergency_request_id": req["id"],
                "patient_id": req.get("patient_id"),
                "destination_hospital_id": req.get("selected_hospital_id"),
                "destination_hospital_name": req.get("selected_hospital_name"),
                "authored_by_user_id": user["id"],
                "sbar": {
                    "situation": f"Emergency category: {req.get('category', 'unspecified')}",
                    "background": {
                        "allergies_self_reported": patient.get("allergies") or [],
                        "medications_self_reported": (patient.get("medications") or []) if payload.include_medications else "Not shared",
                        "conditions_self_reported": (patient.get("conditions") or []) if payload.include_conditions else "Not shared",
                    },
                    "assessment": "No clinician vitals recorded in simulation mode.",
                    "recommendation": payload.operational_notes.strip() or "Receiving ER team to perform independent clinical assessment upon arrival.",
                },
                "transport": {
                    "mode": req.get("transport_mode"),
                    "dispatch_id": disp.get("id") if disp else None,
                    "dispatch_status": disp.get("status") if disp else "Not Assigned",
                },
                "status": "Prepared (Simulated)",
                "acknowledged_by": None,
                "acknowledged_at": None,
                "audit_history": [{"action": "prepared", "by_role": user["role"], "at": _now_iso()}],
                "is_simulated": True,
                "created_at": _now_iso(),
            }
            store.setdefault("er_handover_packets", []).insert(0, pkt)
            save_store(store)
        record_audit_event(
            "pulse_bridge", "packet_prepared", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="er_handover_packet", resource_id=pkt["id"],
        )
        return {"packet": pkt}

    @router.post("/api/care/bridge/packets/{packet_id}/acknowledge")
    def acknowledge_bridge_packet(
        packet_id: str,
        payload: BridgeAckPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("hospital_admin", "doctor", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only receiving hospital staff may acknowledge handover packets.")
        if is_postgres():
            try:
                return {"packet": _pg_fc().acknowledge_handover_packet(user=user, packet_id=packet_id)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _FC_LOCK:
            store = load_store()
            pkt = next((x for x in store.get("er_handover_packets", []) if x["id"] == packet_id), None)
            if not pkt:
                raise HTTPException(status_code=404, detail="Handover packet not found.")
            if user["role"] in ("hospital_admin", "doctor") and pkt.get("destination_hospital_id") != user.get("hospital_id"):
                raise HTTPException(status_code=403, detail="Not authorized for this destination hospital.")
            now = _now_iso()
            pkt["status"] = "Handover Acknowledged (Simulated)"
            pkt["acknowledged_by"] = user["id"]
            pkt["acknowledged_at"] = now
            pkt.setdefault("audit_history", []).append({
                "action": "acknowledged",
                "by_role": user["role"],
                "note": payload.note.strip() or "Received by demo ER desk (Simulated).",
                "at": now,
            })
            push_notification(
                store,
                "patient",
                f"PULSE BRIDGE Acknowledged: {packet_id}",
                f"Receiving hospital recorded simulated acknowledgement for {pkt['emergency_request_id']}.",
                severity="success",
                recipient_id=pkt.get("patient_id"),
            )
            save_store(store)
        return {"packet": pkt}

    return router
