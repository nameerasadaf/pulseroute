"""
Explicit allowlisted API data projections (Task G).

NEVER serialize raw ORM rows or unrestricted user dicts directly.
Public directory DTOs omit:
- password_hash, jti_hash, refresh_token_hash, *_enc, *_bidx
- hospitals.operational_notes, hospitals.updated_by, hospitals.hfr_facility_id
- hospital_departments.head_contact_phone
- hospital_capacity_snapshots.recorded_by
- staff_profiles.user_id, staff_profiles.registration_number
- ambulance_units.assigned_crew_user_id
"""

from __future__ import annotations

from typing import Any


PUBLIC_HOSPITAL_KEYS = (
    "id", "name", "district", "region_code", "address", "lat", "lng",
    "accreditation", "verification_status", "data_source", "tier",
    "specialities", "facilities", "equipment",
    "total_beds", "available_beds", "icu_total", "icu_available",
    "er_capacity", "er_available", "ventilators_available",
    "doctors_on_duty", "nurses_on_duty", "specialists_available",
    "doctor_availability", "acceptance_status", "avg_response_mins",
    "is_simulated", "last_capacity_updated_at", "updated_at",
)

OPERATIONAL_HOSPITAL_EXTRA_KEYS = ("phone", "notes")

PUBLIC_DOCTOR_KEYS = (
    "id", "name", "speciality", "hospital_id", "hospital_name",
    "experience_years", "languages", "availability", "next_slot",
    "qualification", "rating", "consultation_fee", "bio", "is_simulated",
)

SAFE_USER_KEYS = (
    "id", "email", "role", "name", "phone", "age", "blood_group",
    "allergies", "conditions", "medications", "hospital_id",
    "pharmacy_id", "laboratory_id", "operator_id",
    "emergency_contacts", "is_active", "is_simulated", "created_at", "updated_at",
)

# Forbidden substrings / keys guaranteed never to appear in API projections
FORBIDDEN_RESPONSE_KEYS = frozenset({
    "password", "password_hash", "password_migrated_to",
    "jti_hash", "refresh_token_hash", "token_hash",
    "phone_enc", "phone_bidx", "contact_phone_enc", "emergency_contact_enc",
    "driver_phone_enc", "emergency_notes_enc", "policy_number_enc",
    "external_id_enc", "external_id_bidx", "invited_contact_bidx",
    "secret_ref", "api_key", "encryption_key", "blind_index_key",
    "assigned_crew_user_id", "head_contact_phone", "registration_number",
    "updated_by", "recorded_by",
})


def project_hospital(raw: dict[str, Any], *, include_operational: bool = False) -> dict[str, Any]:
    """Allowlist projection for public vs authorized operational hospital views."""
    keys = PUBLIC_HOSPITAL_KEYS + (OPERATIONAL_HOSPITAL_EXTRA_KEYS if include_operational else ())
    out = {k: raw[k] for k in keys if k in raw}
    if not include_operational:
        out.pop("operational_notes", None)
    return out


def project_doctor(raw: dict[str, Any]) -> dict[str, Any]:
    """Allowlist projection omitting internal user_id and registration_number."""
    return {k: raw[k] for k in PUBLIC_DOCTOR_KEYS if k in raw}


def project_user(raw: dict[str, Any]) -> dict[str, Any]:
    """Allowlist projection for authenticated user/account responses."""
    return {k: raw[k] for k in SAFE_USER_KEYS if k in raw and k not in FORBIDDEN_RESPONSE_KEYS}


def project_audit_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Sanitized admin audit event projection (no clinical text or secrets)."""
    return {
        "event_id": raw.get("event_id"),
        "timestamp": raw.get("timestamp") or raw.get("occurred_at"),
        "event_type": raw.get("event_type"),
        "action": raw.get("action"),
        "outcome": raw.get("outcome"),
        "actor_id": raw.get("actor_id") or raw.get("actor_user_id") or "anonymous",
        "actor_role": raw.get("actor_role") or "anonymous",
        "resource_type": raw.get("resource_type"),
        "resource_id": raw.get("resource_id"),
        "ip_address": raw.get("ip_address"),
        "metadata": raw.get("metadata") or raw.get("metadata_sanitized") or {},
    }


def project_consent_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalized consent event projection (supports both legacy and append-only event rows)."""
    event_type = raw.get("event_type")
    if not event_type:
        event_type = "withdrawn" if raw.get("withdrawn_at") else ("granted" if raw.get("granted", True) else "withdrawn")
    return {
        "id": raw.get("id"),
        "user_id": raw.get("user_id"),
        "purpose": raw.get("purpose"),
        "scope": list(raw.get("scope") or []),
        "language": raw.get("language", "en"),
        "policy_version": raw.get("policy_version", "v1"),
        "event_type": event_type,
        "granted": event_type == "granted",
        "channel": raw.get("channel"),
        "expires_at": raw.get("expires_at"),
        "created_at": raw.get("created_at"),
        "withdrawn_at": raw.get("withdrawn_at") or (raw.get("created_at") if event_type == "withdrawn" else None),
    }


def build_consent_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive current active consent states strictly from append-only event history."""
    projected = [project_consent_event(e) for e in events]
    sorted_desc = sorted(projected, key=lambda x: str(x.get("created_at") or ""), reverse=True)
    latest_by_purpose: dict[str, dict[str, Any]] = {}
    for ev in sorted_desc:
        p = str(ev.get("purpose") or "")
        if p and p not in latest_by_purpose:
            latest_by_purpose[p] = ev
    active = [ev for ev in latest_by_purpose.values() if ev["event_type"] == "granted"]
    return {
        "consents": active,
        "history": sorted_desc,
        "active_purposes": sorted(ev["purpose"] for ev in active),
    }
