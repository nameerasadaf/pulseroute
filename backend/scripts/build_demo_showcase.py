#!/usr/bin/env python3
"""Generate one complete, isolated connected patient healthcare journey (synthetic data ONLY).

Writes strictly inside `backend/data/demo_showcase/`:
- store.json
- sessions.json
- audit.jsonl

NEVER touches `backend/data/store.json`, `backend/.env`, or PostgreSQL.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from security import hash_password  # noqa: E402

OUT_DIR = Path(os.getenv("SHOWCASE_OUT_DIR") or (BACKEND_DIR / "data" / "demo_showcase"))


def _iso(delta_hours: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=delta_hours)).isoformat()


def _future_date(days: int = 7) -> str:
    return (datetime.now(timezone.utc).date() + timedelta(days=days)).isoformat()


def build() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Unique synthetic demo accounts (real Argon2id hashes, zero PostgreSQL overlap)
    patient_id = "user-meera-demo"
    caregiver_id = "user-arjun-demo"
    hadmin_id = "user-hosp-demo"
    doctor_user_id = "user-drkavya-demo"
    operator_id = "user-operator-demo"
    admin_id = "user-admin-demo"

    hosp_id = "HOSP-DEMO-APOLLO"
    hosp_name = "Apollo Jubilee Hills (Simulated)"
    doc_id = "DOC-DEMO-KAVYA"
    doc_name = "Dr. Kavya Reddy"
    req_id = "REQ-DEMO-2026-01"
    amb_id = "AMB-DEMO-01"
    rx_id = "RX-DEMO-01"
    apt_id = "APT-DEMO-01"
    circle_id = "FC-DEMO-01"
    mem_id = "FM-DEMO-01"
    pass_id = "PASS-DEMO-01"
    qr_raw_demo = "PR-SHOWCASE-OPAQUE-DEMO-ONLY"
    qr_hash = hashlib.sha256(qr_raw_demo.encode("utf-8")).hexdigest()

    hospitals = [
        {
            "id": hosp_id,
            "name": hosp_name,
            "district": "Jubilee Hills",
            "address": "Road No. 72, Film Nagar, Hyderabad (Synthetic Demo)",
            "phone": "040-0000-1001",
            "tier": "Tertiary Cardiac Centre",
            "lat": 17.4156,
            "lng": 78.4139,
            "total_beds": 180,
            "available_beds": 26,
            "icu_total": 36,
            "icu_available": 7,
            "er_capacity": 18,
            "er_available": 5,
            "ventilators_available": 9,
            "doctors_on_duty": 14,
            "specialities": ["Cardiology", "Emergency Medicine", "Critical Care", "Internal Medicine"],
            "equipment": ["Cath Lab", "12-Lead ECG", "Echocardiogram", "CT Angiography"],
            "acceptance_status": "Accepting (Simulated)",
            "verification_status": "simulated",
            "is_active": True,
            "is_simulated": True,
            "updated_at": _iso(-0.5),
        },
        {
            "id": "HOSP-DEMO-YASHODA",
            "name": "Yashoda Somajiguda (Simulated)",
            "district": "Somajiguda",
            "address": "Raj Bhavan Road, Hyderabad (Synthetic Demo)",
            "phone": "040-0000-1002",
            "tier": "Multi-Speciality",
            "lat": 17.4239,
            "lng": 78.4583,
            "total_beds": 140,
            "available_beds": 18,
            "icu_total": 24,
            "icu_available": 4,
            "er_capacity": 14,
            "er_available": 3,
            "ventilators_available": 6,
            "doctors_on_duty": 10,
            "specialities": ["Cardiology", "Trauma", "Neurology"],
            "equipment": ["CT Scan", "MRI", "ECG"],
            "acceptance_status": "Accepting (Simulated)",
            "verification_status": "simulated",
            "is_active": True,
            "is_simulated": True,
            "updated_at": _iso(-1),
        },
    ]

    doctors = [
        {
            "id": doc_id,
            "user_id": doctor_user_id,
            "name": doc_name,
            "speciality": "Cardiology",
            "qualification": "MD, DM (Cardiology)",
            "hospital_id": hosp_id,
            "hospital_name": hosp_name,
            "experience_years": 12,
            "languages": ["English", "Telugu", "Hindi"],
            "availability": "On Duty (Simulated)",
            "consultation_fee": "₹900",
            "rating": 4.8,
            "bio": "Synthetic cardiologist profile for the connected demo journey.",
            "verification_status": "simulated",
            "is_simulated": True,
        },
        {
            "id": "DOC-DEMO-ROHAN",
            "name": "Dr. Rohan Kulkarni",
            "speciality": "Emergency Medicine",
            "qualification": "MBBS, MD (EM)",
            "hospital_id": hosp_id,
            "hospital_name": hosp_name,
            "experience_years": 8,
            "languages": ["English", "Hindi"],
            "availability": "On Call (Simulated)",
            "consultation_fee": "₹700",
            "rating": 4.6,
            "bio": "Synthetic ER physician profile for demo.",
            "verification_status": "simulated",
            "is_simulated": True,
        },
    ]

    users = [
        {
            "id": patient_id,
            "email": "meera@showcase.demo",
            "password_hash": hash_password("MeeraDemo!2026"),
            "name": "Meera Nair (Demo Patient)",
            "role": "patient",
            "phone": "+91-90000-00101",
            "age": 48,
            "blood_group": "B+",
            "allergies": ["Penicillin"],
            "conditions": ["Hypertension (self-reported)", "Mild Hyperlipidemia"],
            "medications": ["Amlodipine 5mg", "Atorvastatin 20mg"],
            "emergency_contacts": [
                {"id": "ec-1", "name": "Arjun Nair", "relation": "Brother", "phone": "+91-90000-00102", "notify_sms": True, "notify_whatsapp": False}
            ],
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-72),
            "updated_at": _iso(-1),
        },
        {
            "id": caregiver_id,
            "email": "arjun@showcase.demo",
            "password_hash": hash_password("ArjunDemo!2026"),
            "name": "Arjun Nair (Caregiver Demo)",
            "role": "patient",
            "phone": "+91-90000-00102",
            "age": 44,
            "blood_group": "O+",
            "allergies": [],
            "conditions": [],
            "medications": [],
            "emergency_contacts": [],
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-70),
            "updated_at": _iso(-2),
        },
        {
            "id": hadmin_id,
            "email": "hospital@showcase.demo",
            "password_hash": hash_password("HospDemo!2026"),
            "name": "Apollo Jubilee Admin (Demo)",
            "role": "hospital_admin",
            "hospital_id": hosp_id,
            "phone": "+91-40-0000-1001",
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-100),
            "updated_at": _iso(-1),
        },
        {
            "id": doctor_user_id,
            "email": "doctor@showcase.demo",
            "password_hash": hash_password("DocDemo!2026"),
            "name": doc_name,
            "role": "doctor",
            "hospital_id": hosp_id,
            "phone": "+91-40-0000-1010",
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-100),
            "updated_at": _iso(-1),
        },
        {
            "id": operator_id,
            "email": "operator@showcase.demo",
            "password_hash": hash_password("OpDemo!2026"),
            "name": "Demo EMS Operator (Simulated)",
            "role": "ambulance_operator",
            "hospital_id": hosp_id,
            "operator_name": "Hyderabad Demo EMS Fleet (Not Connected)",
            "phone": "+91-40-0000-1088",
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-100),
            "updated_at": _iso(-1),
        },
        {
            "id": admin_id,
            "email": "admin@showcase.demo",
            "password_hash": hash_password("AdminDemo!2026"),
            "name": "Platform Admin (Demo)",
            "role": "platform_admin",
            "phone": "+91-40-0000-9999",
            "is_active": True,
            "is_simulated": True,
            "created_at": _iso(-120),
            "updated_at": _iso(-1),
        },
    ]

    store = {
        "region": {"code": "IN-TG-HYD", "name": "Hyderabad", "emergency_number": "112", "languages": ["en", "hi", "te"]},
        "meta": {"demo_mode": True, "helpline": "112", "storage_backend": "json", "showcase": "connected_journey_demo"},
        "users": users,
        "hospitals": hospitals,
        "doctors": doctors,
        "saved_hospitals": [hosp_id],
        "saved_hospitals_by_user": {patient_id: [hosp_id]},
        # 1. Emergency Requests (1 completed timeline + 1 fresh pending for interactive walkthrough)
        "emergency_requests": [
            {
                "id": "REQ-DEMO-LIVE-02",
                "patient_id": patient_id,
                "patient_name": "Meera Nair (Demo Patient)",
                "age": 48,
                "contact_number": "+91-90000-00101",
                "emergency_contact": "Arjun Nair (+91-90000-00102)",
                "category": "cardiac",
                "required_speciality": "Cardiology",
                "description": "INTERACTIVE DEMO: Pending emergency request ready for Hospital Accept/Reject, Unit Assignment & Simulated GPS walkthrough.",
                "allergies": "Penicillin",
                "medical_history": "Hypertension, Mild Hyperlipidemia",
                "location_label": "Madhapur, Hyderabad",
                "lat": 17.4483,
                "lng": 78.3915,
                "transport_mode": "ambulance",
                "selected_hospital_id": hosp_id,
                "selected_hospital_name": hosp_name,
                "match_score": 94,
                "status": "Pending Hospital Confirmation",
                "hospital_response_reason": "",
                "status_history": [
                    {"status": "Submitted", "at": _iso(-0.4), "note": "Submitted by patient (Interactive Demo — NOT real dispatch)."},
                    {"status": "Pending Hospital Confirmation", "at": _iso(-0.4), "note": "Waiting for Apollo Jubilee Hills Admin to Accept or Reject."},
                ],
                "is_simulated": True,
                "created_at": _iso(-0.4),
                "updated_at": _iso(-0.4),
            },
            {
                "id": req_id,
                "patient_id": patient_id,
                "patient_name": "Meera Nair (Demo Patient)",
                "age": 48,
                "contact_number": "+91-90000-00101",
                "emergency_contact": "Arjun Nair (+91-90000-00102)",
                "category": "cardiac",
                "required_speciality": "Cardiology",
                "description": "Chest tightness radiating to left shoulder (Simulated Demo Case). Admitted for cardiac observation.",
                "allergies": "Penicillin",
                "medical_history": "Hypertension, Mild Hyperlipidemia",
                "location_label": "Madhapur, Hyderabad",
                "lat": 17.4483,
                "lng": 78.3915,
                "transport_mode": "ambulance",
                "selected_hospital_id": hosp_id,
                "selected_hospital_name": hosp_name,
                "match_score": 94,
                "status": "Accepted",
                "hospital_response_reason": "Cath Lab & Cardiac ICU standby confirmed (Simulated). Patient admitted to Cardiac Observation Bed #4.",
                "status_history": [
                    {"status": "Submitted", "at": _iso(-18), "note": "Emergency cardiac request submitted (Simulated)."},
                    {"status": "Pending Hospital Confirmation", "at": _iso(-17.9), "note": "Sent to Apollo Jubilee Hills (Simulated)."},
                    {"status": "Accepted", "at": _iso(-17.8), "note": "ER & Cardiology team accepted case; ALS unit dispatched (Simulated)."},
                    {"status": "Admitted (Simulated)", "at": _iso(-17.1), "note": "Arrived via AMB-DEMO-01; ER handover acknowledged; observation started."},
                ],
                "is_simulated": True,
                "created_at": _iso(-18),
                "updated_at": _iso(-17.1),
            }
        ],
        # 2. Ambulance Dispatch
        "ambulances": [
            {
                "id": amb_id,
                "unit_code": "TS-09-EM-4421 (Sim)",
                "vehicle_type": "ALS Cardiac Ambulance",
                "driver_name": "Demo Crew A",
                "driver_phone": "+91-90000-00201",
                "paramedic_name": "EMT Priya (Simulated)",
                "emergency_request_id": req_id,
                "patient_id": patient_id,
                "destination_hospital_id": hosp_id,
                "destination_hospital_name": hosp_name,
                "pickup_label": "Madhapur, Hyderabad",
                "pickup_lat": 17.4483,
                "pickup_lng": 78.3915,
                "current_lat": 17.4156,
                "current_lng": 78.4139,
                "eta_mins": 0,
                "status": "Arrived at hospital",
                "gps_source": "simulated_demo",
                "gps_progress": 1.0,
                "live_tracking_connected": False,
                "is_simulated": True,
                "updated_at": _iso(-17.2),
            }
        ],
        "ambulance_units": [
            {
                "unit_id": "UNIT-DEMO-ALS-01",
                "unit_code": "TS-09-EM-1081 (Simulated)",
                "vehicle_tier": "als",
                "vehicle_type": "Advanced Life Support (ALS) — Simulated",
                "operator_name": "Hyderabad Demo EMS Fleet (Not Connected)",
                "equipment": ["Ventilator", "Defibrillator", "Oxygen", "Cardiac Monitor"],
                "operational_status": "available",
                "assigned_request_id": None,
                "assigned_booking_id": None,
                "lat": 17.4412,
                "lng": 78.3988,
                "last_location_at": _iso(-0.2),
                "crew_label": "Demo ALS Crew A (Simulated)",
                "is_simulated": True,
            },
            {
                "unit_id": "UNIT-DEMO-BLS-02",
                "unit_code": "TS-09-EM-1082 (Simulated)",
                "vehicle_tier": "bls",
                "vehicle_type": "Basic Life Support (BLS) — Simulated",
                "operator_name": "Hyderabad Demo EMS Fleet (Not Connected)",
                "equipment": ["Oxygen", "Suction Unit", "First Aid Kit", "Stretcher"],
                "operational_status": "available",
                "assigned_request_id": None,
                "assigned_booking_id": None,
                "lat": 17.4320,
                "lng": 78.4210,
                "last_location_at": _iso(-0.2),
                "crew_label": "Demo BLS Crew B (Simulated)",
                "is_simulated": True,
            },
        ],
        # 3. ER Handover Packet (PULSE BRIDGE)
        "er_handover_packets": [
            {
                "id": "BRG-DEMO-01",
                "emergency_request_id": req_id,
                "patient_id": patient_id,
                "destination_hospital_id": hosp_id,
                "destination_hospital_name": hosp_name,
                "authored_by_user_id": patient_id,
                "sbar": {
                    "situation": "Emergency category: cardiac — chest tightness (Simulated)",
                    "background": {
                        "allergies_self_reported": ["Penicillin"],
                        "medications_self_reported": ["Amlodipine 5mg", "Atorvastatin 20mg"],
                        "conditions_self_reported": ["Hypertension", "Mild Hyperlipidemia"],
                    },
                    "assessment": "Simulated handover packet — independent ER clinical assessment performed on arrival.",
                    "recommendation": "Prioritize 12-lead ECG and serial Troponin-I check.",
                },
                "transport": {"mode": "ambulance", "dispatch_id": amb_id, "dispatch_status": "Arrived at hospital"},
                "status": "Handover Acknowledged (Simulated)",
                "acknowledged_by": hadmin_id,
                "acknowledged_at": _iso(-17.1),
                "audit_history": [
                    {"action": "prepared", "by_role": "patient", "at": _iso(-17.7)},
                    {"action": "acknowledged", "by_role": "hospital_admin", "at": _iso(-17.1)},
                ],
                "is_simulated": True,
                "created_at": _iso(-17.7),
            }
        ],
        # 4. Doctor Consultation
        "consultations": [
            {
                "id": "CON-DEMO-01",
                "patient_id": patient_id,
                "patient_name": "Meera Nair (Demo Patient)",
                "doctor_id": doc_id,
                "doctor_name": doc_name,
                "hospital_id": hosp_id,
                "hospital_name": hosp_name,
                "emergency_request_id": req_id,
                "reason": "Post-ER inpatient cardiology evaluation & medication adjustment (Simulated)",
                "preferred_time": "Inpatient Review Completed (Simulated)",
                "status": "Completed (Simulated)",
                "is_simulated": True,
                "created_at": _iso(-15),
            }
        ],
        # 5. Hospital-Published Reports + Patient-Uploaded Report
        "medical_documents": [
            {
                "id": "HDOC-DEMO-TROPI",
                "patient_id": patient_id,
                "title": "Troponin-I & Lipid Panel Report (Simulated)",
                "name": "Troponin-I & Lipid Panel Report (Simulated)",
                "category": "Laboratory reports",
                "document_date": datetime.now(timezone.utc).date().isoformat(),
                "provider_name": hosp_name,
                "storage_key": None,
                "mime_type": None,
                "size_bytes": 0,
                "shared_with_family": True,
                "archived": False,
                "source_type": "hospital_published",
                "verification_status": "hospital_published_simulated",
                "is_simulated": True,
                "created_at": _iso(-14),
                "uploaded_at": _iso(-14),
            },
            {
                "id": "HDOC-DEMO-ECG",
                "patient_id": patient_id,
                "title": "12-Lead ECG & Echo Summary (Simulated, Private)",
                "name": "12-Lead ECG & Echo Summary (Simulated, Private)",
                "category": "Hospital summary",
                "document_date": datetime.now(timezone.utc).date().isoformat(),
                "provider_name": hosp_name,
                "storage_key": None,
                "mime_type": None,
                "size_bytes": 0,
                "shared_with_family": False,
                "archived": False,
                "source_type": "hospital_published",
                "verification_status": "hospital_published_simulated",
                "is_simulated": True,
                "created_at": _iso(-13),
                "uploaded_at": _iso(-13),
            },
            {
                "id": "DOC-DEMO-PRIOR",
                "patient_id": patient_id,
                "title": "Prior Annual Blood Sugar Report (Patient Upload)",
                "name": "Prior Annual Blood Sugar Report (Patient Upload)",
                "category": "Laboratory reports",
                "document_date": _future_date(-40),
                "provider_name": "Patient Uploaded",
                "storage_key": None,
                "mime_type": None,
                "size_bytes": 0,
                "shared_with_family": True,
                "archived": False,
                "source_type": "patient_uploaded",
                "verification_status": "patient_entered",
                "is_simulated": True,
                "created_at": _iso(-60),
                "uploaded_at": _iso(-60),
            },
        ],
        # 6. Prescription + Medication Reminders
        "prescriptions": [
            {
                "id": rx_id,
                "patient_id": patient_id,
                "doctor_id": doc_id,
                "doctor_name": doc_name,
                "hospital_id": hosp_id,
                "hospital_name": hosp_name,
                "date": datetime.now(timezone.utc).date().isoformat(),
                "summary": "Post-observation cardiac preventive regimen (Simulated — not real medical advice).",
                "items": [
                    {"medicine": "Aspirin 75mg (Demo)", "dosage": "1 tablet after breakfast", "duration": "30 days"},
                    {"medicine": "Atorvastatin 20mg (Demo)", "dosage": "1 tablet at night", "duration": "30 days"},
                    {"medicine": "Amlodipine 5mg (Demo)", "dosage": "1 tablet morning", "duration": "30 days"},
                ],
                "is_simulated": True,
            }
        ],
        "medication_reminders": [
            {
                "id": "REM-DEMO-01",
                "patient_id": patient_id,
                "prescription_id": rx_id,
                "medication_name": "Aspirin 75mg (Demo)",
                "dosage_label": "1 tablet after breakfast",
                "schedule_time": "08:30",
                "is_active": True,
                "adherence_log": [{"date": datetime.now(timezone.utc).date().isoformat(), "status": "taken"}],
                "provenance": "patient_reported",
            },
            {
                "id": "REM-DEMO-02",
                "patient_id": patient_id,
                "prescription_id": rx_id,
                "medication_name": "Atorvastatin 20mg (Demo)",
                "dosage_label": "1 tablet at night",
                "schedule_time": "21:30",
                "is_active": True,
                "adherence_log": [],
                "provenance": "patient_reported",
            },
        ],
        # 7. Clinician Diet Plan + Meal/Hydration Logs
        "diet_plans": [
            {
                "id": "DIET-DEMO-01",
                "patient_id": patient_id,
                "authored_by": doc_name,
                "title": "Low-Sodium Cardiac Recovery Plan (Simulated)",
                "restrictions": ["Low sodium (<2g/day)", "No fried food", "Limit caffeine"],
                "guidelines": "Favor oats, steamed vegetables, dal, seasonal fruit, and balanced hydration. (Simulated clinician guidance.)",
                "hydration_target_glasses": 8,
                "source_type": "clinician_provided_simulated",
                "created_at": _iso(-10),
            }
        ],
        "diet_logs": [
            {
                "id": "MEAL-DEMO-01",
                "patient_id": patient_id,
                "meal_note": "Oats porridge + apple (no added salt)",
                "water_glasses": 2,
                "restrictions_followed": True,
                "provenance": "patient_reported",
                "created_at": _iso(-4),
            },
            {
                "id": "MEAL-DEMO-02",
                "patient_id": patient_id,
                "meal_note": "Brown rice, palak dal, cucumber salad",
                "water_glasses": 3,
                "restrictions_followed": True,
                "provenance": "patient_reported",
                "created_at": _iso(-1),
            },
        ],
        # 8. Discharge & Recovery Plan
        "discharge_plans": [
            {
                "id": "DP-DEMO-01",
                "patient_id": patient_id,
                "hospital_id": hosp_id,
                "hospital_name": hosp_name,
                "summary": "Discharged stable after 12-hour cardiac observation (Simulated). Daily BP log + low-sodium diet + cardiology review in 7 days.",
                "warning_signs": ["New chest pain or shortness of breath — call 112 immediately"],
                "daily_tasks": ["Take morning BP reading", "Log medicines & hydration", "Light 15-min walk if comfortable"],
                "is_simulated": True,
                "created_at": _iso(-6),
            }
        ],
        "recovery_checkins": [
            {
                "id": "CHK-DEMO-01",
                "patient_id": patient_id,
                "discharge_plan_id": "DP-DEMO-01",
                "symptoms_note": "Feeling comfortable, mild fatigue only (Simulated patient check-in).",
                "completed_tasks": ["Take morning BP reading", "Log medicines & hydration"],
                "shared_with_caregivers": True,
                "provenance": "patient_reported",
                "created_at": _iso(-2),
            }
        ],
        # 9. Follow-Up Appointments
        "appointments": [
            {
                "id": apt_id,
                "booking_type": "appointment",
                "patient_id": patient_id,
                "patient_name": "Meera Nair (Demo Patient)",
                "doctor_id": doc_id,
                "doctor_name": doc_name,
                "speciality": "Cardiology",
                "hospital_id": hosp_id,
                "hospital_name": hosp_name,
                "scheduled_date": _future_date(7),
                "slot_time": "10:30",
                "date_time": f"{_future_date(7)} 10:30",
                "mode": "in_person",
                "consultation_fee": "₹900",
                "status": "CONFIRMED",
                "notes": "Post-discharge cardiology follow-up linked to REQ-DEMO-2026-01 (Simulated).",
                "status_history": [
                    {"status": "PENDING_PROVIDER_CONFIRMATION", "at": _iso(-5), "note": "Requested by patient (Simulated)"},
                    {"status": "CONFIRMED", "at": _iso(-4), "note": "Confirmed by Dr. Kavya Reddy (Simulated)"},
                ],
                "is_simulated": True,
                "created_at": _iso(-5),
                "updated_at": _iso(-4),
            },
            {
                "id": "APT-DEMO-VIDEO-02",
                "booking_type": "appointment",
                "patient_id": patient_id,
                "patient_name": "Meera Nair (Demo Patient)",
                "doctor_id": doc_id,
                "doctor_name": doc_name,
                "speciality": "Cardiology",
                "hospital_id": hosp_id,
                "hospital_name": hosp_name,
                "scheduled_date": _future_date(14),
                "slot_time": "16:00",
                "date_time": f"{_future_date(14)} 16:00",
                "mode": "video",
                "video_provider_connected": False,
                "video_status": "not_connected",
                "consultation_fee": "₹900",
                "status": "PENDING_PROVIDER_CONFIRMATION",
                "notes": "Optional video check-in — live video provider NOT CONNECTED.",
                "status_history": [
                    {"status": "PENDING_PROVIDER_CONFIRMATION", "at": _iso(-3), "note": "Requested (video not connected)"},
                ],
                "is_simulated": True,
                "created_at": _iso(-3),
                "updated_at": _iso(-3),
            },
        ],
        # 10. Family Circle & Granular Consent
        "family_circles": [
            {"id": circle_id, "owner_patient_id": patient_id, "name": "Meera Nair's Family Circle", "created_at": _iso(-48)}
        ],
        "family_memberships": [
            {
                "id": mem_id,
                "circle_id": circle_id,
                "owner_patient_id": patient_id,
                "member_user_id": caregiver_id,
                "invited_email": "arjun@showcase.demo",
                "member_name": "Arjun Nair (Caregiver Demo)",
                "relationship": "Brother",
                "status": "active",
                "permissions": {
                    "emergency_status": {"granted": True, "granted_at": _iso(-40), "revoked_at": None, "expires_at": None},
                    "hospital_destination": {"granted": True, "granted_at": _iso(-40), "revoked_at": None, "expires_at": None},
                    "medical_records": {"granted": True, "granted_at": _iso(-14), "revoked_at": None, "expires_at": _iso(72)},
                    "recovery_updates": {"granted": True, "granted_at": _iso(-6), "revoked_at": None, "expires_at": None},
                    "ambulance_tracking": {"granted": False, "granted_at": None, "revoked_at": _iso(-12), "expires_at": None},
                },
                "created_at": _iso(-48),
                "updated_at": _iso(-6),
            }
        ],
        "consents": [
            {"id": "CNS-DEMO-01", "user_id": patient_id, "purpose": "medical_document_family_sharing", "scope": ["document:HDOC-DEMO-TROPI", "records_read"], "event_type": "granted", "channel": "web_portal", "language": "en", "policy_version": "v1", "created_at": _iso(-14)},
            {"id": "CNS-DEMO-02", "user_id": patient_id, "purpose": "family_circle:emergency_alerts", "scope": ["emergency_status", "hospital_destination"], "event_type": "granted", "channel": "family_circle", "language": "en", "policy_version": "v1", "created_at": _iso(-40)},
            {"id": "CNS-DEMO-03", "user_id": patient_id, "purpose": "family_circle:live_location", "scope": ["ambulance_tracking"], "event_type": "withdrawn", "channel": "family_circle", "language": "en", "policy_version": "v1", "created_at": _iso(-12)},
        ],
        # 11. Time-Limited Hashed QR Health Pass (no raw token persisted!)
        "qr_tokens": [
            {
                "id": pass_id,
                "patient_id": patient_id,
                "purpose": "Post-discharge ER / Cardiology Handover (Simulated)",
                "allowed_scopes": ["blood_group", "allergies", "current_medications", "conditions", "emergency_contacts"],
                "token_hash": qr_hash,
                "created_at": _iso(-2),
                "expires_at": _iso(46),
                "revoked_at": None,
                "access_history": [{"at": _iso(-1.5), "by_role": "hospital_admin", "note": "ER handover scan (Simulated)"}],
                "scan_count": 1,
            }
        ],
        # 12. Scoped Notifications across roles
        "notifications": [
            {"id": "N-DEMO-01", "recipient_id": patient_id, "recipient_role": "patient", "hospital_id": hosp_id, "channel": "in_app", "title": "Hospital Accepted REQ-DEMO-2026-01", "message": f"{hosp_name} accepted your cardiac request (Simulated).", "severity": "success", "is_read": False, "is_simulated": True, "created_at": _iso(-17.8)},
            {"id": "N-DEMO-02", "recipient_id": patient_id, "recipient_role": "patient", "hospital_id": hosp_id, "channel": "in_app", "title": "New Hospital Report Published", "message": "Troponin-I & Lipid Panel Report published by Apollo Jubilee Hills (Simulated).", "severity": "info", "is_read": False, "is_simulated": True, "created_at": _iso(-14)},
            {"id": "N-DEMO-03", "recipient_id": patient_id, "recipient_role": "patient", "hospital_id": hosp_id, "channel": "in_app", "title": "Follow-Up Confirmed: APT-DEMO-01", "message": f"{doc_name} confirmed your in-person follow-up on {_future_date(7)} at 10:30 (Simulated).", "severity": "success", "is_read": False, "is_simulated": True, "created_at": _iso(-4)},
            {"id": "N-DEMO-04", "recipient_id": caregiver_id, "recipient_role": "patient", "hospital_id": hosp_id, "channel": "in_app", "title": "Family Update Shared", "message": "Meera Nair shared emergency status & Troponin-I report with you (time-limited consent, Simulated).", "severity": "info", "is_read": False, "is_simulated": True, "created_at": _iso(-14)},
            {"id": "N-DEMO-05", "recipient_id": hadmin_id, "recipient_role": "hospital_admin", "hospital_id": hosp_id, "channel": "in_app", "title": "ER Handover Acknowledged: BRG-DEMO-01", "message": "SBAR handover linked to REQ-DEMO-2026-01 acknowledged (Simulated).", "severity": "info", "is_read": False, "is_simulated": True, "created_at": _iso(-17.1)},
            {"id": "N-DEMO-06", "recipient_id": doctor_user_id, "recipient_role": "doctor", "hospital_id": hosp_id, "channel": "in_app", "title": "Follow-Up Scheduled: APT-DEMO-01", "message": f"Cardiology follow-up confirmed for {_future_date(7)} at 10:30 (Simulated).", "severity": "info", "is_read": False, "is_simulated": True, "created_at": _iso(-4)},
        ],
    }

    (OUT_DIR / "store.json").write_text(json.dumps(store, indent=2), encoding="utf-8")
    (OUT_DIR / "sessions.json").write_text(json.dumps({"active": {}, "revoked": {}}, indent=2), encoding="utf-8")

    audit_events = [
        {"event_id": "evt-demo-01", "event_type": "emergency", "action": "request_accepted", "outcome": "success", "actor_id": hadmin_id, "actor_role": "hospital_admin", "resource_type": "emergency_request", "resource_id": req_id, "timestamp": _iso(-17.8), "metadata": {"simulated": True}},
        {"event_id": "evt-demo-02", "event_type": "pulse_bridge", "action": "packet_acknowledged", "outcome": "success", "actor_id": hadmin_id, "actor_role": "hospital_admin", "resource_type": "er_handover_packet", "resource_id": "BRG-DEMO-01", "timestamp": _iso(-17.1), "metadata": {"simulated": True}},
        {"event_id": "evt-demo-03", "event_type": "consent", "action": "medical_document_family_sharing", "outcome": "granted", "actor_id": patient_id, "actor_role": "patient", "resource_type": "medical_document", "resource_id": "HDOC-DEMO-TROPI", "timestamp": _iso(-14), "metadata": {"simulated": True}},
        {"event_id": "evt-demo-04", "event_type": "pulse_pass", "action": "created", "outcome": "success", "actor_id": patient_id, "actor_role": "patient", "resource_type": "qr_token", "resource_id": pass_id, "timestamp": _iso(-2), "metadata": {"scopes": ["allergies", "medications", "emergency_summary"]}},
    ]
    (OUT_DIR / "audit.jsonl").write_text("\n".join(json.dumps(e) for e in audit_events) + "\n", encoding="utf-8")
    print(f"Isolated demo showcase created at: {OUT_DIR}")
    print("Original backend/data/store.json, backend/.env, and PostgreSQL were NOT modified.")
    return OUT_DIR


if __name__ == "__main__":
    build()
