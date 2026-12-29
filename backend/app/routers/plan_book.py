"""
PULSEROUTE Plan & Book API Router (Part B — Non-Emergency Scheduled Services).

Strictly decoupled from emergency assistance (112 / emergency_requests).
Supports:
- Scheduled Ambulance Booking (operators, transparent fare estimate, 4-step request,
  cancel, reschedule, status history, simulation disclosure).
- Doctor Discovery & Appointment Booking (filters, simulated slot generation,
  double-booking lock, idempotency, cancel, reschedule).
- Unified My Bookings view (upcoming, pending, completed, cancelled).
- Provider-side availability & appointment status management (doctor own / hospital_admin scoped).

Works immediately in STORAGE_BACKEND=json mode (atomic store persistence with locking)
while preserving exact compatibility with revision `0007` PostgreSQL tables.
"""

from __future__ import annotations

import math
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.schemas.dto import project_doctor

_BOOK_LOCK = threading.Lock()

AMBULANCE_TIERS = [
    {
        "id": "patient_transport",
        "label": "Basic Patient Transport (PTV)",
        "description": "Non-emergency seated or stretcher transport between home and hospital.",
        "base_fare_inr": 650.0,
        "per_km_inr": 25.0,
        "equipment": ["Stretcher", "First Aid Kit"],
        "is_simulated": True,
    },
    {
        "id": "wheelchair",
        "label": "Wheelchair Accessible Van",
        "description": "Ramp-equipped transport for mobility-assisted clinic visits or discharges.",
        "base_fare_inr": 550.0,
        "per_km_inr": 22.0,
        "equipment": ["Wheelchair Ramp", "Seat Restraints"],
        "is_simulated": True,
    },
    {
        "id": "bls",
        "label": "Basic Life Support (BLS) — Scheduled",
        "description": "Oxygen-supported transport with attendant for planned transfers.",
        "base_fare_inr": 1100.0,
        "per_km_inr": 35.0,
        "equipment": ["Oxygen Cylinder", "Stretcher", "Suction Unit"],
        "is_simulated": True,
    },
    {
        "id": "als",
        "label": "Advanced Life Support (ALS) — Scheduled",
        "description": "ICU-grade scheduled inter-facility transport (subject to provider review).",
        "base_fare_inr": 2200.0,
        "per_km_inr": 55.0,
        "equipment": ["Ventilator Ready", "Multipara Monitor", "Defibrillator", "Oxygen"],
        "is_simulated": True,
    },
]

SIMULATED_OPERATORS = [
    {
        "id": "op-sim-hyd-01",
        "name": "Hyderabad Patient Transport Network (Simulated)",
        "operator_type": "simulated",
        "verification_status": "unverified",
        "region_code": "IN-TG-HYD",
        "tiers": ["patient_transport", "wheelchair", "bls", "als"],
        "is_simulated": True,
    },
    {
        "id": "op-sim-hyd-02",
        "name": "Deccan Mobility & Discharge Services (Simulated)",
        "operator_type": "simulated",
        "verification_status": "unverified",
        "region_code": "IN-TG-HYD",
        "tiers": ["patient_transport", "wheelchair", "bls"],
        "is_simulated": True,
    },
]

DEFAULT_SLOT_TIMES = ("09:30", "10:00", "10:30", "11:00", "11:30", "14:00", "14:30", "15:00", "15:30", "16:30")

