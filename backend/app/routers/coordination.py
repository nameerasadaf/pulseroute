"""
PULSEROUTE Emergency Coordination, Readiness, Ambulance Ops & Control Centre Router (Batch 03).

Covers Parts B, C, D, E, F, and G without breaking any existing API routes:
- Hospital Readiness Management & Append-Only Capacity History (Part D)
- Ambulance Fleet Inventory & Explicit Simulated Dispatch State Machine (Part C1/C2)
- Unified 5-Dimension Emergency Request Tracking Detail + Alternative Matching (Part B2/B3/E)
- Hospital Clarification Requests (Part B3)
- Scoped Emergency Control Centre Overview — operational data only, ZERO broad PHI (Part F)
"""

from __future__ import annotations

import math
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.schemas.dto import project_hospital

_COORD_LOCK = threading.Lock()

# Explicit emergency dispatch state transitions (Part C2)
DISPATCH_TRANSITIONS: dict[str, set[str]] = {
    "Request submitted": {"Awaiting ambulance confirmation", "Ambulance assigned", "Cancelled"},
    "Awaiting ambulance confirmation": {"Ambulance assigned", "Cancelled"},
    "Ambulance assigned": {"Ambulance on the way", "Cancelled"},
    "Ambulance on the way": {"Arrived at pickup", "Patient picked up", "Cancelled"},
    "Arrived at pickup": {"Patient picked up", "Cancelled"},
    "Patient picked up": {"Arrived at hospital"},
    "Arrived at hospital": {"Handover completed"},
    "Handover completed": set(),
    "Cancelled": set(),
}

