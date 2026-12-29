"""
Shared canonical domain constants and PostgreSQL helper types for PULSEROUTE ORM models.

Note on field encryption:
Columns suffixed `_enc` (BYTEA) and `_bidx` (TEXT blind index) define the schema contract
for future application-level envelope encryption (Phase 2.4+). ORM models alone do NOT
encrypt or decrypt values automatically.
"""

from __future__ import annotations

from sqlalchemy.types import UserDefinedType


class CIText(UserDefinedType):
    """PostgreSQL `citext` extension type (installed in `extensions` schema)."""

    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "CITEXT"


def sql_in(values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"({quoted})"


# Reconciled 9 canonical target roles (Phase 2.1A)
CANONICAL_ROLES: tuple[str, ...] = (
    "patient",
    "family_caregiver",
    "ambulance_operator",
    "hospital_admin",
    "doctor",
    "pharmacy_staff",
    "lab_staff",
    "insurance_support",
    "platform_admin",
)

DATA_SOURCES: tuple[str, ...] = (
    "live_hmis",
    "verified_manual",
    "partner_api",
    "test",
    "simulated",
)

VERIFICATION_STATUSES: tuple[str, ...] = (
    "unverified",
    "pending_review",
    "verified",
    "suspended",
)

BLOOD_GROUPS: tuple[str, ...] = (
    "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "",
)

EMERGENCY_CATEGORIES: tuple[str, ...] = (
    "cardiac", "trauma", "breathing", "stroke", "maternity", "burns", "other",
)

EMERGENCY_STATUSES: tuple[str, ...] = (
    "draft_local", "submitted", "pending_hospital", "accepted", "rejected", "cancelled", "completed",
)

AMBULANCE_DISPATCH_STATUSES: tuple[str, ...] = (
    "request_submitted", "awaiting_confirmation", "assigned", "en_route", "picked_up", "arrived", "cancelled",
)

VEHICLE_TIERS: tuple[str, ...] = (
    "bls", "als", "cardiac", "neonatal", "patient_transport", "wheelchair",
)

NOTIFICATION_CHANNELS: tuple[str, ...] = (
    "in_app", "web_push", "sms", "whatsapp", "sms_sim", "whatsapp_sim",
)

PROVIDER_TYPES: tuple[str, ...] = (
    "hmis_fhir",
    "ems_dispatch",
    "abdm_abha",
    "routing_traffic",
    "sms_dlt",
    "whatsapp",
    "video_webrtc",
    "insurance_nhcx",
    "pharmacy",
    "laboratory",
    "blood_bank",
)
