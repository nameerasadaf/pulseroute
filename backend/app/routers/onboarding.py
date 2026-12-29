"""Hospital & Doctor onboarding and platform_admin verification router.

Supports both JSON and PostgreSQL modes cleanly with zero silent fallback
and zero fabricated capacity or appointment numbers.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

_pg_ob_instance = None


def _pg_ob():
    global _pg_ob_instance
    if _pg_ob_instance is None:
        from app.repositories.postgres_onboarding import PostgresOnboardingRepository
        _pg_ob_instance = PostgresOnboardingRepository()
    return _pg_ob_instance


class HospitalOnboardingPayload(BaseModel):
    region_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    district: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=4, max_length=300)
    phone: str = Field(min_length=6, max_length=32)
    tier: str = Field(default="Secondary", min_length=2, max_length=64)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    hfr_facility_id: str | None = Field(default=None, max_length=64)
    accreditation: str | None = Field(default=None, max_length=120)


class DoctorOnboardingPayload(BaseModel):
    hospital_id: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=140)
    speciality: str = Field(min_length=2, max_length=100)
    qualification: str | None = Field(default=None, max_length=120)
    registration_number: str | None = Field(default=None, max_length=64)
    experience_years: int | None = Field(default=None, ge=0, le=70)
    languages: list[str] = Field(default_factory=list)
    consultation_fee_inr: float | None = Field(default=None, ge=0.0, le=50000.0)


class VerifyHospitalPayload(BaseModel):
    decision: Literal["verified", "unverified", "suspended"]
    notes: str | None = Field(default=None, max_length=240)


class VerifyDoctorPayload(BaseModel):
    decision: Literal["verified", "unverified"]
    notes: str | None = Field(default=None, max_length=240)


def create_onboarding_router(
    *,
    load_store: Callable[[], dict[str, Any]],
    save_store: Callable[[dict[str, Any]], None],
    get_current_user: Callable[..., dict[str, Any]],
    record_audit_event: Callable[..., None],
    is_postgres: Callable[[], bool],
) -> APIRouter:
    router = APIRouter(tags=["onboarding"])

    @router.get("/api/onboarding/regions")
    def list_regions():
        if is_postgres():
            return {"regions": _pg_ob().list_regions()}
        store = load_store()
        reg = store.get("region") or {}
        return {
            "regions": [
                {
                    "id": reg.get("code", "IN-TG-HYD"),
                    "code": reg.get("code", "IN-TG-HYD"),
                    "name": reg.get("name", "Hyderabad"),
                    "state_code": "IN-TG",
                    "country_code": "IN",
                    "emergency_number": reg.get("emergency_number", "112"),
                }
            ]
        }

    @router.post("/api/onboarding/hospitals")
    def onboard_hospital(
        payload: HospitalOnboardingPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] != "platform_admin":
            raise HTTPException(status_code=403, detail="Only platform administrators may register new hospitals.")
        if is_postgres():
            try:
                hosp = _pg_ob().create_hospital_onboarding(
                    user=user,
                    region_id=payload.region_id,
                    name=payload.name,
                    district=payload.district,
                    address=payload.address,
                    phone=payload.phone,
                    tier=payload.tier,
                    lat=payload.lat,
                    lng=payload.lng,
                    hfr_facility_id=payload.hfr_facility_id,
                    accreditation=payload.accreditation,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            record_audit_event(
                "onboarding",
                "hospital_registered",
                outcome="success",
                actor_id=user["id"],
                actor_role=user["role"],
                resource_type="hospital",
                resource_id=hosp["id"],
                metadata={"verification_status": "pending_review"},
            )
            return {"hospital": hosp}

        store = load_store()
        hid = f"HOSP-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        hosp = {
            "id": hid,
            "region_id": payload.region_id,
            "name": payload.name.strip(),
            "district": payload.district.strip(),
            "address": payload.address.strip(),
            "phone": payload.phone.strip(),
            "tier": payload.tier.strip(),
            "lat": payload.lat,
            "lng": payload.lng,
            "hfr_facility_id": (payload.hfr_facility_id or "").strip() or None,
            "accreditation": (payload.accreditation or "").strip() or None,
            "verification_status": "pending_review",
            "is_active": False,
            "is_simulated": False,
            "total_beds": 0,
            "available_beds": 0,
            "icu_total": 0,
            "icu_available": 0,
            "er_capacity": 0,
            "er_available": 0,
            "ventilators_available": 0,
            "doctors_on_duty": 0,
            "acceptance_status": "Pending Confirmation",
            "specialities": [],
            "equipment": [],
            "updated_at": now,
        }
        store.setdefault("hospitals", []).append(hosp)
        save_store(store)
        record_audit_event(
            "onboarding",
            "hospital_registered",
            outcome="success",
            actor_id=user["id"],
                actor_role=user["role"],
            resource_type="hospital",
            resource_id=hid,
            metadata={"verification_status": "pending_review"},
        )
        return {"hospital": hosp}

    @router.post("/api/onboarding/doctors")
    def onboard_doctor(
        payload: DoctorOnboardingPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] not in ("platform_admin", "hospital_admin"):
            raise HTTPException(status_code=403, detail="Only platform or hospital administrators may onboard doctors.")
        if user["role"] == "hospital_admin" and str(user.get("hospital_id") or "") != payload.hospital_id:
            raise HTTPException(status_code=403, detail="Hospital admins may only onboard doctors for their own hospital.")
        if is_postgres():
            try:
                doc = _pg_ob().create_doctor_onboarding(
                    user=user,
                    hospital_id=payload.hospital_id,
                    full_name=payload.full_name,
                    speciality=payload.speciality,
                    qualification=payload.qualification,
                    registration_number=payload.registration_number,
                    experience_years=payload.experience_years,
                    languages=payload.languages,
                    consultation_fee_inr=payload.consultation_fee_inr,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            record_audit_event(
                "onboarding",
                "doctor_registered",
                outcome="success",
                actor_id=user["id"],
                actor_role=user["role"],
                resource_type="doctor",
                resource_id=doc["id"],
                metadata={"hospital_id": doc["hospital_id"], "verification_status": "unverified"},
            )
            return {"doctor": doc}

        store = load_store()
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == payload.hospital_id), None)
        if not hosp:
            raise HTTPException(status_code=404, detail="Hospital not found.")
        did = f"DOC-{uuid.uuid4().hex[:8].upper()}"
        doc = {
            "id": did,
            "hospital_id": hosp["id"],
            "hospital_name": hosp["name"],
            "name": payload.full_name.strip(),
            "speciality": payload.speciality.strip(),
            "qualification": (payload.qualification or "").strip() or None,
            "registration_number": (payload.registration_number or "").strip() or None,
            "experience_years": payload.experience_years,
            "languages": [x.strip() for x in payload.languages if x.strip()],
            "consultation_fee_inr": payload.consultation_fee_inr,
            "verification_status": "unverified",
            "availability_status": "Pending Verification",
            "is_simulated": False,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        store.setdefault("doctors", []).append(doc)
        save_store(store)
        record_audit_event(
            "onboarding",
            "doctor_registered",
            outcome="success",
            actor_id=user["id"],
                actor_role=user["role"],
            resource_type="doctor",
            resource_id=did,
            metadata={"hospital_id": hosp["id"], "verification_status": "unverified"},
        )
        return {"doctor": doc}

    @router.get("/api/admin/onboarding/pending")
    def list_pending_onboarding(user: dict[str, Any] = Depends(get_current_user)):
        if user["role"] != "platform_admin":
            raise HTTPException(status_code=403, detail="Platform administrator access required.")
        if is_postgres():
            return _pg_ob().list_pending(user=user)
        store = load_store()
        pending_h = [
            h for h in store.get("hospitals", [])
            if h.get("verification_status") in ("pending_review", "unverified", "suspended")
            or h.get("is_active") is False
        ]
        h_name = {h["id"]: h["name"] for h in store.get("hospitals", [])}
        pending_d = [
            {**d, "hospital_name": d.get("hospital_name") or h_name.get(d.get("hospital_id"), "")}
            for d in store.get("doctors", [])
            if d.get("verification_status") == "unverified"
        ]
        return {"hospitals": pending_h, "doctors": pending_d}

    @router.post("/api/admin/hospitals/{hospital_id}/verify")
    def verify_hospital(
        hospital_id: str,
        payload: VerifyHospitalPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] != "platform_admin":
            raise HTTPException(status_code=403, detail="Platform administrator access required.")
        if is_postgres():
            try:
                hosp = _pg_ob().verify_hospital(user=user, hospital_id=hospital_id, decision=payload.decision)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            record_audit_event(
                "onboarding",
                f"hospital_{payload.decision}",
                outcome="success",
                actor_id=user["id"],
                actor_role=user["role"],
                resource_type="hospital",
                resource_id=hosp["id"],
                metadata={"decision": payload.decision},
            )
            return {"hospital": hosp}

        store = load_store()
        hosp = next((h for h in store.get("hospitals", []) if h["id"] == hospital_id), None)
        if not hosp:
            raise HTTPException(status_code=404, detail="Hospital not found.")
        hosp["verification_status"] = payload.decision
        hosp["is_active"] = payload.decision == "verified"
        hosp["updated_at"] = datetime.now(timezone.utc).isoformat()
        save_store(store)
        record_audit_event(
            "onboarding",
            f"hospital_{payload.decision}",
            outcome="success",
            actor_id=user["id"],
                actor_role=user["role"],
            resource_type="hospital",
            resource_id=hosp["id"],
            metadata={"decision": payload.decision},
        )
        return {"hospital": hosp}

    @router.post("/api/admin/doctors/{doctor_id}/verify")
    def verify_doctor(
        doctor_id: str,
        payload: VerifyDoctorPayload,
        user: dict[str, Any] = Depends(get_current_user),
    ):
        if user["role"] != "platform_admin":
            raise HTTPException(status_code=403, detail="Platform administrator access required.")
        if is_postgres():
            try:
                doc = _pg_ob().verify_doctor(user=user, doctor_id=doctor_id, decision=payload.decision)
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            record_audit_event(
                "onboarding",
                f"doctor_{payload.decision}",
                outcome="success",
                actor_id=user["id"],
                actor_role=user["role"],
                resource_type="doctor",
                resource_id=doc["id"],
                metadata={"decision": payload.decision},
            )
            return {"doctor": doc}

        store = load_store()
        doc = next((d for d in store.get("doctors", []) if d["id"] == doctor_id), None)
        if not doc:
            raise HTTPException(status_code=404, detail="Doctor not found.")
        doc["verification_status"] = payload.decision
        doc["availability_status"] = "Available by Schedule" if payload.decision == "verified" else "Pending Verification"
        doc["updated_at"] = datetime.now(timezone.utc).isoformat()
        save_store(store)
        record_audit_event(
            "onboarding",
            f"doctor_{payload.decision}",
            outcome="success",
            actor_id=user["id"],
                actor_role=user["role"],
            resource_type="doctor",
            resource_id=doc["id"],
            metadata={"decision": payload.decision},
        )
        return {"doctor": doc}

    return router