_TIER_MAP = {t["id"]: t for t in AMBULANCE_TIERS}
_TERMINAL_AMB = {"CANCELLED", "COMPLETED"}
_TERMINAL_APT = {"CANCELLED", "COMPLETED", "NO_SHOW"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _parse_fee_num(raw: Any) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    if not raw:
        return 0.0
    digits = "".join(ch for ch in str(raw) if ch.isdigit() or ch == ".")
    try:
        return float(digits) if digits else 0.0
    except ValueError:
        return 0.0


def _validate_future_date(date_str: str) -> datetime.date:
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Date must use YYYY-MM-DD format.")
    today = datetime.now(timezone.utc).date()
    if d < today:
        raise HTTPException(status_code=400, detail="Cannot book a date in the past.")
    if d > today + timedelta(days=90):
        raise HTTPException(status_code=400, detail="Bookings are limited to 90 days in advance.")
    return d


def _compute_estimate(
    *,
    tier_id: str,
    pickup_lat: float,
    pickup_lng: float,
    dest_lat: float,
    dest_lng: float,
    journey_type: str,
    oxygen_required: bool = False,
    attendant_required: bool = False,
) -> dict[str, Any]:
    tier = _TIER_MAP.get(tier_id)
    if not tier:
        raise HTTPException(status_code=400, detail=f"Unsupported ambulance tier: {tier_id}")
    straight_km = _haversine_km(pickup_lat, pickup_lng, dest_lat, dest_lng)
    road_km = round(max(2.0, straight_km * 1.35), 1)
    trip_mult = 1.8 if journey_type == "return" else 1.0
    base_fare = round(tier["base_fare_inr"] * trip_mult, 2)
    distance_fare = round(road_km * tier["per_km_inr"] * trip_mult, 2)
    oxygen_fee = 350.0 if oxygen_required else 0.0
    attendant_fee = 250.0 if attendant_required else 0.0
    total = round(base_fare + distance_fare + oxygen_fee + attendant_fee, 2)
    duration_mins = max(12, int(round((road_km / 24.0) * 60)))
    return {
        "tier_id": tier_id,
        "tier_label": tier["label"],
        "journey_type": journey_type,
        "estimated_distance_km": road_km,
        "estimated_duration_mins": duration_mins,
        "currency": "INR",
        "breakdown": {
            "base_fare_inr": base_fare,
            "distance_fare_inr": distance_fare,
            "oxygen_addon_inr": oxygen_fee,
            "attendant_addon_inr": attendant_fee,
            "total_estimate_inr": total,
        },
        "estimate_only": True,
        "traffic_aware": False,
        "is_simulated": True,
        "disclaimer": (
            "Estimate Only (Simulated): based on straight-line distance × 1.35 road factor at 24 km/h. "
            "Not live traffic or a real ambulance booking. Call 112 for emergencies."
        ),
    }


# --- Pydantic Schemas ---

class AmbulanceEstimatePayload(BaseModel):
    tier_id: str = Field(..., min_length=2, max_length=40)
    pickup_lat: float = Field(default=17.4156, ge=-90, le=90)
    pickup_lng: float = Field(default=78.4346, ge=-180, le=180)
    dest_lat: float = Field(default=17.4399, ge=-90, le=90)
    dest_lng: float = Field(default=78.4983, ge=-180, le=180)
    journey_type: str = Field(default="one_way", pattern="^(one_way|return)$")
    oxygen_required: bool = False
    attendant_required: bool = False


class ScheduledAmbulanceCreatePayload(BaseModel):
    pickup_label: str = Field(..., min_length=3, max_length=240)
    pickup_lat: float = Field(default=17.4156, ge=-90, le=90)
    pickup_lng: float = Field(default=78.4346, ge=-180, le=180)
    destination_label: str = Field(..., min_length=3, max_length=240)
    destination_hospital_id: Optional[str] = Field(default=None, max_length=64)
    dest_lat: float = Field(default=17.4399, ge=-90, le=90)
    dest_lng: float = Field(default=78.4983, ge=-180, le=180)
    scheduled_date: str = Field(..., min_length=10, max_length=10)
    scheduled_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    journey_type: str = Field(default="one_way", pattern="^(one_way|return)$")
    tier_id: str = Field(..., min_length=2, max_length=40)
    wheelchair_required: bool = False
    stretcher_required: bool = False
    oxygen_required: bool = False
    attendant_required: bool = False
    notes: str = Field(default="", max_length=600)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class ReschedulePayload(BaseModel):
    scheduled_date: str = Field(..., min_length=10, max_length=10)
    scheduled_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    reason: str = Field(default="", max_length=300)


class CancelPayload(BaseModel):
    reason: str = Field(default="", max_length=300)


class BookAppointmentPayload(BaseModel):
    doctor_id: str = Field(..., min_length=2, max_length=64)
    consultation_mode: str = Field(default="in_person", pattern="^(in_person|video)$")
    scheduled_date: str = Field(..., min_length=10, max_length=10)
    slot_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    reason: str = Field(..., min_length=3, max_length=600)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class ProviderAppointmentStatusPayload(BaseModel):
    status: str = Field(..., pattern="^(CONFIRMED|CANCELLED|COMPLETED|NO_SHOW)$")
    notes: str = Field(default="", max_length=500)


class DoctorAvailabilityPayload(BaseModel):
    doctor_id: str = Field(..., min_length=2, max_length=64)
    slots: list[str] = Field(..., min_length=1, max_length=24)
    modes: list[str] = Field(default_factory=lambda: ["in_person", "video"])


def _doctor_matches_user(doc: dict[str, Any], user: dict[str, Any]) -> bool:
    if user["role"] == "platform_admin":
        return True
    if user["role"] == "hospital_admin":
        return doc.get("hospital_id") == user.get("hospital_id")
    if user["role"] == "doctor":
        return doc.get("hospital_id") == user.get("hospital_id") and (
            doc.get("name", "").lower() == user.get("name", "").lower()
            or doc.get("id") == user.get("staff_id")
        )
    return False


def create_plan_book_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    push_notification: Callable[..., dict[str, Any]],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., dict[str, Any]],
    is_postgres: Callable[[], bool] = lambda: False,
) -> APIRouter:
    router = APIRouter(prefix="/api/plan-book", tags=["Plan & Book"])
    _pg_book_cache: dict[str, Any] = {}

    def _pg_book():
        if "repo" not in _pg_book_cache:
            from app.repositories.postgres_booking import PostgresBookingRepository
            _pg_book_cache["repo"] = PostgresBookingRepository()
        return _pg_book_cache["repo"]

    # --- B2: Scheduled Ambulance Endpoints ---

    @router.get("/ambulance/operators")
    def list_ambulance_options():
        return {
            "tiers": AMBULANCE_TIERS,
            "operators": SIMULATED_OPERATORS,
            "is_simulated": True,
            "emergency_helpline": "112",
        }

    @router.post("/ambulance/estimate")
    def estimate_ambulance_fare(payload: AmbulanceEstimatePayload):
        return _compute_estimate(
            tier_id=payload.tier_id,
            pickup_lat=payload.pickup_lat,
            pickup_lng=payload.pickup_lng,
            dest_lat=payload.dest_lat,
            dest_lng=payload.dest_lng,
            journey_type=payload.journey_type,
            oxygen_required=payload.oxygen_required,
            attendant_required=payload.attendant_required,
        )

    @router.get("/ambulance/bookings")
    def list_ambulance_bookings(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"bookings": _pg_book().list_ambulance_bookings(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
        all_b = store.get("scheduled_ambulance_bookings", [])
        role = user["role"]
        if role == "platform_admin":
            scoped = all_b
        elif role == "hospital_admin":
            scoped = [b for b in all_b if b.get("destination_hospital_id") == user.get("hospital_id")]
        else:
            scoped = [b for b in all_b if b.get("patient_id") == user["id"]]
        return {"bookings": scoped, "is_simulated": True}

    @router.post("/ambulance/bookings")
    def create_ambulance_booking(
        request: Request,
        payload: ScheduledAmbulanceCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("patient", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only patient accounts may create scheduled ambulance bookings.")
        _validate_future_date(payload.scheduled_date)
        idem = (payload.idempotency_key or request.headers.get("Idempotency-Key") or "").strip() or None
        if is_postgres():
            try:
                est = _compute_estimate(
                    tier_id=payload.tier_id,
                    pickup_lat=payload.pickup_lat,
                    pickup_lng=payload.pickup_lng,
                    dest_lat=payload.dest_lat,
                    dest_lng=payload.dest_lng,
                    journey_type=payload.journey_type,
                    oxygen_required=payload.oxygen_required,
                    attendant_required=payload.attendant_required,
                )
                booking, replayed = _pg_book().create_ambulance_booking(
                    user=user, payload=payload.model_dump(), estimate=est, idempotency_key=idem
                )
                return {"booking": booking, "idempotent_replay": replayed}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")

        with _BOOK_LOCK:
            store = load_store()
            bookings = store.setdefault("scheduled_ambulance_bookings", [])
            if idem:
                dup = next((b for b in bookings if b.get("patient_id") == user["id"] and b.get("idempotency_key") == idem), None)
                if dup:
                    return {"booking": dup, "idempotent_replay": True}

            dest_lat, dest_lng = payload.dest_lat, payload.dest_lng
            dest_name = payload.destination_label
            if payload.destination_hospital_id:
                hosp = next((h for h in store.get("hospitals", []) if h["id"] == payload.destination_hospital_id), None)
                if not hosp:
                    raise HTTPException(status_code=404, detail="Selected destination hospital not found.")
                dest_lat, dest_lng = hosp["lat"], hosp["lng"]
                dest_name = hosp["name"]

            estimate = _compute_estimate(
                tier_id=payload.tier_id,
                pickup_lat=payload.pickup_lat,
                pickup_lng=payload.pickup_lng,
                dest_lat=dest_lat,
                dest_lng=dest_lng,
                journey_type=payload.journey_type,
                oxygen_required=payload.oxygen_required,
                attendant_required=payload.attendant_required,
            )
            booking_id = f"SAB-2026-{uuid.uuid4().hex[:6].upper()}"
            now = _now_iso()
            booking = {
                "id": booking_id,
                "booking_type": "ambulance",
                "patient_id": user["id"],
                "patient_name": user["name"],
                "idempotency_key": idem,
                "pickup_label": payload.pickup_label.strip(),
                "pickup_lat": payload.pickup_lat,
                "pickup_lng": payload.pickup_lng,
                "destination_label": dest_name,
                "destination_hospital_id": payload.destination_hospital_id,
                "scheduled_date": payload.scheduled_date,
                "scheduled_time": payload.scheduled_time,
                "journey_type": payload.journey_type,
                "tier_id": payload.tier_id,
                "tier_label": estimate["tier_label"],
                "requirements": {
                    "wheelchair": payload.wheelchair_required,
                    "stretcher": payload.stretcher_required,
                    "oxygen": payload.oxygen_required,
                    "attendant": payload.attendant_required,
                },
                "notes": payload.notes.strip(),
                "estimate": estimate,
                "status": "PENDING_PROVIDER_CONFIRMATION",
                "provider_confirmation": "Not confirmed — simulated request awaiting provider review",
                "status_history": [
                    {"status": "REQUESTED", "at": now, "note": "Submitted via Plan & Book"},
                    {"status": "PENDING_PROVIDER_CONFIRMATION", "at": now, "note": "Demo only — no real ambulance dispatched"},
                ],
                "is_simulated": True,
                "created_at": now,
                "updated_at": now,
            }
            bookings.insert(0, booking)
            push_notification(
                store,
                "patient",
                f"Scheduled Ambulance Request {booking_id}",
                f"Requested for {payload.scheduled_date} at {payload.scheduled_time} ({estimate['tier_label']}). Status: Pending provider confirmation (Simulated).",
                severity="info",
                recipient_id=user["id"],
            )
            save_store(store)

        record_audit_event(
            "plan_book", "ambulance_booking_created", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="scheduled_ambulance_booking", resource_id=booking_id,
        )
        return {"booking": booking}

    @router.post("/ambulance/bookings/{booking_id}/cancel")
    def cancel_ambulance_booking(
        booking_id: str,
        payload: CancelPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"booking": _pg_book().cancel_ambulance_booking(user=user, display_code=booking_id, reason=payload.reason)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            booking = next((b for b in store.get("scheduled_ambulance_bookings", []) if b["id"] == booking_id), None)
            if not booking:
                raise HTTPException(status_code=404, detail="Scheduled ambulance booking not found.")
            if user["role"] != "platform_admin" and booking.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Not authorized to cancel this booking.")
            if booking["status"] in _TERMINAL_AMB:
                raise HTTPException(status_code=409, detail=f"Booking already {booking['status']}.")
            now = _now_iso()
            booking["status"] = "CANCELLED"
            booking["cancellation_reason"] = payload.reason.strip() or "Cancelled by patient"
            booking["updated_at"] = now
            booking.setdefault("status_history", []).append({"status": "CANCELLED", "at": now, "note": booking["cancellation_reason"]})
            save_store(store)
        return {"booking": booking}

    @router.post("/ambulance/bookings/{booking_id}/reschedule")
    def reschedule_ambulance_booking(
        booking_id: str,
        payload: ReschedulePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        _validate_future_date(payload.scheduled_date)
        if is_postgres():
            try:
                return {"booking": _pg_book().reschedule_ambulance_booking(user=user, display_code=booking_id, scheduled_date=payload.scheduled_date, scheduled_time=payload.scheduled_time)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            booking = next((b for b in store.get("scheduled_ambulance_bookings", []) if b["id"] == booking_id), None)
            if not booking:
                raise HTTPException(status_code=404, detail="Scheduled ambulance booking not found.")
            if user["role"] != "platform_admin" and booking.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Not authorized to reschedule this booking.")
            if booking["status"] in _TERMINAL_AMB:
                raise HTTPException(status_code=409, detail="Cannot reschedule a cancelled or completed booking.")
            now = _now_iso()
            booking["scheduled_date"] = payload.scheduled_date
            booking["scheduled_time"] = payload.scheduled_time
            booking["status"] = "PENDING_PROVIDER_CONFIRMATION"
            booking["updated_at"] = now
            booking.setdefault("status_history", []).append({
                "status": "RESCHEDULED",
                "at": now,
                "note": f"Moved to {payload.scheduled_date} {payload.scheduled_time}. {payload.reason.strip()}".strip(),
            })
            save_store(store)
        return {"booking": booking}

    # --- B3: Doctor Discovery & Slot-Based Appointment Booking ---

    @router.get("/doctors")
    def search_doctors(
        search: Optional[str] = Query(default=None),
        speciality: Optional[str] = Query(default=None),
        hospital_id: Optional[str] = Query(default=None),
        mode: Optional[str] = Query(default=None),
        max_fee: Optional[float] = Query(default=None, ge=0),
        available_only: bool = Query(default=False),
    ):
        if is_postgres():
            try:
                out = _pg_book().search_doctors(
                    search=search,
                    speciality=speciality,
                    hospital_id=hospital_id,
                    mode=mode,
                    max_fee=max_fee,
                    available_only=available_only,
                )
                return {
                    "doctors": out,
                    "count": len(out),
                    "is_simulated": any(bool(d.get("is_simulated")) for d in out),
                }
            except Exception as exc:
                import logging
                logging.getLogger("pulseroute").warning("PG plan_book.search_doctors failed: %s", type(exc).__name__)
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
        custom_sched = store.get("doctor_schedules", {})
        out = []
        for d in store.get("doctors", []):
            safe = project_doctor(d)
            fee_num = _parse_fee_num(safe.get("consultation_fee"))
            modes = custom_sched.get(d["id"], {}).get("modes", ["in_person", "video"])
            safe["consultation_fee_num"] = fee_num
            safe["modes"] = modes
            safe["verification_status"] = "unverified"
            safe["schedule_is_simulated"] = True

            if search:
                q = search.strip().lower()
                if q not in safe.get("name", "").lower() and q not in safe.get("speciality", "").lower() and q not in safe.get("hospital_name", "").lower():
                    continue
            if speciality and speciality.lower() not in safe.get("speciality", "").lower():
                continue
            if hospital_id and safe.get("hospital_id") != hospital_id:
                continue
            if mode and mode not in modes:
                continue
            if max_fee is not None and fee_num > max_fee:
                continue
            if available_only and "off" in safe.get("availability", "").lower():
                continue
            out.append(safe)
        return {"doctors": out, "count": len(out), "is_simulated": True}

    @router.get("/doctors/{doctor_id}/slots")
    def get_doctor_slots(
        doctor_id: str,
        date: str = Query(..., min_length=10, max_length=10),
        mode: str = Query(default="in_person", pattern="^(in_person|video)$"),
    ):
        _validate_future_date(date)
        if is_postgres():
            try:
                slots = _pg_book().get_doctor_slots(doctor_id=doctor_id, date_str=date, mode=mode)
                return {
                    "doctor_id": doctor_id,
                    "date": date,
                    "mode": mode,
                    "slots": slots,
                    "is_simulated": any(bool(s.get("is_simulated")) for s in slots),
                }
            except Exception as exc:
                import logging
                logging.getLogger("pulseroute").warning("PG plan_book.get_doctor_slots failed: %s", type(exc).__name__)
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
        doc = next((d for d in store.get("doctors", []) if d["id"] == doctor_id), None)
        if not doc:
            raise HTTPException(status_code=404, detail="Doctor not found.")
        sched = store.get("doctor_schedules", {}).get(doctor_id, {})
        base_times = sched.get("slots", list(DEFAULT_SLOT_TIMES))
        modes = sched.get("modes", ["in_person", "video"])
        if mode not in modes:
            return {"doctor_id": doctor_id, "date": date, "mode": mode, "slots": [], "is_simulated": True}

        booked = {
            a.get("slot_time")
            for a in store.get("appointments", [])
            if a.get("doctor_id") == doctor_id
            and a.get("scheduled_date") == date
            and a.get("status", "").upper() not in _TERMINAL_APT
        }
        slots = [
            {
                "time": t,
                "available": t not in booked,
                "mode": mode,
                "video_provider_connected": False if mode == "video" else None,
                "video_status": "not_connected" if mode == "video" else None,
                "is_simulated": True,
            }
            for t in sorted(base_times)
        ]
        return {"doctor_id": doctor_id, "doctor_name": doc["name"], "date": date, "mode": mode, "slots": slots, "is_simulated": True}

    @router.post("/appointments")
    def book_appointment(
        request: Request,
        payload: BookAppointmentPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("patient", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only patient accounts may book appointments.")
        _validate_future_date(payload.scheduled_date)
        idem = (payload.idempotency_key or request.headers.get("Idempotency-Key") or "").strip() or None
        if is_postgres():
            try:
                apt, replayed = _pg_book().book_appointment_atomic(
                    user=user,
                    doctor_id=payload.doctor_id,
                    consultation_mode=payload.consultation_mode,
                    scheduled_date=payload.scheduled_date,
                    slot_time=payload.slot_time,
                    reason=payload.reason,
                    idempotency_key=idem,
                )
                return {"appointment": apt, "idempotent_replay": replayed}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")

        with _BOOK_LOCK:
            store = load_store()
            apts = store.setdefault("appointments", [])
            if idem:
                dup = next((a for a in apts if a.get("patient_id") == user["id"] and a.get("idempotency_key") == idem), None)
                if dup:
                    return {"appointment": dup, "idempotent_replay": True}

            doc = next((d for d in store.get("doctors", []) if d["id"] == payload.doctor_id), None)
            if not doc:
                raise HTTPException(status_code=404, detail="Doctor not found.")
            sched = store.get("doctor_schedules", {}).get(payload.doctor_id, {})
            valid_times = sched.get("slots", list(DEFAULT_SLOT_TIMES))
            if payload.slot_time not in valid_times:
                raise HTTPException(status_code=400, detail="Selected time slot is not available in this doctor's schedule.")

            # Exclusive slot lock check (prevents double-booking!)
            conflict = next(
                (
                    a for a in apts
                    if a.get("doctor_id") == payload.doctor_id
                    and a.get("scheduled_date") == payload.scheduled_date
                    and a.get("slot_time") == payload.slot_time
                    and a.get("status", "").upper() not in _TERMINAL_APT
                ),
                None,
            )
            if conflict:
                raise HTTPException(status_code=409, detail="This slot was just booked. Please select another time.")

            apt_id = f"APT-2026-{uuid.uuid4().hex[:6].upper()}"
            now = _now_iso()
            apt = {
                "id": apt_id,
                "booking_type": "appointment",
                "patient_id": user["id"],
                "patient_name": user["name"],
                "doctor_id": doc["id"],
                "doctor_name": doc["name"],
                "speciality": doc.get("speciality"),
                "hospital_id": doc.get("hospital_id"),
                "hospital_name": doc.get("hospital_name"),
                "scheduled_date": payload.scheduled_date,
                "slot_time": payload.slot_time,
                "date_time": f"{payload.scheduled_date} {payload.slot_time}",
                "mode": payload.consultation_mode,
                "consultation_fee": doc.get("consultation_fee"),
                "status": "PENDING_PROVIDER_CONFIRMATION",
                "notes": payload.reason.strip(),
                "idempotency_key": idem,
                "status_history": [
                    {"status": "REQUESTED", "at": now, "note": "Submitted via Plan & Book"},
                    {"status": "PENDING_PROVIDER_CONFIRMATION", "at": now, "note": "Simulated schedule — awaiting clinic review"},
                ],
                "is_simulated": True,
                "created_at": now,
                "updated_at": now,
            }
            apts.insert(0, apt)
            push_notification(
                store,
                "patient",
                f"Appointment Requested: {apt_id}",
                f"{doc['name']} on {payload.scheduled_date} at {payload.slot_time} ({payload.consultation_mode.replace('_', ' ')}). Pending confirmation (Simulated).",
                severity="info",
                recipient_id=user["id"],
            )
            push_notification(
                store,
                "doctor",
                f"New Appointment Request: {apt_id}",
                f"Slot {payload.scheduled_date} {payload.slot_time} requested (Simulated).",
                severity="info",
                hospital_id=doc.get("hospital_id"),
            )
            save_store(store)

        record_audit_event(
            "plan_book", "appointment_requested", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="appointment", resource_id=apt_id,
        )
        return {"appointment": apt}

    @router.post("/appointments/{apt_id}/cancel")
    def cancel_appointment(apt_id: str, payload: CancelPayload, user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"appointment": _pg_book().cancel_appointment_atomic(user=user, apt_code=apt_id, reason=payload.reason)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            apt = next((a for a in store.get("appointments", []) if a["id"] == apt_id), None)
            if not apt:
                raise HTTPException(status_code=404, detail="Appointment not found.")
            doc = next((d for d in store.get("doctors", []) if d["id"] == apt.get("doctor_id")), None)
            allowed = apt.get("patient_id") == user["id"] or (doc and _doctor_matches_user(doc, user))
            if not allowed:
                raise HTTPException(status_code=403, detail="Not authorized to cancel this appointment.")
            if apt.get("status", "").upper() in _TERMINAL_APT:
                raise HTTPException(status_code=409, detail="Appointment is already finalized.")
            now = _now_iso()
            apt["status"] = "CANCELLED"
            apt["cancellation_reason"] = payload.reason.strip() or f"Cancelled by {user['role']}"
            apt["updated_at"] = now
            apt.setdefault("status_history", []).append({"status": "CANCELLED", "at": now, "note": apt["cancellation_reason"]})
            save_store(store)
        return {"appointment": apt}

    @router.post("/appointments/{apt_id}/reschedule")
    def reschedule_appointment(apt_id: str, payload: ReschedulePayload, user: dict[str, Any] = Depends(get_current_user)):
        _validate_future_date(payload.scheduled_date)
        if is_postgres():
            try:
                apt = _pg_book().reschedule_appointment_atomic(
                    user=user,
                    apt_code=apt_id,
                    scheduled_date=payload.scheduled_date,
                    slot_time=payload.scheduled_time,
                    reason=payload.reason,
                )
                return {"appointment": apt}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            apts = store.get("appointments", [])
            apt = next((a for a in apts if a["id"] == apt_id), None)
            if not apt:
                raise HTTPException(status_code=404, detail="Appointment not found.")
            if user["role"] != "platform_admin" and apt.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Not authorized to reschedule this appointment.")
            if apt.get("status", "").upper() in _TERMINAL_APT:
                raise HTTPException(status_code=409, detail="Cannot reschedule a finalized appointment.")
            sched = store.get("doctor_schedules", {}).get(apt.get("doctor_id"), {})
            valid_times = sched.get("slots", list(DEFAULT_SLOT_TIMES))
            if payload.scheduled_time not in valid_times:
                raise HTTPException(status_code=400, detail="Selected time slot is not available in this doctor's schedule.")
            conflict = next(
                (
                    a for a in apts
                    if a["id"] != apt_id
                    and a.get("doctor_id") == apt.get("doctor_id")
                    and a.get("scheduled_date") == payload.scheduled_date
                    and a.get("slot_time") == payload.scheduled_time
                    and a.get("status", "").upper() not in _TERMINAL_APT
                ),
                None,
            )
            if conflict:
                raise HTTPException(status_code=409, detail="Selected new slot is already booked.")
            now = _now_iso()
            apt["scheduled_date"] = payload.scheduled_date
            apt["slot_time"] = payload.slot_time
            apt["date_time"] = f"{payload.scheduled_date} {payload.slot_time}"
            apt["status"] = "PENDING_PROVIDER_CONFIRMATION"
            apt["updated_at"] = now
            apt.setdefault("status_history", []).append({"status": "RESCHEDULED", "at": now, "note": f"Moved to {payload.scheduled_date} {payload.slot_time}"})
            save_store(store)
        return {"appointment": apt}

    # --- B6: Unified My Bookings ---

    @router.get("/my-bookings")
    def my_bookings(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_book().list_my_bookings(user=user)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
        role = user["role"]
        ambs = store.get("scheduled_ambulance_bookings", [])
        apts = store.get("appointments", [])
        if role == "platform_admin":
            vis_amb, vis_apt = ambs, apts
        elif role == "hospital_admin":
            hid = user.get("hospital_id")
            vis_amb = [b for b in ambs if b.get("destination_hospital_id") == hid]
            vis_apt = [a for a in apts if a.get("hospital_id") == hid]
        elif role == "doctor":
            doc_ids = {d["id"] for d in store.get("doctors", []) if _doctor_matches_user(d, user)}
            vis_amb = []
            vis_apt = [a for a in apts if a.get("doctor_id") in doc_ids]
        else:
            vis_amb = [b for b in ambs if b.get("patient_id") == user["id"]]
            vis_apt = [a for a in apts if a.get("patient_id") == user["id"]]

        def _norm(item: dict[str, Any], btype: str) -> dict[str, Any]:
            return {**item, "booking_type": btype}

        combined = [_norm(b, "ambulance") for b in vis_amb] + [_norm(a, "appointment") for a in vis_apt]
        return {
            "bookings": combined,
            "upcoming": [b for b in combined if str(b.get("status", "")).upper() in {"CONFIRMED", "SCHEDULED", "SCHEDULED (DEMO)", "SCHEDULED_DEMO"}],
            "pending": [b for b in combined if "PENDING" in str(b.get("status", "")).upper() or "REQUESTED" in str(b.get("status", "")).upper()],
            "completed": [b for b in combined if str(b.get("status", "")).upper() == "COMPLETED"],
            "cancelled": [b for b in combined if str(b.get("status", "")).upper() in {"CANCELLED", "NO_SHOW"}],
            "is_simulated": True,
        }

    # --- B7: Provider-Side Availability & Status Actions ---

    @router.patch("/appointments/{apt_id}/status")
    def provider_update_appointment_status(
        apt_id: str,
        payload: ProviderAppointmentStatusPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized providers may update appointment status.")
        if is_postgres():
            try:
                apt = _pg_book().provider_update_appointment_status(user=user, apt_code=apt_id, status_label=payload.status)
                return {"appointment": apt}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except Exception as exc:
                import logging
                logging.getLogger("pulseroute").warning("PG plan_book.provider_update_appointment_status failed: %s", type(exc).__name__)
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            apt = next((a for a in store.get("appointments", []) if a["id"] == apt_id), None)
            if not apt:
                raise HTTPException(status_code=404, detail="Appointment not found.")
            doc = next((d for d in store.get("doctors", []) if d["id"] == apt.get("doctor_id")), None)
            if not doc or not _doctor_matches_user(doc, user):
                raise HTTPException(status_code=403, detail="Not authorized for this doctor or facility.")
            now = _now_iso()
            apt["status"] = payload.status
            apt["updated_at"] = now
            apt.setdefault("status_history", []).append({
                "status": payload.status,
                "at": now,
                "note": payload.notes.strip() or f"Updated by {user['role']} (Simulated)",
            })
            push_notification(
                store,
                "patient",
                f"Appointment {apt_id}: {payload.status.title()}",
                f"Status updated for {apt.get('doctor_name', 'doctor')} ({apt.get('date_time', '')}). Simulated demo confirmation.",
                severity="success" if payload.status == "CONFIRMED" else "info",
                recipient_id=apt.get("patient_id"),
            )
            save_store(store)
        return {"appointment": apt}

    @router.post("/doctor-availability")
    def update_doctor_availability(
        payload: DoctorAvailabilityPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized clinicians or hospital admins may manage availability.")
        if is_postgres():
            try:
                schedule = _pg_book().update_doctor_availability(
                    user=user,
                    doctor_id=payload.doctor_id,
                    slots=payload.slots,
                    modes=payload.modes,
                )
                return {"doctor_id": payload.doctor_id, "schedule": schedule}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _BOOK_LOCK:
            store = load_store()
            doc = next((d for d in store.get("doctors", []) if d["id"] == payload.doctor_id), None)
            if not doc:
                raise HTTPException(status_code=404, detail="Doctor not found.")
            if not _doctor_matches_user(doc, user):
                raise HTTPException(status_code=403, detail="Not authorized to modify this doctor's schedule.")
            valid_slots = sorted({s.strip() for s in payload.slots if len(s.strip()) == 5 and ":" in s})
            valid_modes = [m for m in payload.modes if m in ("in_person", "video")] or ["in_person"]
            store.setdefault("doctor_schedules", {})[payload.doctor_id] = {
                "slots": valid_slots,
                "modes": valid_modes,
                "updated_by": user["id"],
                "updated_at": _now_iso(),
                "is_simulated": True,
            }
            save_store(store)
        return {"doctor_id": payload.doctor_id, "schedule": store["doctor_schedules"][payload.doctor_id]}

    return router
