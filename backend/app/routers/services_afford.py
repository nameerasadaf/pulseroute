"""
PULSEROUTE Prescriptions, Recovery, Pharmacy, Labs, Blood & Affordability Router (Batch 05).

Covers Parts E, F, G, H, I, and J:
- Part E: Prescriptions (strictly clinician-authored — NO AI prescriptions!) & medication reminders/adherence.
- Part F: PULSE RECOVERY (discharge plans, follow-ups, daily care tasks, patient check-ins — zero auto-diagnosis).
- Part G: PULSE PHARMACY (simulated discovery, prescription-linked availability requests & explicit statuses).
- Part H: PULSE LABS (simulated lab directory, test catalogue, patient_requested vs clinician_ordered, synthetic reports).
- Part I: PULSE BLOOD (blood bank directory, group/component search, zero donor contact exposure, honest statuses).
- Part J: PULSE AFFORD (INR cost estimates, PM-JAY & Telangana Aarogyasri unverified reference links,
  masked/encrypted insurance policy management, preauth inquiries, non-clinical-quality Cost Check).

Fail-closed note: When STORAGE_BACKEND=postgres is active, endpoints explicitly return
HTTP 503 until Alembic revision 0008 SQL adapters are wired — zero silent JSON fallback.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.routers.family_care import has_caregiver_scope

_SA_LOCK = threading.Lock()

PHARMACY_STATUSES = (
    "Draft",
    "Submitted",
    "Awaiting pharmacy review",
    "Availability confirmed in demo",
    "Unavailable",
    "Cancelled",
    "Completed in demo",
)

SEED_PHARMACIES = [
    {
        "id": "PHARM-HYD-01",
        "name": "Banjara Care Pharmacy (Simulated)",
        "district": "Banjara Hills, Hyderabad",
        "operating_hours": "Open 24x7 (Demo)",
        "supports_delivery": True,
        "supports_pickup": True,
        "verification_status": "unverified",
        "inventory_status": "Simulated — verify with pharmacy",
        "is_simulated": True,
    },
    {
        "id": "PHARM-HYD-02",
        "name": "Secunderabad MedAssist Chemist (Simulated)",
        "district": "Secunderabad, Hyderabad",
        "operating_hours": "08:00–22:00 (Demo)",
        "supports_delivery": True,
        "supports_pickup": True,
        "verification_status": "unverified",
        "inventory_status": "Simulated — verify with pharmacy",
        "is_simulated": True,
    },
    {
        "id": "PHARM-HYD-03",
        "name": "Gachibowli Wellness Pharmacy (Simulated)",
        "district": "Gachibowli, Hyderabad",
        "operating_hours": "07:00–23:00 (Demo)",
        "supports_delivery": False,
        "supports_pickup": True,
        "verification_status": "unverified",
        "inventory_status": "Simulated — verify with pharmacy",
        "is_simulated": True,
    },
]

SEED_LABS = [
    {
        "id": "LAB-HYD-01",
        "name": "Deccan Diagnostics Lab (Simulated)",
        "district": "Somajiguda, Hyderabad",
        "accreditation": "Simulated Demo Entry (Unverified)",
        "supports_home_collection": True,
        "verification_status": "unverified",
        "is_simulated": True,
    },
    {
        "id": "LAB-HYD-02",
        "name": "Jubilee Clinical Path Lab (Simulated)",
        "district": "Jubilee Hills, Hyderabad",
        "accreditation": "Simulated Demo Entry (Unverified)",
        "supports_home_collection": True,
        "verification_status": "unverified",
        "is_simulated": True,
    },
]

SEED_LAB_TESTS = [
    {"code": "CBC", "name": "Complete Blood Count (CBC)", "estimated_price_inr": 350.0, "requires_clinician_order": False, "is_simulated": True},
    {"code": "LIPID", "name": "Lipid Profile", "estimated_price_inr": 650.0, "requires_clinician_order": False, "is_simulated": True},
    {"code": "HBA1C", "name": "HbA1c (Glycated Hemoglobin)", "estimated_price_inr": 500.0, "requires_clinician_order": False, "is_simulated": True},
    {"code": "TROP-I", "name": "Troponin-I Cardiac Marker", "estimated_price_inr": 1400.0, "requires_clinician_order": True, "is_simulated": True},
    {"code": "MRI-BR", "name": "MRI Brain (Plain)", "estimated_price_inr": 6500.0, "requires_clinician_order": True, "is_simulated": True},
]

SEED_BLOOD_BANKS = [
    {
        "id": "BB-HYD-01",
        "name": "Hyderabad Central Blood Centre (Simulated)",
        "district": "Nampally, Hyderabad",
        "contact_phone": "+91-40-0000-0101 (Demo)",
        "verification_status": "unverified",
        "availability_status": "simulated_availability",
        "inventory": {
            "O+": {"PRBC": "simulated_availability", "Platelets": "provider_confirmation_pending", "Plasma": "simulated_availability"},
            "A+": {"PRBC": "simulated_availability", "Platelets": "availability_unknown", "Plasma": "simulated_availability"},
            "B+": {"PRBC": "provider_confirmation_pending", "Platelets": "simulated_availability", "Plasma": "availability_unknown"},
            "AB-": {"PRBC": "provider_confirmation_pending", "Platelets": "availability_unknown", "Plasma": "availability_unknown"},
            "O-": {"PRBC": "availability_unknown", "Platelets": "availability_unknown", "Plasma": "availability_unknown"},
        },
        "is_simulated": True,
    },
    {
        "id": "BB-HYD-02",
        "name": "Secunderabad Community Blood Bank (Simulated)",
        "district": "Secunderabad, Hyderabad",
        "contact_phone": "+91-40-0000-0202 (Demo)",
        "verification_status": "unverified",
        "availability_status": "provider_confirmation_pending",
        "inventory": {
            "O+": {"PRBC": "provider_confirmation_pending", "Platelets": "availability_unknown", "Plasma": "simulated_availability"},
            "A+": {"PRBC": "availability_unknown", "Platelets": "simulated_availability", "Plasma": "availability_unknown"},
            "B-": {"PRBC": "provider_confirmation_pending", "Platelets": "availability_unknown", "Plasma": "availability_unknown"},
            "AB+": {"PRBC": "simulated_availability", "Platelets": "simulated_availability", "Plasma": "simulated_availability"},
        },
        "is_simulated": True,
    },
]

SEED_SCHEMES = [
    {
        "id": "SCH-PMJAY",
        "scheme_code": "pmjay",
        "name": "Ayushman Bharat — PM-JAY",
        "description": "National public health assurance scheme. Eligibility, coverage amounts, and empanelled hospitals must be confirmed directly on the official portal.",
        "official_source_url": "https://pmjay.gov.in/",
        "verification_status": "unverified_reference",
        "last_verified_date": None,
        "required_documents": ["Official ID (confirm current list on pmjay.gov.in)", "Beneficiary verification card if issued"],
        "integration_connected": False,
        "note": "Informational link only — PULSEROUTE has no live government API integration.",
    },
    {
        "id": "SCH-AAROGYASRI",
        "scheme_code": "aarogyasri",
        "name": "Rajiv Aarogyasri (Telangana)",
        "description": "Telangana state healthcare financial protection scheme. Verify current eligibility rules, packages, and participating hospitals on the official state portal.",
        "official_source_url": "https://aarogyasri.telangana.gov.in/",
        "verification_status": "unverified_reference",
        "last_verified_date": None,
        "required_documents": ["State-specified ration/health card (confirm on official portal)", "Valid photo ID"],
        "integration_connected": False,
        "note": "Informational link only — PULSEROUTE does not confirm eligibility or empanelment.",
    },
]

SEED_COST_ESTIMATES = [
    {"id": "EST-AMB-BLS", "service_category": "ambulance", "service_name": "Scheduled BLS Ambulance (10 km est.)", "provider_name": "Hyderabad Demo Transport", "base_inr": 1100.0, "additional_charges_inr": 350.0, "excluded_charges": "Waiting time, night surcharge, toll fees", "source": "Simulated tariff table", "verification_status": "unverified", "is_simulated": True},
    {"id": "EST-DOC-CARD", "service_category": "consultation", "service_name": "Cardiology OPD Consultation", "provider_name": "Banjara Cardiac Demo", "base_inr": 800.0, "additional_charges_inr": 100.0, "excluded_charges": "ECG, lab tests, prescribed medications", "source": "Simulated catalog", "verification_status": "unverified", "is_simulated": True},
    {"id": "EST-DOC-GEN", "service_category": "consultation", "service_name": "General Medicine Consultation", "provider_name": "Secunderabad Care Demo", "base_inr": 500.0, "additional_charges_inr": 50.0, "excluded_charges": "Diagnostics and procedures", "source": "Simulated catalog", "verification_status": "unverified", "is_simulated": True},
    {"id": "EST-LAB-CBC", "service_category": "laboratory", "service_name": "Complete Blood Count (CBC)", "provider_name": "Deccan Diagnostics Demo", "base_inr": 350.0, "additional_charges_inr": 150.0, "excluded_charges": "Home collection outside 5 km", "source": "Simulated lab tariff", "verification_status": "unverified", "is_simulated": True},
    {"id": "EST-HOSP-OBS", "service_category": "hospital", "service_name": "ER Observation Stay (6 hrs indicative)", "provider_name": "Hyderabad Multi-Specialty Demo", "base_inr": 2500.0, "additional_charges_inr": 1200.0, "excluded_charges": "Consumables, imaging, specialist fees, ICU upgrades", "source": "Simulated hospital range", "verification_status": "unverified", "is_simulated": True},
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fail_if_pg(is_postgres: Callable[[], bool]) -> None:
    if is_postgres():
        raise HTTPException(
            status_code=503,
            detail="Services/Affordability PostgreSQL SQL adapter requires Alembic revision 0008 activation. No JSON fallback executed.",
        )


def _mask_policy(num: str) -> str:
    cleaned = num.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


# --- Pydantic Payloads ---

class PrescriptionItemPayload(BaseModel):
    medicine_name: str = Field(..., min_length=2, max_length=120)
    dosage: str = Field(..., min_length=1, max_length=80)
    instructions: str = Field(..., min_length=2, max_length=240)
    duration: str = Field(default="", max_length=64)


class CreatePrescriptionPayload(BaseModel):
    patient_id: str = Field(..., min_length=2, max_length=64)
    consultation_id: Optional[str] = None
    items: list[PrescriptionItemPayload] = Field(..., min_length=1, max_length=20)
    notes: str = Field(default="", max_length=400)


class MedicationReminderPayload(BaseModel):
    medication_name: str = Field(..., min_length=2, max_length=120)
    schedule_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    dosage_label: str = Field(default="", max_length=80)
    prescription_id: Optional[str] = None


class AdherenceLogPayload(BaseModel):
    taken: bool
    note: str = Field(default="", max_length=200)


class DietPlanPayload(BaseModel):
    patient_id: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=120)
    restrictions: list[str] = Field(default_factory=list)
    guidelines: str = Field(..., min_length=4, max_length=600)
    hydration_target_glasses: int = Field(default=8, ge=1, le=24)


class DietLogPayload(BaseModel):
    meal_note: str = Field(..., min_length=2, max_length=240)
    water_glasses: int = Field(default=0, ge=0, le=20)
    restrictions_followed: bool = True


class DischargePlanPayload(BaseModel):
    patient_id: str = Field(..., min_length=2, max_length=64)
    instructions: str = Field(..., min_length=5, max_length=1000)
    follow_up_date: Optional[str] = None
    daily_tasks: list[str] = Field(default_factory=list)


class RecoveryCheckinPayload(BaseModel):
    symptoms_note: str = Field(..., min_length=2, max_length=500)
    completed_tasks: list[str] = Field(default_factory=list)
    shared_with_caregivers: bool = False


class PharmacyOrderCreatePayload(BaseModel):
    pharmacy_id: str
    prescription_id: str
    fulfillment_mode: str = Field(default="pickup", pattern="^(pickup|delivery)$")
    notes: str = Field(default="", max_length=300)


class PharmacyOrderStatusPayload(BaseModel):
    status: str
    estimated_total_inr: Optional[float] = Field(default=None, ge=0, le=500000)


class LabOrderCreatePayload(BaseModel):
    laboratory_id: str
    test_codes: list[str] = Field(..., min_length=1, max_length=10)
    collection_mode: str = Field(default="walk_in", pattern="^(walk_in|home_collection)$")
    scheduled_date: str = Field(..., min_length=10, max_length=10)
    clinician_ordered: bool = False


class LabOrderUpdatePayload(BaseModel):
    status: Optional[str] = None
    scheduled_date: Optional[str] = None


class BloodRequestCreatePayload(BaseModel):
    blood_bank_id: str
    blood_group: str = Field(..., min_length=2, max_length=4)
    component_type: str = Field(default="PRBC", pattern="^(PRBC|Platelets|Plasma|Whole Blood)$")
    units_needed: int = Field(..., ge=1, le=20)
    notes: str = Field(default="", max_length=300)


class BloodRequestStatusPayload(BaseModel):
    status: str = Field(..., pattern="^(provider_confirmation_pending|confirmed_demo|unavailable|cancelled)$")
    response_note: str = Field(default="", max_length=300)


class InsurancePolicyCreatePayload(BaseModel):
    payer_name: str = Field(..., min_length=2, max_length=120)
    policy_type: str = Field(..., pattern="^(private|employer|pmjay|aarogyasri)$")
    policy_number: str = Field(..., min_length=4, max_length=64)
    valid_until: Optional[str] = None
    coverage_summary_inr: Optional[float] = Field(default=None, ge=0, le=100000000)


class PreauthCreatePayload(BaseModel):
    policy_id: str
    hospital_id: str
    requested_amount_inr: float = Field(..., gt=0, le=100000000)
    notes: str = Field(default="", max_length=400)


class PreauthStatusPayload(BaseModel):
    status: str = Field(..., pattern="^(submitted|query_raised|approved_demo|rejected_demo|cancelled)$")
    note: str = Field(default="", max_length=300)


def create_services_afford_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    push_notification: Callable[..., dict[str, Any]],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., dict[str, Any]],
    is_postgres: Callable[[], bool] = lambda: False,
) -> APIRouter:
    router = APIRouter(tags=["Meds, Recovery, Pharmacy, Labs, Blood & Affordability"])
    _pg_sa_cache: dict[str, Any] = {}

    def _pg_sa():
        if "repo" not in _pg_sa_cache:
            from app.repositories.postgres_services_afford import PostgresServicesAffordRepository
            _pg_sa_cache["repo"] = PostgresServicesAffordRepository()
        return _pg_sa_cache["repo"]

    # =========================================================================
    # PART E: PRESCRIPTIONS & MEDICATION MANAGEMENT
    # =========================================================================

    @router.get("/api/services/prescriptions")
    def list_prescriptions(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"prescriptions": _pg_sa().list_prescriptions(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        all_rx = store.get("prescriptions", [])
        if user["role"] in ("doctor", "platform_admin"):
            scoped = all_rx
        else:
            scoped = [
                r for r in all_rx
                if r.get("patient_id") == user["id"]
                or has_caregiver_scope(store, user["id"], r.get("patient_id", ""), "medical_records")
            ]
        return {"prescriptions": scoped, "is_simulated": True}

    @router.post("/api/services/prescriptions")
    def create_prescription(
        payload: CreatePrescriptionPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("doctor", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized clinician accounts may create prescriptions.")
        if is_postgres():
            try:
                rx = _pg_sa().create_prescription(user=user, patient_id=payload.patient_id, items=[i.model_dump() for i in payload.items], notes=payload.notes)
                return {"prescription": rx}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        rx = {
            "id": f"RX-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": payload.patient_id,
            "clinician_id": user["id"],
            "doctor_name": user.get("name", "Clinician"),
            "consultation_id": payload.consultation_id,
            "date": datetime.now(timezone.utc).date().isoformat(),
            "items": [i.model_dump() for i in payload.items],
            "notes": payload.notes.strip(),
            "authored_by_role": user["role"],
            "ai_generated": False,
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("prescriptions", []).insert(0, rx)
            push_notification(
                store, "patient",
                f"New Prescription Recorded: {rx['id']}",
                "A clinician-authored demo prescription has been added to your account.",
                severity="info", recipient_id=payload.patient_id,
            )
            save_store(store)
        return {"prescription": rx}

    @router.get("/api/services/medication-reminders")
    def list_med_reminders(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"reminders": _pg_sa().list_med_reminders(user=user), "provenance": "patient_reported"}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        items = [r for r in store.get("medication_reminders", []) if r.get("patient_id") == user["id"]]
        return {"reminders": items, "provenance": "patient_reported"}

    @router.post("/api/services/medication-reminders")
    def create_med_reminder(
        payload: MedicationReminderPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                rem = _pg_sa().create_med_reminder(
                    user=user,
                    medication_name=payload.medication_name,
                    schedule_time=payload.schedule_time,
                    dosage_label=payload.dosage_label,
                )
                return {"reminder": rem}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        rem = {
            "id": f"MED-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "medication_name": payload.medication_name.strip(),
            "schedule_time": payload.schedule_time,
            "dosage_label": payload.dosage_label.strip(),
            "prescription_id": payload.prescription_id,
            "adherence_log": [],
            "provenance": "patient_reported",
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("medication_reminders", []).insert(0, rem)
            save_store(store)
        return {"reminder": rem}

    @router.post("/api/services/medication-reminders/{rem_id}/log")
    def log_med_adherence(
        rem_id: str,
        payload: AdherenceLogPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"reminder": _pg_sa().log_med_adherence(user=user, reminder_id=rem_id, taken=payload.taken, note=payload.note)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            rem = next((r for r in store.get("medication_reminders", []) if r["id"] == rem_id), None)
            if not rem:
                raise HTTPException(status_code=404, detail="Reminder not found.")
            if rem.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Only the patient may log their adherence.")
            entry = {"taken": payload.taken, "note": payload.note.strip(), "at": _now_iso(), "provenance": "patient_reported"}
            rem.setdefault("adherence_log", []).insert(0, entry)
            save_store(store)
        return {"reminder": rem}

    # =========================================================================
    # PART F: PULSE RECOVERY
    # =========================================================================

    @router.get("/api/services/recovery")
    def get_recovery_hub(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_sa().get_recovery_hub(user=user)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        pid = user["id"]
        plans = [p for p in store.get("discharge_plans", []) if p.get("patient_id") == pid or user["role"] in ("doctor", "platform_admin")]
        checkins = [c for c in store.get("recovery_checkins", []) if c.get("patient_id") == pid]
        apts = [a for a in store.get("appointments", []) if a.get("patient_id") == pid]
        rems = [r for r in store.get("medication_reminders", []) if r.get("patient_id") == pid]
        return {
            "discharge_plans": plans,
            "check_ins": checkins,
            "follow_up_appointments": apts[:5],
            "medication_reminders": rems[:5],
            "safety_guidance": "Contact a qualified healthcare professional for worsening symptoms. Call 112 immediately for emergencies.",
            "auto_diagnosis_enabled": False,
            "is_simulated": True,
        }

    @router.post("/api/services/recovery/discharge-plans")
    def create_discharge_plan(
        payload: DischargePlanPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized clinicians or hospital staff may publish discharge plans.")
        if is_postgres():
            try:
                plan = _pg_sa().create_discharge_plan(
                    user=user,
                    patient_id=payload.patient_id,
                    hospital_id=user.get("hospital_id") or "",
                    instructions=payload.instructions,
                    daily_tasks=payload.daily_tasks,
                )
                return {"plan": plan}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        plan = {
            "id": f"DPL-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": payload.patient_id,
            "authored_by": user.get("name", user["role"]),
            "instructions": payload.instructions.strip(),
            "follow_up_date": payload.follow_up_date,
            "daily_tasks": [t.strip() for t in payload.daily_tasks if t.strip()],
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("discharge_plans", []).insert(0, plan)
            save_store(store)
        return {"plan": plan}

    @router.post("/api/services/recovery/check-ins")
    def create_recovery_checkin(
        payload: RecoveryCheckinPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                entry = _pg_sa().create_recovery_checkin(
                    user=user,
                    symptoms_note=payload.symptoms_note,
                    completed_tasks=payload.completed_tasks,
                    shared_with_caregivers=payload.shared_with_caregivers,
                )
                return {
                    "check_in": entry,
                    "guidance": "Check-in saved. No automated diagnosis was generated. Contact your doctor if symptoms worsen or call 112 in an emergency.",
                }
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        entry = {
            "id": f"CHK-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "symptoms_note": payload.symptoms_note.strip(),
            "completed_tasks": payload.completed_tasks,
            "shared_with_caregivers": payload.shared_with_caregivers,
            "provenance": "patient_reported",
            "automated_diagnosis": None,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("recovery_checkins", []).insert(0, entry)
            save_store(store)
        return {
            "check_in": entry,
            "guidance": "Check-in saved. No automated diagnosis was generated. Contact your doctor if symptoms worsen or call 112 in an emergency.",
        }

    # =========================================================================
    # PART G: PULSE PHARMACY (SIMULATED)
    # =========================================================================

    @router.get("/api/services/pharmacies")
    def list_pharmacies(q: Optional[str] = Query(default=None)):
        if is_postgres():
            try:
                return {"pharmacies": _pg_sa().list_pharmacies(q=q), "is_simulated": True, "dispensing_enabled": False}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        now = _now_iso()
        items = [{**p, "last_updated_at": now} for p in SEED_PHARMACIES]
        if q:
            ql = q.lower()
            items = [p for p in items if ql in f"{p['name']} {p['district']}".lower()]
        return {"pharmacies": items, "is_simulated": True, "dispensing_enabled": False}

    @router.get("/api/services/pharmacy-orders")
    def list_pharmacy_orders(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"orders": _pg_sa().list_pharmacy_orders(user=user), "statuses": list(PHARMACY_STATUSES), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        all_o = store.get("pharmacy_orders", [])
        if user["role"] in ("platform_admin", "pharmacy_staff"):
            scoped = all_o if user["role"] == "platform_admin" else [o for o in all_o if o.get("pharmacy_id") == user.get("pharmacy_id")]
        else:
            scoped = [o for o in all_o if o.get("patient_id") == user["id"]]
        return {"orders": scoped, "statuses": list(PHARMACY_STATUSES), "is_simulated": True}

    @router.post("/api/services/pharmacy-orders")
    def create_pharmacy_order(
        payload: PharmacyOrderCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"order": _pg_sa().create_pharmacy_order(user=user, pharmacy_id=payload.pharmacy_id, fulfillment_mode=payload.fulfillment_mode)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        pharm = next((p for p in SEED_PHARMACIES if p["id"] == payload.pharmacy_id), None)
        if not pharm:
            raise HTTPException(status_code=404, detail="Pharmacy not found.")
        with _SA_LOCK:
            store = load_store()
            rx = next((r for r in store.get("prescriptions", []) if r["id"] == payload.prescription_id), None)
            if not rx:
                raise HTTPException(status_code=404, detail="Authorized prescription not found.")
            if rx.get("patient_id") != user["id"] and user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="You may only request fulfillment for your own prescription.")
            now = _now_iso()
            order = {
                "id": f"PHR-{uuid.uuid4().hex[:8].upper()}",
                "patient_id": user["id"],
                "pharmacy_id": pharm["id"],
                "pharmacy_name": pharm["name"],
                "prescription_id": rx["id"],
                "fulfillment_mode": payload.fulfillment_mode,
                "estimated_total_inr": 450.0,
                "status": "Awaiting pharmacy review",
                "notes": payload.notes.strip(),
                "substitution_allowed": False,
                "is_simulated": True,
                "created_at": now,
                "updated_at": now,
            }
            store.setdefault("pharmacy_orders", []).insert(0, order)
            push_notification(
                store, "patient",
                f"Pharmacy Request Submitted: {order['id']}",
                f"Awaiting simulated review from {pharm['name']}. No real dispensing occurs.",
                severity="info", recipient_id=user["id"],
            )
            save_store(store)
        return {"order": order}

    @router.patch("/api/services/pharmacy-orders/{order_id}/status")
    def update_pharmacy_order_status(
        order_id: str,
        payload: PharmacyOrderStatusPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if payload.status not in PHARMACY_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid status. Choose from: {PHARMACY_STATUSES}")
        if is_postgres():
            try:
                return {"order": _pg_sa().update_pharmacy_order_status(user=user, order_code=order_id, status_label=payload.status, estimated_total_inr=payload.estimated_total_inr)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            order = next((o for o in store.get("pharmacy_orders", []) if o["id"] == order_id), None)
            if not order:
                raise HTTPException(status_code=404, detail="Pharmacy order not found.")
            if user["role"] == "patient":
                if order.get("patient_id") != user["id"] or payload.status != "Cancelled":
                    raise HTTPException(status_code=403, detail="Patients may only cancel their own pharmacy request.")
            elif user["role"] == "pharmacy_staff":
                if order.get("pharmacy_id") != user.get("pharmacy_id"):
                    raise HTTPException(status_code=403, detail="Cross-pharmacy access denied.")
            elif user["role"] != "platform_admin":
                raise HTTPException(status_code=403, detail="Insufficient permissions.")
            order["status"] = payload.status
            if payload.estimated_total_inr is not None:
                order["estimated_total_inr"] = payload.estimated_total_inr
            order["updated_at"] = _now_iso()
            push_notification(
                store, "patient",
                f"Pharmacy Request {order_id}: {payload.status}",
                f"Simulated status update from {order['pharmacy_name']}.",
                severity="info", recipient_id=order.get("patient_id"),
            )
            save_store(store)
        return {"order": order}

    # =========================================================================
    # PART H: PULSE LABS (SIMULATED)
    # =========================================================================

    @router.get("/api/services/labs")
    def list_labs(q: Optional[str] = Query(default=None)):
        if is_postgres():
            try:
                tests = SEED_LAB_TESTS if not q else [t for t in SEED_LAB_TESTS if q.lower() in f"{t['code']} {t['name']}".lower()]
                return {"labs": _pg_sa().list_labs(), "tests": tests, "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        tests = SEED_LAB_TESTS
        if q:
            ql = q.lower()
            tests = [t for t in tests if ql in f"{t['code']} {t['name']}".lower()]
        return {"labs": SEED_LABS, "tests": tests, "is_simulated": True}

    @router.get("/api/services/lab-orders")
    def list_lab_orders(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"orders": _pg_sa().list_lab_orders(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        all_o = store.get("lab_orders", [])
        if user["role"] == "platform_admin":
            scoped = all_o
        elif user["role"] == "lab_staff":
            scoped = [o for o in all_o if o.get("laboratory_id") == user.get("laboratory_id")]
        else:
            scoped = [o for o in all_o if o.get("patient_id") == user["id"]]
        return {"orders": scoped, "is_simulated": True}

    @router.post("/api/services/lab-orders")
    def create_lab_order(
        payload: LabOrderCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        selected = [t for t in SEED_LAB_TESTS if t["code"] in payload.test_codes]
        if is_postgres():
            if not selected:
                raise HTTPException(status_code=400, detail="Select at least one valid test code.")
            if any(t["requires_clinician_order"] for t in selected) and user["role"] not in ("doctor", "platform_admin") and not payload.clinician_ordered:
                raise HTTPException(status_code=400, detail="Selected diagnostic test requires a clinician order.")
            est = sum(t["estimated_price_inr"] for t in selected) + (150.0 if payload.collection_mode == "home_collection" else 0.0)
            try:
                return {"order": _pg_sa().create_lab_order(user=user, laboratory_id=payload.laboratory_id, test_codes=[t["code"] for t in selected], collection_mode=payload.collection_mode, estimated_total_inr=est)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        lab = next((l for l in SEED_LABS if l["id"] == payload.laboratory_id), None)
        if not lab:
            raise HTTPException(status_code=404, detail="Laboratory not found.")
        selected = [t for t in SEED_LAB_TESTS if t["code"] in payload.test_codes]
        if not selected:
            raise HTTPException(status_code=400, detail="Select at least one valid test code.")
        requires_order = any(t["requires_clinician_order"] for t in selected)
        if requires_order and user["role"] not in ("doctor", "platform_admin") and not payload.clinician_ordered:
            raise HTTPException(status_code=400, detail="Selected diagnostic test requires a clinician order.")
        est = sum(t["estimated_price_inr"] for t in selected) + (150.0 if payload.collection_mode == "home_collection" else 0.0)
        order = {
            "id": f"LABO-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "laboratory_id": lab["id"],
            "laboratory_name": lab["name"],
            "test_codes": [t["code"] for t in selected],
            "test_names": [t["name"] for t in selected],
            "order_origin": "clinician_ordered" if (user["role"] == "doctor" or payload.clinician_ordered) else "patient_requested",
            "collection_mode": payload.collection_mode,
            "scheduled_date": payload.scheduled_date,
            "estimated_total_inr": est,
            "status": "requested",
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("lab_orders", []).insert(0, order)
            push_notification(
                store, "patient",
                f"Lab Booking Requested: {order['id']}",
                f"{lab['name']} on {payload.scheduled_date} (Simulated — no live lab integration).",
                severity="info", recipient_id=user["id"],
            )
            save_store(store)
        return {"order": order}

    @router.patch("/api/services/lab-orders/{order_id}")
    def update_lab_order(
        order_id: str,
        payload: LabOrderUpdatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"order": _pg_sa().update_lab_order(user=user, order_code=order_id, status=payload.status)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            order = next((o for o in store.get("lab_orders", []) if o["id"] == order_id), None)
            if not order:
                raise HTTPException(status_code=404, detail="Lab order not found.")
            allowed = (
                order.get("patient_id") == user["id"]
                or user["role"] == "platform_admin"
                or (user["role"] == "lab_staff" and order.get("laboratory_id") == user.get("laboratory_id"))
            )
            if not allowed:
                raise HTTPException(status_code=403, detail="Not authorized to modify this lab order.")
            if payload.scheduled_date:
                order["scheduled_date"] = payload.scheduled_date
            if payload.status:
                if user["role"] == "patient" and payload.status not in ("cancelled",):
                    raise HTTPException(status_code=403, detail="Patients may only cancel their lab request.")
                order["status"] = payload.status
            order["updated_at"] = _now_iso()
            save_store(store)
        return {"order": order}

    @router.get("/api/services/lab-reports")
    def list_lab_reports(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"reports": _pg_sa().list_lab_reports(user=user), "interpretation_note": "No automated medical interpretation is performed. Discuss reports with a qualified clinician.", "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        reports = [r for r in store.get("lab_reports", []) if r.get("patient_id") == user["id"] or user["role"] == "platform_admin"]
        return {
            "reports": reports,
            "interpretation_note": "No automated medical interpretation is performed. Discuss reports with a qualified clinician.",
            "is_simulated": True,
        }

    # =========================================================================
    # PART I: PULSE BLOOD (SIMULATED — ZERO DONOR CONTACT EXPOSURE)
    # =========================================================================

    @router.get("/api/services/blood-banks")
    def list_blood_banks(
        blood_group: Optional[str] = Query(default=None),
        component: Optional[str] = Query(default=None),
    ):
        # Reference simulated directory (no dedicated blood_banks table in 58-table schema; zero donor PII)
        now = _now_iso()
        out = []
        for bb in SEED_BLOOD_BANKS:
            inv = bb["inventory"]
            if blood_group:
                bg = blood_group.strip().upper()
                status = (inv.get(bg) or {}).get(component or "PRBC", "availability_unknown")
                out.append({
                    **{k: v for k, v in bb.items() if k != "inventory"},
                    "searched_group": bg,
                    "searched_component": component or "PRBC",
                    "availability_status": status,
                    "last_updated_at": now,
                })
            else:
                out.append({**bb, "last_updated_at": now})
        return {
            "blood_banks": out,
            "disclaimer": "Simulated inventory only. Availability is never guaranteed; no donor personal contact details are exposed.",
            "is_simulated": True,
        }

    @router.get("/api/services/blood-requests")
    def list_blood_requests(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"requests": _pg_sa().list_blood_requests(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        all_r = store.get("blood_requests", [])
        scoped = all_r if user["role"] in ("platform_admin", "hospital_admin") else [r for r in all_r if r.get("patient_id") == user["id"]]
        return {"requests": scoped, "is_simulated": True}

    @router.post("/api/services/blood-requests")
    def create_blood_request(
        payload: BloodRequestCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        bb = next((b for b in SEED_BLOOD_BANKS if b["id"] == payload.blood_bank_id), None)
        if not bb:
            raise HTTPException(status_code=404, detail="Blood bank not found.")
        if is_postgres():
            try:
                req = _pg_sa().create_blood_request(
                    user=user,
                    blood_bank_ref=bb["id"],
                    blood_bank_name=bb["name"],
                    blood_group=payload.blood_group,
                    component_type=payload.component_type,
                    units_needed=payload.units_needed,
                    notes=payload.notes,
                )
                return {"request": req}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        req = {
            "id": f"BLD-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "blood_bank_id": bb["id"],
            "blood_bank_name": bb["name"],
            "blood_group": payload.blood_group.upper(),
            "component_type": payload.component_type,
            "units_needed": payload.units_needed,
            "status": "provider_confirmation_pending",
            "notes": payload.notes.strip(),
            "response_note": "",
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("blood_requests", []).insert(0, req)
            push_notification(
                store, "patient",
                f"Blood Request Logged: {req['id']}",
                f"{req['blood_group']} {req['component_type']} ({req['units_needed']} units) — confirmation pending (Simulated).",
                severity="warning", recipient_id=user["id"],
            )
            save_store(store)
        return {"request": req}

    @router.patch("/api/services/blood-requests/{req_id}")
    def update_blood_request(
        req_id: str,
        payload: BloodRequestStatusPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"request": _pg_sa().update_blood_request(user=user, req_code=req_id, status=payload.status, response_note=payload.response_note)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            req = next((r for r in store.get("blood_requests", []) if r["id"] == req_id), None)
            if not req:
                raise HTTPException(status_code=404, detail="Blood request not found.")
            if user["role"] == "patient":
                if req.get("patient_id") != user["id"] or payload.status != "cancelled":
                    raise HTTPException(status_code=403, detail="Patients may only cancel their own blood request.")
            elif user["role"] not in ("platform_admin", "hospital_admin"):
                raise HTTPException(status_code=403, detail="Insufficient permissions.")
            req["status"] = payload.status
            req["response_note"] = payload.response_note.strip()
            req["updated_at"] = _now_iso()
            save_store(store)
        return {"request": req}

    # =========================================================================
    # PART J: PULSE AFFORD (ESTIMATES, SCHEMES, INSURANCE & COST CHECK)
    # =========================================================================

    @router.get("/api/afford/cost-estimates")
    def list_cost_estimates(category: Optional[str] = Query(default=None)):
        if is_postgres():
            try:
                return {"estimates": _pg_sa().list_cost_estimates(), "disclaimer": "Indicative INR estimates only — never guaranteed final bills.", "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        now = _now_iso()
        items = [
            {
                **e,
                "currency": "INR",
                "estimated_total_inr": round(e["base_inr"] + e["additional_charges_inr"], 2),
                "timestamp": now,
                "guaranteed_bill": False,
            }
            for e in SEED_COST_ESTIMATES
        ]
        if category:
            items = [e for e in items if e["service_category"] == category.lower()]
        return {"estimates": items, "disclaimer": "Indicative INR estimates only — never guaranteed final bills.", "is_simulated": True}

    @router.get("/api/afford/schemes")
    def list_schemes():
        if is_postgres():
            try:
                return {"schemes": _pg_sa().list_schemes(), "official_integration": False}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        return {"schemes": SEED_SCHEMES, "official_integration": False}

    @router.get("/api/afford/insurance-policies")
    def list_insurance_policies(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"policies": _pg_sa().list_insurance_policies(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        policies = [
            {k: v for k, v in p.items() if k != "policy_number_protected"}
            for p in store.get("insurance_policies", [])
            if p.get("patient_id") == user["id"] or user["role"] == "platform_admin"
        ]
        return {"policies": policies, "is_simulated": True}

    @router.post("/api/afford/insurance-policies")
    def add_insurance_policy(
        payload: InsurancePolicyCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                pol = _pg_sa().add_insurance_policy(
                    user=user,
                    payer_name=payload.payer_name,
                    policy_type=payload.policy_type,
                    policy_number=payload.policy_number,
                    valid_until=payload.valid_until,
                )
                return {"policy": pol}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        pol = {
            "id": f"POL-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "payer_name": payload.payer_name.strip(),
            "policy_type": payload.policy_type,
            "policy_number_masked": _mask_policy(payload.policy_number),
            "policy_number_last4": payload.policy_number.strip()[-4:],
            "valid_until": payload.valid_until,
            "coverage_summary_inr": payload.coverage_summary_inr,
            "verification_status": "unverified",
            "eligibility_confirmed": False,
            "is_simulated": True,
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("insurance_policies", []).insert(0, pol)
            save_store(store)
        record_audit_event(
            "insurance", "policy_added", outcome="success",
            actor_id=user["id"], actor_role=user["role"],
            resource_type="insurance_policy", resource_id=pol["id"],
        )
        return {"policy": pol}

    @router.get("/api/afford/preauth-requests")
    def list_preauth_requests(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return {"preauth_requests": _pg_sa().list_preauth_requests(user=user), "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        all_p = store.get("preauth_requests", [])
        if user["role"] in ("platform_admin", "insurance_support"):
            scoped = all_p
        elif user["role"] == "hospital_admin":
            scoped = [p for p in all_p if p.get("hospital_id") == user.get("hospital_id")]
        else:
            scoped = [p for p in all_p if p.get("patient_id") == user["id"]]
        return {"preauth_requests": scoped, "is_simulated": True}

    @router.post("/api/afford/preauth-requests")
    def create_preauth_request(
        payload: PreauthCreatePayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"preauth_request": _pg_sa().create_preauth_request(user=user, policy_id=payload.policy_id, hospital_id=payload.hospital_id, requested_amount_inr=payload.requested_amount_inr)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            pol = next((p for p in store.get("insurance_policies", []) if p["id"] == payload.policy_id), None)
            if not pol or pol.get("patient_id") != user["id"]:
                raise HTTPException(status_code=403, detail="Authorized insurance policy not found.")
            req = {
                "id": f"PRA-{uuid.uuid4().hex[:8].upper()}",
                "patient_id": user["id"],
                "policy_id": pol["id"],
                "payer_name": pol["payer_name"],
                "hospital_id": payload.hospital_id,
                "requested_amount_inr": payload.requested_amount_inr,
                "status": "submitted",
                "notes": payload.notes.strip(),
                "document_checklist": ["Policy card copy", "Government photo ID", "Treating doctor estimate"],
                "insurer_response_is_simulated": True,
                "blocks_emergency_care": False,
                "created_at": _now_iso(),
            }
            store.setdefault("preauth_requests", []).insert(0, req)
            push_notification(
                store, "patient",
                f"Insurance Preauth Logged: {req['id']}",
                f"Inquiry submitted for ₹{payload.requested_amount_inr:,.0f} (Simulated — never delays emergency care).",
                severity="info", recipient_id=user["id"],
            )
            save_store(store)
        return {"preauth_request": req}

    @router.patch("/api/afford/preauth-requests/{req_id}")
    def update_preauth_status(
        req_id: str,
        payload: PreauthStatusPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"preauth_request": _pg_sa().update_preauth_status(user=user, req_id=req_id, status=payload.status)}
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
            req = next((r for r in store.get("preauth_requests", []) if r["id"] == req_id), None)
            if not req:
                raise HTTPException(status_code=404, detail="Preauthorization request not found.")
            if user["role"] == "patient":
                if req.get("patient_id") != user["id"] or payload.status != "cancelled":
                    raise HTTPException(status_code=403, detail="Patients may only cancel their own preauth inquiry.")
            elif user["role"] not in ("platform_admin", "insurance_support", "hospital_admin"):
                raise HTTPException(status_code=403, detail="Insufficient permissions.")
            req["status"] = payload.status
            req["response_note"] = payload.note.strip()
            req["updated_at"] = _now_iso()
            save_store(store)
        return {"preauth_request": req}

    @router.get("/api/afford/cost-check")
    def cost_check(category: Optional[str] = Query(default=None)):
        if is_postgres():
            try:
                items = _pg_sa().list_cost_estimates()
                items.sort(key=lambda x: x["estimated_total_inr"])
                return {"comparisons": items, "ranking_disclaimer": "Sorted by indicative estimate only — NEVER a clinical quality ranking. Never delay emergency care for cost checks.", "is_simulated": True}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        now = _now_iso()
        items = [
            {
                **e,
                "estimated_total_inr": round(e["base_inr"] + e["additional_charges_inr"], 2),
                "freshness_timestamp": now,
                "scheme_note": "Verify PM-JAY / Telangana Aarogyasri applicability directly on official portals.",
            }
            for e in SEED_COST_ESTIMATES
        ]
        if category:
            items = [e for e in items if e["service_category"] == category.lower()]
        items.sort(key=lambda x: x["estimated_total_inr"])
        return {
            "comparisons": items,
            "ranking_disclaimer": "Sorted by indicative estimate only — NEVER a clinical quality ranking. Never delay emergency care for cost checks.",
            "is_simulated": True,
        }

    # --- Batch 07A: Diet & Nutrition (beside Medicines) ---

    @router.get("/api/services/diet")
    def get_diet_nutrition(user: dict[str, Any] = Depends(get_current_user)):
        if is_postgres():
            try:
                return _pg_sa().get_diet_hub(user=user)
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        with _SA_LOCK:
            store = load_store()
        pid = user["id"]
        plans = [p for p in store.get("diet_plans", []) if p.get("patient_id") == pid or user["role"] in ("doctor", "platform_admin")]
        logs = [l for l in store.get("diet_logs", []) if l.get("patient_id") == pid]
        total_water = sum(int(l.get("water_glasses", 0)) for l in logs[:10])
        return {
            "diet_plans": plans,
            "meal_logs": logs[:30],
            "hydration_glasses_recent": total_water,
            "note": "Patient-logged meals & hydration tracking. Clinician plans are explicitly labelled; no automated diet prescriptions.",
            "is_simulated": True,
        }

    @router.post("/api/services/diet/plans")
    def create_diet_plan(
        payload: DietPlanPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("doctor", "hospital_admin", "platform_admin"):
            raise HTTPException(status_code=403, detail="Only authorized clinicians may publish diet plans.")
        if is_postgres():
            try:
                return {"plan": _pg_sa().create_diet_plan(user=user, patient_id=payload.patient_id, title=payload.title, restrictions=payload.restrictions, guidelines=payload.guidelines, hydration_target_glasses=payload.hydration_target_glasses)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        plan = {
            "id": f"DIET-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": payload.patient_id,
            "authored_by": user.get("name", user["role"]),
            "title": payload.title.strip(),
            "restrictions": [r.strip() for r in payload.restrictions if r.strip()],
            "guidelines": payload.guidelines.strip(),
            "hydration_target_glasses": payload.hydration_target_glasses,
            "source_type": "clinician_provided_simulated",
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("diet_plans", []).insert(0, plan)
            save_store(store)
        return {"plan": plan}

    @router.post("/api/services/diet/logs")
    def log_diet_meal(
        payload: DietLogPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if is_postgres():
            try:
                return {"log": _pg_sa().log_diet_meal(user=user, meal_note=payload.meal_note, water_glasses=payload.water_glasses, restrictions_followed=payload.restrictions_followed)}
            except Exception:
                raise HTTPException(status_code=503, detail="Database service unavailable.")
        entry = {
            "id": f"MEAL-{uuid.uuid4().hex[:8].upper()}",
            "patient_id": user["id"],
            "meal_note": payload.meal_note.strip(),
            "water_glasses": payload.water_glasses,
            "restrictions_followed": payload.restrictions_followed,
            "provenance": "patient_reported",
            "created_at": _now_iso(),
        }
        with _SA_LOCK:
            store = load_store()
            store.setdefault("diet_logs", []).insert(0, entry)
            save_store(store)
        return {"log": entry}

    return router