DEFAULT_FLEET_UNITS = [
    {
        "unit_id": "UNIT-HYD-ALS-01",
        "unit_code": "PR-ALS-01 (Simulated)",
        "vehicle_tier": "als",
        "vehicle_type": "Advanced Life Support (ALS) — Simulated",
        "operator_name": "Hyderabad Demo EMS Fleet (Not Connected)",
        "equipment": ["Ventilator", "Defibrillator", "Oxygen", "Cardiac Monitor", "Stretcher"],
        "operational_status": "available",
        "assigned_request_id": None,
        "assigned_booking_id": None,
        "lat": 17.4239,
        "lng": 78.4483,
        "last_location_at": None,
        "crew_label": "Demo ALS Crew A (Unverified)",
        "is_simulated": True,
    },
    {
        "unit_id": "UNIT-HYD-BLS-02",
        "unit_code": "PR-BLS-02 (Simulated)",
        "vehicle_tier": "bls",
        "vehicle_type": "Basic Life Support (BLS) — Simulated",
        "operator_name": "Hyderabad Demo EMS Fleet (Not Connected)",
        "equipment": ["Oxygen", "Suction Unit", "First Aid Kit", "Stretcher"],
        "operational_status": "available",
        "assigned_request_id": None,
        "assigned_booking_id": None,
        "lat": 17.4399,
        "lng": 78.4983,
        "last_location_at": None,
        "crew_label": "Demo BLS Crew B (Unverified)",
        "is_simulated": True,
    },
    {
        "unit_id": "UNIT-HYD-PTV-03",
        "unit_code": "PR-PTV-03 (Simulated)",
        "vehicle_tier": "patient_transport",
        "vehicle_type": "Patient Transport Van — Simulated",
        "operator_name": "Deccan Mobility Demo (Not Connected)",
        "equipment": ["Wheelchair Ramp", "Stretcher", "First Aid Kit"],
        "operational_status": "available",
        "assigned_request_id": None,
        "assigned_booking_id": None,
        "lat": 17.4065,
        "lng": 78.4772,
        "last_location_at": None,
        "crew_label": "Demo Transport Crew C (Unverified)",
        "is_simulated": True,
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_readiness_state(hospital: dict[str, Any]) -> dict[str, Any]:
    """Derive honest readiness state without inventing missing availability."""
    er_av = hospital.get("er_available")
    er_cap = hospital.get("er_capacity")
    icu_av = hospital.get("icu_available")
    beds_av = hospital.get("available_beds")
    updated = hospital.get("last_capacity_updated_at") or hospital.get("updated_at")

    is_stale = False
    age_mins = None
    if updated:
        try:
            dt = datetime.fromisoformat(str(updated).replace("Z", "+00:00"))
            age_mins = max(0, int((datetime.now(timezone.utc) - dt).total_seconds() // 60))
            is_stale = age_mins > 120
        except Exception:
            is_stale = True
    else:
        is_stale = True

    if er_av is None or er_cap is None or beds_av is None:
        state = "unknown"
        label = "Status Unknown"
    elif int(er_av) == 0 and int(beds_av) == 0:
        state = "at_capacity"
        label = "At Capacity"
    elif int(er_av) <= 2 or (icu_av is not None and int(icu_av) <= 1):
        state = "limited"
        label = "Limited Availability"
    else:
        state = "available"
        label = "Available (Simulated)" if hospital.get("is_simulated", True) else "Available"

    return {
        "state": state,
        "label": label,
        "is_stale": is_stale,
        "age_mins": age_mins,
        "last_updated_at": updated,
        "is_simulated": bool(hospital.get("is_simulated", True)),
    }


def _ensure_units(store: dict[str, Any]) -> list[dict[str, Any]]:
    units = store.setdefault("ambulance_units", [])
    if not units:
        units.extend([{**u, "equipment": list(u["equipment"])} for u in DEFAULT_FLEET_UNITS])
    return units


# --- Pydantic Payloads ---

class ReadinessUpdatePayload(BaseModel):
    total_beds: Optional[int] = Field(default=None, ge=0, le=10000)
    available_beds: Optional[int] = Field(default=None, ge=0, le=10000)
    icu_total: Optional[int] = Field(default=None, ge=0, le=5000)
    icu_available: Optional[int] = Field(default=None, ge=0, le=5000)
    er_capacity: Optional[int] = Field(default=None, ge=0, le=1000)
    er_available: Optional[int] = Field(default=None, ge=0, le=1000)
    ventilators_available: Optional[int] = Field(default=None, ge=0, le=2000)
    doctors_on_duty: Optional[int] = Field(default=None, ge=0, le=2000)
    acceptance_status: Optional[str] = Field(default=None, max_length=64)
    departments: Optional[list[str]] = None
    equipment: Optional[list[str]] = None


class AssignUnitPayload(BaseModel):
    emergency_request_id: str = Field(..., min_length=2, max_length=64)
    note: str = Field(default="", max_length=300)


class DispatchTransitionPayload(BaseModel):
    status: str = Field(..., min_length=2, max_length=64)
    note: str = Field(default="", max_length=300)
    eta_mins: Optional[int] = Field(default=None, ge=0, le=240)
    current_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    current_lng: Optional[float] = Field(default=None, ge=-180, le=180)


class SimulateGpsPayload(BaseModel):
    progress: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    step: Optional[float] = Field(default=0.18, ge=0.02, le=0.5)


class ClarificationPayload(BaseModel):
    message: str = Field(..., min_length=3, max_length=500)


def create_coordination_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    push_notification: Callable[..., dict[str, Any]],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., dict[str, Any]],
    is_postgres: Callable[[], bool] = lambda: False,
) -> APIRouter:
    router = APIRouter(prefix="/api/coord", tags=["Emergency Coordination"])
    _pg_coord_cache: dict[str, Any] = {}

    def _pg_coord():
        if "repo" not in _pg_coord_cache:
            from app.repositories.postgres_coord import PostgresCoordinationRepository
            _pg_coord_cache["repo"] = PostgresCoordinationRepository()
        return _pg_coord_cache["repo"]

    # --- Part D: Hospital Readiness & Capacity History ---

    @router.get("/hospitals/{hospital_id}/readiness")
    def get_hospital_readiness(hospital_id: str):
        if is_postgres():
            try:
                res = _pg_coord().get_hospital_readiness(hospital_id=hospital_id)
                if not res:
                    raise HTTPException(status_code=404, detail="Hospital not found.")
                return res
            except HTTPException:
                raise
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == hospital_id), None)
        if not hosp:
            raise HTTPException(status_code=404, detail="Hospital not found.")
        return {
            "hospital": project_hospital(hosp, include_operational=False),
            "readiness": compute_readiness_state(hosp),
            "is_simulated": bool(hosp.get("is_simulated", True)),
        }

    @router.get("/hospitals/{hospital_id}/capacity-history")
    def get_capacity_history(
        hospital_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("hospital_admin", "platform_admin", "doctor"):
            raise HTTPException(status_code=403, detail="Insufficient permissions for capacity history.")
        if user["role"] in ("hospital_admin", "doctor") and user.get("hospital_id") != hospital_id:
            raise HTTPException(status_code=403, detail="You may only view your assigned hospital's history.")
        if is_postgres():
            try:
                return {"hospital_id": hospital_id, "snapshots": _pg_coord().get_capacity_history(user=user, hospital_id=hospital_id), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
        snaps = [
            s for s in store.get("capacity_snapshots", [])
            if s.get("hospital_id") == hospital_id
        ]
        return {"hospital_id": hospital_id, "snapshots": snaps[:50], "is_simulated": True}

    @router.post("/hospitals/{hospital_id}/readiness")
    def update_hospital_readiness(
        hospital_id: str,
        payload: ReadinessUpdatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only hospital admins or platform admins may update readiness.")
        if user["role"] == "hospital_admin" and user.get("hospital_id") != hospital_id:
            raise HTTPException(status_code=403, detail="You may only update your assigned hospital.")
        if is_postgres():
            try:
                return _pg_coord().update_hospital_readiness(
                    user=user, hospital_id=hospital_id, updates=payload.model_dump(exclude_none=True)
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            hosp = next((h for h in store.get("hospitals", []) if h["id"] == hospital_id), None)
            if not hosp:
                raise HTTPException(status_code=404, detail="Hospital not found.")
            updates = payload.model_dump(exclude_none=True)
            merged = {**hosp, **updates}
            for av, tot in (("available_beds", "total_beds"), ("icu_available", "icu_total"), ("er_available", "er_capacity")):
                if int(merged.get(av, 0)) > int(merged.get(tot, 0)):
                    raise HTTPException(status_code=400, detail=f"{av} cannot exceed {tot}.")
            now = _now_iso()
            hosp.update(updates)
            hosp["last_capacity_updated_at"] = now
            hosp["updated_at"] = now
            hosp["updated_by"] = user["id"]

            # Append-only snapshot
            snap = {
                "id": f"SNAP-{uuid.uuid4().hex[:8].upper()}",
                "hospital_id": hospital_id,
                "available_beds": int(hosp.get("available_beds", 0)),
                "total_beds": int(hosp.get("total_beds", 0)),
                "icu_available": int(hosp.get("icu_available", 0)),
                "icu_total": int(hosp.get("icu_total", 0)),
                "er_available": int(hosp.get("er_available", 0)),
                "er_capacity": int(hosp.get("er_capacity", 0)),
                "ventilators_available": int(hosp.get("ventilators_available", 0)),
                "doctors_on_duty": int(hosp.get("doctors_on_duty", 0)),
                "recorded_by": user["id"],
                "recorded_at": now,
                "is_simulated": bool(hosp.get("is_simulated", True)),
            }
            store.setdefault("capacity_snapshots", []).insert(0, snap)
            save_store(store)

        record_audit_event(
            "hospital", "readiness_updated", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="hospital", resource_id=hospital_id,
            metadata={"fields": list(updates.keys())},
        )
        return {
            "hospital": project_hospital(hosp, include_operational=True),
            "readiness": compute_readiness_state(hosp),
            "snapshot": snap,
        }

    # --- Part C1/C2: Ambulance Fleet Inventory & Simulated Dispatch State Machine ---

    def _notify_consented_family(
        store: dict[str, Any],
        patient_id: str | None,
        title: str,
        message: str,
        required_scopes: tuple[str, ...],
        severity: str = "info",
    ) -> None:
        if not patient_id:
            return
        now_dt = datetime.now(timezone.utc)
        for mem in store.get("family_memberships", []):
            if mem.get("status") != "active" or mem.get("owner_patient_id") != patient_id:
                continue
            member_uid = mem.get("member_user_id")
            if not member_uid:
                continue
            perms = mem.get("permissions") or {}
            allowed = False
            for sc in required_scopes:
                p = perms.get(sc)
                if not p or not p.get("granted") or p.get("revoked_at"):
                    continue
                exp = p.get("expires_at")
                if exp:
                    try:
                        if datetime.fromisoformat(str(exp).replace("Z", "+00:00")) <= now_dt:
                            continue
                    except ValueError:
                        continue
                allowed = True
                break
            if allowed:
                push_notification(
                    store,
                    "patient",
                    title,
                    message,
                    severity=severity,
                    recipient_id=member_uid,
                )

    @router.get("/ambulance-units")
    def list_ambulance_units(user: dict[str, Any] = Depends(get_current_user)):
        if user["role"] not in ("hospital_admin", "ambulance_operator", "platform_admin", "doctor"):
            raise HTTPException(status_code=403, detail="Insufficient permissions for ambulance fleet operations.")
        if is_postgres():
            try:
                return {"units": _pg_coord().list_ambulance_units(user=user), "live_tracking_connected": False, "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            units = _ensure_units(store)
            save_store(store)
        return {
            "units": units,
            "live_tracking_connected": False,
            "is_simulated": True,
        }

    @router.post("/ambulance-units/{unit_id}/assign")
    def assign_unit_to_request(
        unit_id: str,
        payload: AssignUnitPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("hospital_admin", "ambulance_operator", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized operators/admins may assign ambulance units.")
        if is_postgres():
            try:
                return _pg_coord().assign_unit_to_request(
                    user=user, unit_id=unit_id, request_code=payload.emergency_request_id, note=payload.note
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            units = _ensure_units(store)
            unit = next((u for u in units if u["unit_id"] == unit_id), None)
            if not unit:
                raise HTTPException(status_code=404, detail="Ambulance unit not found.")
            req = next((r for r in store.get("emergency_requests", []) if r["id"] == payload.emergency_request_id), None)
            if not req:
                raise HTTPException(status_code=404, detail="Emergency request not found.")
            if user["role"] in ("hospital_admin", "ambulance_operator") and user.get("hospital_id") and req.get("selected_hospital_id") != user.get("hospital_id"):
                raise HTTPException(status_code=403, detail="Cannot assign an ambulance to another hospital's request.")
            if unit["operational_status"] != "available" or unit.get("assigned_request_id"):
                raise HTTPException(status_code=409, detail=f"Unit {unit_id} is already assigned or unavailable.")

            hosp = next((h for h in store.get("hospitals", []) if h["id"] == req.get("selected_hospital_id")), None)
            now = _now_iso()
            unit["operational_status"] = "assigned"
            unit["assigned_request_id"] = req["id"]
            unit["last_location_at"] = now

            amb_id = f"AMB-SIM-{uuid.uuid4().hex[:6].upper()}"
            dist_km = _haversine_km(unit["lat"], unit["lng"], req["lat"], req["lng"])
            est_mins = max(4, int(round((dist_km * 1.35 / 24.0) * 60)))
            amb_rec = {
                "id": amb_id,
                "unit_id": unit_id,
                "unit_code": unit["unit_code"],
                "emergency_request_id": req["id"],
                "patient_id": req["patient_id"],
                "pickup_label": req.get("location_label", "Hyderabad"),
                "pickup_lat": req["lat"],
                "pickup_lng": req["lng"],
                "destination_hospital_id": req.get("selected_hospital_id"),
                "destination_hospital_name": hosp["name"] if hosp else req.get("selected_hospital_name"),
                "vehicle_type": unit["vehicle_type"],
                "driver_name": unit["crew_label"],
                "paramedic_name": "Simulated EMT",
                "current_lat": unit["lat"],
                "current_lng": unit["lng"],
                "eta_mins": est_mins,
                "status": "Ambulance assigned",
                "status_history": [
                    {"status": "Request submitted", "at": now, "actor": user["id"], "note": "Coordination initiated"},
                    {"status": "Ambulance assigned", "at": now, "actor": user["id"], "note": payload.note.strip() or f"Unit {unit['unit_code']} assigned (Simulated — NOT real dispatch)"},
                ],
                "live_tracking_connected": False,
                "gps_source": "simulated_demo",
                "gps_progress": 0.0,
                "is_simulated": True,
                "assigned_at": now,
                "updated_at": now,
            }
            store.setdefault("ambulances", []).insert(0, amb_rec)
            push_notification(
                store,
                "patient",
                f"Simulated Unit Assigned: {unit['unit_code']}",
                f"Request {req['id']} assigned a simulated unit (ETA est. {est_mins} min). Demo only — call 112 for real dispatch.",
                severity="info",
                recipient_id=req["patient_id"],
            )
            _notify_consented_family(
                store,
                req.get("patient_id"),
                f"Family Update: Unit Assigned (Simulated)",
                f"A simulated unit ({unit['unit_code']}) was assigned for {req['id']}. Demo only — not live dispatch.",
                required_scopes=("ambulance_tracking", "emergency_status", "emergency_notifications"),
                severity="info",
            )
            save_store(store)

        record_audit_event(
            "ambulance", "unit_assigned", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="ambulance_dispatch", resource_id=amb_id,
            metadata={"unit_id": unit_id, "request_id": req["id"]},
        )
        return {"dispatch": amb_rec, "unit": unit}

    @router.post("/dispatches/{amb_id}/transition")
    def transition_dispatch(
        amb_id: str,
        payload: DispatchTransitionPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                disp = _pg_coord().transition_dispatch(
                    user=user, amb_code=amb_id, new_status_label=payload.status, note=payload.note, eta_mins=payload.eta_mins
                )
                return {"dispatch": disp}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            amb = next((a for a in store.get("ambulances", []) if a["id"] == amb_id), None)
            if not amb:
                raise HTTPException(status_code=404, detail="Ambulance dispatch not found.")

            if user["role"] == "patient":
                if amb.get("patient_id") != user["id"] or payload.status != "Cancelled":
                    raise HTTPException(status_code=403, detail="Patients may only cancel their own dispatch request.")
            elif user["role"] in ("hospital_admin", "ambulance_operator"):
                if user.get("hospital_id") and amb.get("destination_hospital_id") != user.get("hospital_id"):
                    raise HTTPException(status_code=403, detail="Not authorized for this hospital's dispatch.")
            elif user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="Insufficient permissions.")

            curr = amb.get("status", "Request submitted")
            allowed_next = DISPATCH_TRANSITIONS.get(curr, set())
            if payload.status not in allowed_next:
                raise HTTPException(status_code=409, detail=f"Invalid transition: {curr} -> {payload.status}.")

            now = _now_iso()
            amb["status"] = payload.status
            if payload.eta_mins is not None:
                amb["eta_mins"] = payload.eta_mins
            if payload.current_lat is not None and payload.current_lng is not None:
                amb["current_lat"] = round(payload.current_lat, 5)
                amb["current_lng"] = round(payload.current_lng, 5)
                amb["gps_source"] = "simulated_demo"
                amb["live_tracking_connected"] = False
            else:
                hosp = next((h for h in store.get("hospitals", []) if h["id"] == amb.get("destination_hospital_id")), None)
                p_lat, p_lng = float(amb.get("pickup_lat", 17.4239)), float(amb.get("pickup_lng", 78.4483))
                h_lat, h_lng = (float(hosp["lat"]), float(hosp["lng"])) if hosp else (p_lat + 0.02, p_lng + 0.02)
                if payload.status == "Ambulance on the way":
                    amb["current_lat"] = round(p_lat * 0.75 + h_lat * 0.25, 5)
                    amb["current_lng"] = round(p_lng * 0.75 + h_lng * 0.25, 5)
                    amb["gps_progress"] = 0.25
                elif payload.status == "Arrived at pickup":
                    amb["current_lat"] = p_lat
                    amb["current_lng"] = p_lng
                    amb["gps_progress"] = 0.05
                elif payload.status == "Patient picked up":
                    amb["current_lat"] = round((p_lat + h_lat) / 2, 5)
                    amb["current_lng"] = round((p_lng + h_lng) / 2, 5)
                    amb["gps_progress"] = 0.5
                elif payload.status in ("Arrived at hospital", "Handover completed"):
                    amb["current_lat"] = h_lat
                    amb["current_lng"] = h_lng
                    amb["eta_mins"] = 0
                    amb["gps_progress"] = 1.0
                amb["gps_source"] = "simulated_demo"
                amb["live_tracking_connected"] = False
            amb["updated_at"] = now
            amb.setdefault("status_history", []).append({
                "status": payload.status,
                "at": now,
                "actor": user["id"],
                "note": payload.note.strip() or f"Simulated update by {user['role']}",
            })

            # Keep linked emergency request timeline synchronized
            if amb.get("emergency_request_id"):
                linked_req = next((r for r in store.get("emergency_requests", []) if r["id"] == amb["emergency_request_id"]), None)
                if linked_req:
                    linked_req.setdefault("status_history", []).append({
                        "status": f"Transport: {payload.status} (Simulated)",
                        "at": now,
                        "note": payload.note.strip() or f"Updated by {user['role']} (demo only).",
                    })
                    linked_req["updated_at"] = now

            # Release unit on terminal status
            if payload.status in ("Handover completed", "Cancelled") and amb.get("unit_id"):
                for u in _ensure_units(store):
                    if u["unit_id"] == amb["unit_id"]:
                        u["operational_status"] = "available"
                        u["assigned_request_id"] = None
                        u["last_location_at"] = now

            push_notification(
                store,
                "patient",
                f"Transport Status: {payload.status}",
                f"Simulated dispatch {amb_id} updated to {payload.status}.",
                severity="success" if payload.status in ("Arrived at hospital", "Handover completed") else "info",
                recipient_id=amb.get("patient_id"),
            )
            _notify_consented_family(
                store,
                amb.get("patient_id"),
                f"Family Update: {payload.status} (Simulated)",
                f"Shared simulated transport {amb_id} is now '{payload.status}'. Not live dispatch.",
                required_scopes=("ambulance_tracking", "emergency_status", "emergency_notifications"),
                severity="info",
            )
            save_store(store)
        return {"dispatch": amb}

    @router.post("/dispatches/{amb_id}/simulate-gps")
    def simulate_dispatch_gps(
        amb_id: str,
        payload: SimulateGpsPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        """
        Explicitly simulated GPS step for demo walkthroughs ONLY.
        Restricted to ambulance_operator, hospital_admin, and platform_admin.
        Never represents live satellite/AVL tracking.
        """
        if user["role"] not in ("ambulance_operator", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only operators or authorized admins may move simulated GPS markers.")
        if is_postgres():
            raise HTTPException(status_code=503, detail="Simulated GPS demo stepper is JSON showcase mode only.")
        with _COORD_LOCK:
            store = load_store()
            amb = next((a for a in store.get("ambulances", []) if a["id"] == amb_id), None)
            if not amb:
                raise HTTPException(status_code=404, detail="Ambulance dispatch not found.")
            if user["role"] in ("hospital_admin", "ambulance_operator") and user.get("hospital_id") and amb.get("destination_hospital_id") != user.get("hospital_id"):
                raise HTTPException(status_code=403, detail="Not authorized for this hospital's dispatch.")

            hosp = next((h for h in store.get("hospitals", []) if h["id"] == amb.get("destination_hospital_id")), None)
            p_lat, p_lng = float(amb.get("pickup_lat", 17.4239)), float(amb.get("pickup_lng", 78.4483))
            h_lat, h_lng = (float(hosp["lat"]), float(hosp["lng"])) if hosp else (p_lat + 0.02, p_lng + 0.02)

            if payload.progress is not None:
                prog = max(0.0, min(1.0, float(payload.progress)))
            else:
                curr_prog = float(amb.get("gps_progress", 0.0))
                prog = round(min(1.0, curr_prog + float(payload.step or 0.18)), 3)

            # Slight curve off straight line so route motion feels clear on map
            arc = math.sin(prog * math.pi) * 0.0022
            lat = round(p_lat + (h_lat - p_lat) * prog + arc, 5)
            lng = round(p_lng + (h_lng - p_lng) * prog - arc * 0.6, 5)
            rem_km = _haversine_km(lat, lng, h_lat, h_lng)
            eta = 0 if prog >= 0.99 else max(1, int(round((rem_km * 1.35 / 24.0) * 60)))

            now = _now_iso()
            amb["current_lat"] = lat
            amb["current_lng"] = lng
            amb["gps_progress"] = prog
            amb["eta_mins"] = eta
            amb["gps_source"] = "simulated_demo"
            amb["live_tracking_connected"] = False
            amb["is_simulated"] = True
            amb["updated_at"] = now

            if prog >= 1.0 and amb.get("status") not in ("Arrived at hospital", "Handover completed", "Cancelled"):
                amb["status"] = "Arrived at hospital"
                amb.setdefault("status_history", []).append({
                    "status": "Arrived at hospital",
                    "at": now,
                    "actor": user["id"],
                    "note": "Simulated GPS reached hospital entrance (demo only).",
                })
                _notify_consented_family(
                    store,
                    amb.get("patient_id"),
                    "Family Update: Arrived at Hospital (Simulated)",
                    f"Simulated transport {amb_id} reached {amb.get('destination_hospital_name', 'hospital')}.",
                    required_scopes=("ambulance_tracking", "emergency_status", "emergency_notifications"),
                    severity="success",
                )
            elif prog >= 0.25 and amb.get("status") == "Ambulance assigned":
                amb["status"] = "Ambulance on the way"
                amb.setdefault("status_history", []).append({
                    "status": "Ambulance on the way",
                    "at": now,
                    "actor": user["id"],
                    "note": "Simulated GPS departed for pickup/hospital (demo only).",
                })

            save_store(store)
        return {
            "dispatch": amb,
            "gps_source": "simulated_demo",
            "live_tracking_connected": False,
            "progress": prog,
        }

    # --- Part B3/E: Unified 5-Dimension Emergency Request Detail, Clarification & Alternatives ---

    @router.get("/emergency-requests/{request_id}/detail")
    def emergency_request_detail(
        request_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return _pg_coord().emergency_request_detail(user=user, request_code=request_id)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
        req = next((r for r in store.get("emergency_requests", []) if r["id"] == request_id), None)
        if not req:
            raise HTTPException(status_code=404, detail="Emergency request not found.")
        allowed = (
            user["role"] == "platform_admin"
            or (user["role"] == "patient" and req.get("patient_id") == user["id"])
            or (user["role"] in ("hospital_admin", "doctor") and req.get("selected_hospital_id") == user.get("hospital_id"))
        )
        if not allowed:
            raise HTTPException(status_code=403, detail="Access denied to this emergency request.")

        hosp = next((h for h in store.get("hospitals", []) if h["id"] == req.get("selected_hospital_id")), None)
        disp = next((a for a in store.get("ambulances", []) if a.get("emergency_request_id") == request_id), None)
        notifs = [
            n for n in store.get("notifications", [])
            if (n.get("recipient_id") == user["id"] or user["role"] == "platform_admin")
            and request_id in f"{n.get('title', '')} {n.get('message', '')}"
        ]

        # 5 explicit, non-collapsed status dimensions (Part E)
        raw_st = req.get("status", "Submitted")
        disp_st = disp.get("status") if disp else None
        status_dimensions = {
            "emergency_request": raw_st,
            "hospital_acceptance": (
                "Accepted (Simulated)" if raw_st == "Accepted"
                else "Declined" if raw_st == "Rejected"
                else "Pending Hospital Confirmation" if hosp
                else "Hospital Not Selected"
            ),
            "ambulance_dispatch": disp_st or "Not Assigned",
            "transport_progress": (
                "Completed (Simulated)" if disp_st in ("Arrived at hospital", "Handover completed")
                else disp_st if disp_st in ("Ambulance on the way", "Arrived at pickup", "Patient picked up")
                else "Not Started"
            ),
            "handover": "Completed (Simulated)" if disp_st == "Handover completed" else "Pending",
        }

        route_estimate = None
        if hosp and req.get("lat") is not None and req.get("lng") is not None:
            km = round(max(1.0, _haversine_km(req["lat"], req["lng"], hosp["lat"], hosp["lng"]) * 1.35), 1)
            route_estimate = {
                "distance_km": km,
                "duration_mins": max(5, int(round((km / 24.0) * 60))),
                "traffic_aware": False,
                "live_tracking_connected": False,
                "disclaimer": "Estimate Only (Simulated) — not live traffic or active GPS tracking.",
            }

        # Alternatives when declined or unavailable
        alternatives = []
        if raw_st == "Rejected" or (hosp and compute_readiness_state(hosp)["state"] == "at_capacity"):
            for cand in store.get("hospitals", []):
                if cand["id"] == req.get("selected_hospital_id"):
                    continue
                rd = compute_readiness_state(cand)
                if rd["state"] in ("available", "limited"):
                    dist = round(_haversine_km(req["lat"], req["lng"], cand["lat"], cand["lng"]) * 1.35, 1)
                    alternatives.append({
                        "hospital": project_hospital(cand, include_operational=False),
                        "readiness": rd,
                        "estimated_distance_km": dist,
                        "note": "Suggested alternative (NOT auto-admitted — requires confirmation)",
                    })
            alternatives.sort(key=lambda x: x["estimated_distance_km"])
            alternatives = alternatives[:3]

        return {
            "request": req,
            "hospital": project_hospital(hosp, include_operational=False) if hosp else None,
            "hospital_readiness": compute_readiness_state(hosp) if hosp else None,
            "dispatch": disp,
            "status_dimensions": status_dimensions,
            "route_estimate": route_estimate,
            "notifications": notifs,
            "clarifications": req.get("clarifications", []),
            "alternatives": alternatives,
            "is_simulated": True,
        }

    @router.post("/emergency-requests/{request_id}/clarify")
    def request_clarification(
        request_id: str,
        payload: ClarificationPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("hospital_admin", "doctor", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only hospital staff may request clarification.")
        if is_postgres():
            try:
                return {"clarification": _pg_coord().request_clarification(user=user, request_code=request_id, message=payload.message)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            req = next((r for r in store.get("emergency_requests", []) if r["id"] == request_id), None)
            if not req:
                raise HTTPException(status_code=404, detail="Emergency request not found.")
            if user["role"] in ("hospital_admin", "doctor") and req.get("selected_hospital_id") != user.get("hospital_id"):
                raise HTTPException(status_code=403, detail="Not authorized for this hospital's request.")
            entry = {
                "id": f"CLR-{uuid.uuid4().hex[:6].upper()}",
                "by_role": user["role"],
                "message": payload.message.strip(),
                "at": _now_iso(),
            }
            req.setdefault("clarifications", []).append(entry)
            req["updated_at"] = entry["at"]
            push_notification(
                store,
                "patient",
                f"Clarification Requested: {request_id}",
                entry["message"],
                severity="warning",
                recipient_id=req.get("patient_id"),
            )
            save_store(store)
        return {"clarification": entry}

    # --- Part F: Scoped Emergency Control Centre (operational only, NO broad PHI!) ---

    @router.get("/control-centre")
    def control_centre_overview(
        q: Optional[str] = Query(default=None, max_length=120),
        status: Optional[str] = Query(default=None, max_length=64),
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("platform_admin", "hospital_admin"):
            raise HTTPException(status_code=403, detail="Control Centre requires operational admin permissions.")
        if is_postgres():
            try:
                return _pg_coord().control_centre_overview(user=user, q=q, status=status)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _COORD_LOCK:
            store = load_store()
            units = _ensure_units(store)
            save_store(store)

        reqs = store.get("emergency_requests", [])
        hospitals = store.get("hospitals", [])
        if user["role"] == "hospital_admin":
            hid = user.get("hospital_id")
            reqs = [r for r in reqs if r.get("selected_hospital_id") == hid]
            hospitals = [h for h in hospitals if h["id"] == hid]

        # Strip private clinical PHI (allergies, medical_history, contact_number, description)
        ops_reqs = []
        for r in reqs:
            row = {
                "id": r["id"],
                "category": r.get("category"),
                "selected_hospital_id": r.get("selected_hospital_id"),
                "selected_hospital_name": r.get("selected_hospital_name"),
                "status": r.get("status"),
                "transport_mode": r.get("transport_mode"),
                "is_simulated": r.get("is_simulated", True),
                "created_at": r.get("created_at"),
                "updated_at": r.get("updated_at"),
            }
            if q and q.lower() not in f"{row['id']} {row['category']} {row['selected_hospital_name']}".lower():
                continue
            if status and (row["status"] or "").lower() != status.lower():
                continue
            ops_reqs.append(row)

        readiness_list = [
            {
                "id": h["id"],
                "name": h["name"],
                "district": h["district"],
                "available_beds": h.get("available_beds"),
                "total_beds": h.get("total_beds"),
                "er_available": h.get("er_available"),
                "icu_available": h.get("icu_available"),
                "readiness": compute_readiness_state(h),
            }
            for h in hospitals
        ]

        return {
            "summary": {
                "active_requests": len([r for r in ops_reqs if r["status"] not in ("Rejected", "Cancelled", "Completed")]),
                "pending_hospital_decisions": len([r for r in ops_reqs if "Pending" in (r["status"] or "")]),
                "available_units": len([u for u in units if u["operational_status"] == "available"]),
                "assigned_units": len([u for u in units if u["operational_status"] != "available"]),
                "hospitals_requiring_attention": len([x for x in readiness_list if x["readiness"]["state"] in ("limited", "at_capacity", "unknown") or x["readiness"]["is_stale"]]),
            },
            "requests": ops_reqs,
            "units": units,
            "readiness": readiness_list,
            "live_tracking_connected": False,
            "is_simulated": True,
        }

    return router
