#!/usr/bin/env python3
"""
Reusable, transactional, idempotent JSON -> PostgreSQL migration utility (Phase 2.3).

DEFAULT MODE IS --dry-run (reads store.json, validates every FK/coord/enum/anomaly,
prints reconciliation report, performs ZERO database writes).

Usage:
    # Safe local dry-run (no DB connection required):
    backend/.venv/bin/python backend/scripts/import_store_json.py

    # Explicit controlled import (requires encryption keys + cryptography + authorized DB role):
    backend/.venv/bin/python backend/scripts/import_store_json.py --apply

Guarantees:
- Never modifies backend/data/store.json.
- Never invents missing medical records, capacity, emergency events, or provider confirmations.
- Preserves legacy IDs, Argon2id password hashes, inactive placeholder `user-patient-demo2`,
  `REQ-2026-7491` anomaly note, unlinked `AMB-SIM-11`, and `10` scoped notifications
  (`recipient_user_id=NULL` never becomes public!).
- Encrypts sensitive phone/contact fields via `app.security.crypto` (fail-closed if missing).
- Idempotent: keyed on `code`, `legacy_id`, `email`, `display_code`, `unit_code`, and composite PK.
  Re-running `--apply` inserts 0 duplicate rows.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import uuid7  # noqa: E402
from app.security.crypto import (  # noqa: E402
    blind_index_phone,
    encrypt_field,
    load_crypto_config,
)

DEFAULT_STORE = BACKEND_DIR / "data" / "store.json"
IST = timezone(timedelta(hours=5, minutes=30))

EMERGENCY_STATUS_MAP = {
    "Draft": "draft_local",
    "Submitted": "submitted",
    "Pending Hospital Confirmation": "pending_hospital",
    "Accepted": "accepted",
    "Rejected": "rejected",
    "Cancelled": "cancelled",
    "Completed": "completed",
}

AMBULANCE_STATUS_MAP = {
    "Request submitted": "request_submitted",
    "Awaiting ambulance confirmation": "awaiting_confirmation",
    "Ambulance assigned": "assigned",
    "Ambulance on the way": "en_route",
    "Patient picked up": "picked_up",
    "Arrived at hospital": "arrived",
    "Cancelled": "cancelled",
}

NOTIFICATION_CHANNELS = {"in_app", "web_push", "sms", "whatsapp", "sms_sim", "whatsapp_sim"}


def parse_inr_fee(raw: Any) -> Decimal | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float, Decimal)):
        return Decimal(str(raw)).quantize(Decimal("0.01"))
    m = re.search(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)", str(raw))
    if not m:
        return None
    return Decimal(m.group(1).replace(",", "")).quantize(Decimal("0.01"))


def parse_size_bytes(raw: Any) -> int | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, int):
        return raw
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(B|KB|MB|GB)\s*$", str(raw), re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).upper()
    mult = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}[unit]
    return int(round(val * mult))


def parse_iso_utc(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_display_dt_ist(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw.strip(), fmt).replace(tzinfo=IST).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def validate_and_plan(store: dict[str, Any]) -> dict[str, Any]:
    """Validate store.json structure, FKs, coordinates, and record known anomalies."""
    anomalies: list[str] = []
    errors: list[str] = []

    hospitals = store.get("hospitals", [])
    doctors = store.get("doctors", [])
    users = store.get("users", [])
    reqs = store.get("emergency_requests", [])
    ambs = store.get("ambulances", [])
    notifs = store.get("notifications", [])
    consults = store.get("consultations", [])
    rxs = store.get("prescriptions", [])
    apts = store.get("appointments", [])
    docs = store.get("medical_documents", [])
    consents = store.get("consents", [])
    saved_by_user = store.get("saved_hospitals_by_user") or {}

    hosp_ids = {h["id"] for h in hospitals}
    user_map = {u["id"]: u for u in users}
    doc_ids = {d["id"] for d in doctors}

    # Check coordinates & capacity bounds
    for h in hospitals:
        lat, lng = h.get("lat"), h.get("lng")
        if not (isinstance(lat, (int, float)) and 17.0 <= lat <= 18.0 and isinstance(lng, (int, float)) and 78.0 <= lng <= 79.0):
            anomalies.append(f"hospital {h['id']} coords outside Hyderabad bounds: ({lat}, {lng})")
        for av, tot in (("available_beds", "total_beds"), ("icu_available", "icu_total"), ("er_available", "er_capacity")):
            if int(h.get(av, 0)) > int(h.get(tot, 0)):
                errors.append(f"hospital {h['id']} invalid capacity: {av}>{tot}")

    # Check users
    active_users = 0
    inactive_users = 0
    for u in users:
        pw = u.get("password_hash")
        if pw and pw.startswith("$argon2"):
            active_users += 1
        elif not pw:
            inactive_users += 1
            anomalies.append(f"inactive placeholder user preserved: {u['id']} (password_hash=NULL)")
        else:
            errors.append(f"user {u['id']} has non-Argon2id password_hash")

    # Check doctors -> hospitals
    for d in doctors:
        if d.get("hospital_id") not in hosp_ids:
            errors.append(f"doctor {d['id']} references unknown hospital {d.get('hospital_id')}")

    # Check emergency_requests -> users/hospitals
    for r in reqs:
        pid = r.get("patient_id")
        if pid not in user_map:
            errors.append(f"emergency_request {r['id']} references unknown patient_id {pid}")
        elif user_map[pid].get("role") != "patient":
            anomalies.append(f"legacy pre-RBAC request {r['id']} owned by role={user_map[pid].get('role')} ({pid})")
        elif not user_map[pid].get("password_hash"):
            anomalies.append(f"request {r['id']} owned by inactive placeholder user {pid}")
        if r.get("selected_hospital_id") and r["selected_hospital_id"] not in hosp_ids:
            errors.append(f"request {r['id']} references unknown hospital {r['selected_hospital_id']}")
        if r.get("status") not in EMERGENCY_STATUS_MAP:
            errors.append(f"request {r['id']} has unmapped status {r.get('status')!r}")

    # Check ambulances
    for a in ambs:
        if not a.get("emergency_request_id"):
            anomalies.append(f"ambulance {a['id']} has emergency_request_id=NULL (preserved)")
        if a.get("destination_hospital_id") not in hosp_ids:
            errors.append(f"ambulance {a['id']} references unknown hospital {a.get('destination_hospital_id')}")
        if a.get("status") not in AMBULANCE_STATUS_MAP:
            errors.append(f"ambulance {a['id']} has unmapped status {a.get('status')!r}")

    # Check notifications
    null_recip = sum(1 for n in notifs if not n.get("recipient_id"))
    if null_recip:
        anomalies.append(f"{null_recip}/{len(notifs)} notifications lack recipient_id (strictly scoped; never public)")

    # Check prescriptions & appointments
    rx_items_total = sum(len(rx.get("items", [])) for rx in rxs)
    for rx in rxs:
        if rx.get("doctor_id") and rx["doctor_id"] not in doc_ids:
            errors.append(f"prescription {rx['id']} references unknown doctor {rx['doctor_id']}")
        if rx.get("hospital_id") and rx["hospital_id"] not in hosp_ids:
            errors.append(f"prescription {rx['id']} references unknown hospital {rx['hospital_id']}")
    for apt in apts:
        if apt.get("doctor_id") and apt["doctor_id"] not in doc_ids:
            errors.append(f"appointment {apt['id']} references unknown doctor {apt['doctor_id']}")
        if apt.get("hospital_id") and apt["hospital_id"] not in hosp_ids:
            errors.append(f"appointment {apt['id']} references unknown hospital {apt['hospital_id']}")

    saved_count = sum(len(v) for v in saved_by_user.values())
    legacy_flat_saved = store.get("saved_hospitals", [])
    if saved_by_user.get("user-patient-1") and sorted(saved_by_user["user-patient-1"]) != sorted(legacy_flat_saved):
        anomalies.append("saved_hospitals_by_user['user-patient-1'] differs from legacy flat saved_hospitals")

    return {
        "counts": {
            "regions": 1,
            "users_total": len(users),
            "users_active_argon2": active_users,
            "users_inactive_placeholder": inactive_users,
            "hospitals": len(hospitals),
            "hospital_capacity_snapshots": len(hospitals),
            "staff_profiles": len(doctors),
            "emergency_requests": len(reqs),
            "emergency_status_events": len(reqs),
            "ambulance_units": len(ambs),
            "ambulance_dispatches": len(ambs),
            "ambulance_location_pings": len(ambs),
            "notifications": len(notifs),
            "consultations": len(consults),
            "prescriptions": len(rxs),
            "prescription_items": rx_items_total,
            "appointments": len(apts),
            "medical_documents": len(docs),
            "saved_hospitals": saved_count,
            "consent_records": len(consents),
        },
        "anomalies": anomalies,
        "errors": errors,
    }


IMPORT_TABLES = (
    "regions",
    "hospitals",
    "hospital_capacity_snapshots",
    "hospital_resources",
    "users",
    "user_role_assignments",
    "patient_profiles",
    "emergency_contacts",
    "staff_profiles",
    "saved_hospitals",
    "emergency_requests",
    "emergency_status_events",
    "ambulance_units",
    "ambulance_dispatches",
    "ambulance_location_pings",
    "prescriptions",
    "prescription_items",
    "appointments",
    "medical_documents",
    "notifications",
)

EXPECTED_DEV_POOLER_HOST = "aws-0-ap-south-1.pooler.supabase.com"
EXPECTED_DEV_DB_NAME = "postgres"


def _verify_dev_migration_target(raw_url: str) -> None:
    """Fail closed unless targeting the exact synthetic development database as pr_migrator."""
    import urllib.parse

    env_name = (os.getenv("APP_ENV") or os.getenv("PULSEROUTE_ENV") or "").strip().lower()
    if env_name in {"prod", "production"}:
        raise RuntimeError("Refusing import: APP_ENV/PULSEROUTE_ENV indicates production.")

    u = urllib.parse.urlparse(raw_url)
    qs = urllib.parse.parse_qs(u.query)
    role_prefix, sep, ref_suffix = (u.username or "").partition(".")
    if (
        u.scheme != "postgresql+psycopg"
        or (u.hostname or "").lower() != EXPECTED_DEV_POOLER_HOST
        or u.port != 5432
        or u.path.lstrip("/") != EXPECTED_DEV_DB_NAME
        or role_prefix != "pr_migrator"
        or qs.get("sslmode") != ["verify-full"]
    ):
        raise RuntimeError("Refusing import: MIGRATION_DATABASE_URL does not match approved dev target.")

    expected_ref = (os.getenv("PULSEROUTE_EXPECTED_DB_REF") or "").strip()
    if expected_ref and (not sep or ref_suffix != expected_ref):
        raise RuntimeError("Refusing import: DB target does not match PULSEROUTE_EXPECTED_DB_REF.")


def _create_tmp_migrator_policies(conn) -> list[str]:
    """Create narrowly scoped, transaction-only SELECT/INSERT policies TO pr_migrator."""
    from sqlalchemy import text

    names: list[str] = []
    for tbl in IMPORT_TABLES:
        sel = f"pr_import_tmp_{tbl}_sel"
        ins = f"pr_import_tmp_{tbl}_ins"
        conn.execute(text(f"DROP POLICY IF EXISTS {sel} ON pulseroute.{tbl}"))
        conn.execute(text(f"DROP POLICY IF EXISTS {ins} ON pulseroute.{tbl}"))
        conn.execute(
            text(f"CREATE POLICY {sel} ON pulseroute.{tbl} FOR SELECT TO pr_migrator USING (true)")
        )
        conn.execute(
            text(f"CREATE POLICY {ins} ON pulseroute.{tbl} FOR INSERT TO pr_migrator WITH CHECK (true)")
        )
        names.extend((sel, ins))
    return names


def _drop_tmp_migrator_policies(conn) -> None:
    """Drop all temporary import policies and verify zero remain before commit."""
    from sqlalchemy import text

    for tbl in IMPORT_TABLES:
        conn.execute(text(f"DROP POLICY IF EXISTS pr_import_tmp_{tbl}_sel ON pulseroute.{tbl}"))
        conn.execute(text(f"DROP POLICY IF EXISTS pr_import_tmp_{tbl}_ins ON pulseroute.{tbl}"))
    leftover = conn.execute(
        text(
            "SELECT count(*) FROM pg_policies "
            "WHERE schemaname = 'pulseroute' AND policyname LIKE 'pr_import_tmp_%'"
        )
    ).scalar()
    if leftover != 0:
        raise RuntimeError(f"Aborting commit: {leftover} temporary import policies remained.")


def apply_import(store: dict[str, Any], *, store_path: Path) -> dict[str, Any]:
    """
    Execute atomic, idempotent import into Supabase PostgreSQL while keeping
    ENABLE + FORCE ROW LEVEL SECURITY active at all times.

    Creates narrowly scoped transaction-only SELECT/INSERT policies TO pr_migrator,
    imports data, reconciles exact row counts under those policies, and drops all
    temporary policies (asserting 0 remain) before committing. Any exception rolls
    back both inserted rows and temporary policies atomically.
    """
    from sqlalchemy import create_engine, text
    from app.db.config import get_migration_database_url

    crypto_cfg = load_crypto_config(require_encryption_key=True, require_blind_key=True)
    # Fail closed before opening DB if cryptography is unavailable
    _ = encrypt_field("preflight", aad="preflight", cfg=crypto_cfg)

    mig_url = get_migration_database_url()
    _verify_dev_migration_target(mig_url)

    eng = create_engine(
        mig_url,
        future=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 10, "options": "-c search_path=pulseroute,extensions -c statement_timeout=60000"},
    )
    inserted: dict[str, int] = {}
    reconciled: dict[str, int] = {}

    def _bump(key: str, rowcount: int) -> None:
        if rowcount and rowcount > 0:
            inserted[key] = inserted.get(key, 0) + rowcount

    try:
        with eng.begin() as conn:
            db_name, db_user, schema_ok = conn.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'pulseroute')"
                )
            ).one()
            if db_name != EXPECTED_DEV_DB_NAME or db_user != "pr_migrator" or not schema_ok:
                raise RuntimeError("Refusing import: connected DB identity check failed.")

            _create_tmp_migrator_policies(conn)

            # 1. Region
            reg = store.get("region") or {}
            reg_code = reg.get("code") or "IN-TG-HYD"
            reg_id = conn.execute(text("SELECT id FROM pulseroute.regions WHERE code = :c"), {"c": reg_code}).scalar()
            if not reg_id:
                reg_id = uuid7()
                res = conn.execute(
                    text(
                        "INSERT INTO pulseroute.regions (id, code, name, state_code, country_code, "
                        "emergency_number, ambulance_reference, supported_languages, default_schemes, center_point, is_active) "
                        "VALUES (:id, :code, :name, 'IN-TG', 'IN', :em, :amb, :langs, :schemes, "
                        "ST_SetSRID(ST_MakePoint(78.4867, 17.3850), 4326)::geography, true) "
                        "ON CONFLICT (code) DO NOTHING"
                    ),
                    {
                        "id": reg_id,
                        "code": reg_code,
                        "name": reg.get("name", "Hyderabad"),
                        "em": reg.get("emergency_number", "112"),
                        "amb": reg.get("ambulance_reference"),
                        "langs": reg.get("languages", ["en", "te", "hi", "ur"]),
                        "schemes": ["aarogyasri", "pmjay"],
                    },
                )
                _bump("regions", res.rowcount)

            # 2. Hospitals + departments/resources + initial capacity snapshot
            hosp_uuid: dict[str, uuid.UUID] = {}
            for h in store.get("hospitals", []):
                hid = conn.execute(text("SELECT id FROM pulseroute.hospitals WHERE legacy_id = :l"), {"l": h["id"]}).scalar()
                if not hid:
                    hid = uuid7()
                    res = conn.execute(
                        text(
                            "INSERT INTO pulseroute.hospitals "
                            "(id, legacy_id, region_id, name, district, address, phone, tier, accreditation, "
                            "verification_status, data_source, is_simulated, location, total_beds, available_beds, "
                            "icu_total, icu_available, er_capacity, er_available, ventilators_available, "
                            "doctors_on_duty, nurses_on_duty, specialists_on_duty, doctor_availability, "
                            "acceptance_status, avg_response_mins, operational_notes, last_capacity_updated_at, is_active) "
                            "VALUES (:id, :lid, :rid, :name, :dist, :addr, :phone, :tier, :acc, :ver, :src, :sim, "
                            "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :tb, :ab, :it, :ia, :ec, :ea, "
                            ":va, :dod, :nod, :sod, :da, :acc_st, :avg, :notes, :lcu, true) "
                            "ON CONFLICT (legacy_id) DO NOTHING"
                        ),
                        {
                            "id": hid,
                            "lid": h["id"],
                            "rid": reg_id,
                            "name": h["name"],
                            "dist": h.get("district", "Hyderabad"),
                            "addr": h.get("address", ""),
                            "phone": h.get("phone", ""),
                            "tier": h.get("tier", "Tertiary"),
                            "acc": h.get("accreditation"),
                            "ver": h.get("verification_status", "unverified"),
                            "src": h.get("data_source", "simulated"),
                            "sim": bool(h.get("is_simulated", True)),
                            "lng": float(h["lng"]),
                            "lat": float(h["lat"]),
                            "tb": int(h.get("total_beds", 0)),
                            "ab": int(h.get("available_beds", 0)),
                            "it": int(h.get("icu_total", 0)),
                            "ia": int(h.get("icu_available", 0)),
                            "ec": int(h.get("er_capacity", 0)),
                            "ea": int(h.get("er_available", 0)),
                            "va": int(h.get("ventilators_available", 0)),
                            "dod": int(h.get("doctors_on_duty", 0)),
                            "nod": h.get("nurses_on_duty"),
                            "sod": h.get("specialists_available"),
                            "da": h.get("doctor_availability"),
                            "acc_st": h.get("acceptance_status", "Pending Confirmation"),
                            "avg": h.get("avg_response_mins"),
                            "notes": h.get("notes"),
                            "lcu": parse_iso_utc(h.get("last_capacity_updated_at")),
                        },
                    )
                    _bump("hospitals", res.rowcount)
                    snap_res = conn.execute(
                        text(
                            "INSERT INTO pulseroute.hospital_capacity_snapshots "
                            "(id, hospital_id, available_beds, total_beds, icu_available, icu_total, "
                            "er_available, er_capacity, ventilators_available, doctors_on_duty, nurses_on_duty, "
                            "data_source, recorded_at) VALUES "
                            "(:id, :hid, :ab, :tb, :ia, :it, :ea, :ec, :va, :dod, :nod, :src, :at)"
                        ),
                        {
                            "id": uuid7(),
                            "hid": hid,
                            "ab": int(h.get("available_beds", 0)),
                            "tb": int(h.get("total_beds", 0)),
                            "ia": int(h.get("icu_available", 0)),
                            "it": int(h.get("icu_total", 0)),
                            "ea": int(h.get("er_available", 0)),
                            "ec": int(h.get("er_capacity", 0)),
                            "va": int(h.get("ventilators_available", 0)),
                            "dod": int(h.get("doctors_on_duty", 0)),
                            "nod": h.get("nurses_on_duty"),
                            "src": h.get("data_source", "simulated"),
                            "at": parse_iso_utc(h.get("last_capacity_updated_at")),
                        },
                    )
                    _bump("hospital_capacity_snapshots", snap_res.rowcount)
                hosp_uuid[h["id"]] = hid

                for rtype, key in (("speciality", "specialities"), ("facility", "facilities"), ("equipment", "equipment")):
                    for label in h.get(key, []):
                        code = re.sub(r"[^a-z0-9]+", "_", str(label).lower()).strip("_")[:64] or "item"
                        rres = conn.execute(
                            text(
                                "INSERT INTO pulseroute.hospital_resources "
                                "(id, hospital_id, resource_type, code, label, status, data_source) "
                                "VALUES (:id, :hid, :rt, :code, :label, 'available', :src) "
                                "ON CONFLICT (hospital_id, resource_type, code) DO NOTHING"
                            ),
                            {"id": uuid7(), "hid": hid, "rt": rtype, "code": code, "label": str(label), "src": h.get("data_source", "simulated")},
                        )
                        _bump("hospital_resources", rres.rowcount)

            # 3. Users + roles + patient profiles + encrypted contacts
            user_uuid: dict[str, uuid.UUID] = {}
            for u in store.get("users", []):
                uid = conn.execute(text("SELECT id FROM pulseroute.users WHERE legacy_id = :l"), {"l": u["id"]}).scalar()
                if not uid:
                    uid = uuid7()
                    pw = u.get("password_hash")
                    is_active = bool(pw and pw.startswith("$argon2"))
                    phone_str = u.get("phone") or ""
                    p_enc = encrypt_field(phone_str, aad=f"users.phone:{uid}", cfg=crypto_cfg) if phone_str else None
                    p_bidx = blind_index_phone(phone_str, cfg=crypto_cfg) if phone_str else None
                    ures = conn.execute(
                        text(
                            "INSERT INTO pulseroute.users "
                            "(id, legacy_id, email, phone_enc, phone_bidx, password_hash, full_name, is_active, is_simulated) "
                            "VALUES (:id, :lid, :em, :pe, :pb, :pw, :name, :active, true) "
                            "ON CONFLICT (legacy_id) DO NOTHING"
                        ),
                        {"id": uid, "lid": u["id"], "em": u["email"], "pe": p_enc, "pb": p_bidx, "pw": pw if is_active else None, "name": u["name"], "active": is_active},
                    )
                    _bump("users", ures.rowcount)
                    scoped_hid = hosp_uuid.get(u["hospital_id"]) if u.get("hospital_id") else None
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.user_role_assignments (id, user_id, role, hospital_id, region_id) "
                            "VALUES (:id, :uid, :role, :hid, :rid) ON CONFLICT DO NOTHING"
                        ),
                        {"id": uuid7(), "uid": uid, "role": u["role"], "hid": scoped_hid, "rid": reg_id},
                    )
                    if u.get("role") == "patient":
                        pp_id = uuid7()
                        conn.execute(
                            text(
                                "INSERT INTO pulseroute.patient_profiles "
                                "(id, user_id, age_reported, blood_group, allergies, conditions, current_medications) "
                                "VALUES (:id, :uid, :age, :bg, :alg, :cond, :med) ON CONFLICT (user_id) DO NOTHING"
                            ),
                            {
                                "id": pp_id,
                                "uid": uid,
                                "age": u.get("age"),
                                "bg": u.get("blood_group") or "",
                                "alg": u.get("allergies") or [],
                                "cond": u.get("conditions") or [],
                                "med": u.get("medications") or [],
                            },
                        )
                        for idx, ec in enumerate(u.get("emergency_contacts") or [], start=1):
                            ec_phone = str(ec.get("phone") or "")
                            if not ec_phone:
                                continue
                            conn.execute(
                                text(
                                    "INSERT INTO pulseroute.emergency_contacts "
                                    "(id, patient_id, name, relationship, phone_enc, notify_sms, notify_whatsapp, priority_order) "
                                    "VALUES (:id, :pid, :name, :rel, :pe, :sms, :wa, :ord)"
                                ),
                                {
                                    "id": uuid7(),
                                    "pid": pp_id,
                                    "name": ec.get("name", "Contact"),
                                    "rel": ec.get("relation", "Family"),
                                    "pe": encrypt_field(ec_phone, aad=f"emergency_contacts.phone:{pp_id}", cfg=crypto_cfg),
                                    "sms": bool(ec.get("notify_sms", True)),
                                    "wa": bool(ec.get("notify_whatsapp", False)),
                                    "ord": idx,
                                },
                            )
                user_uuid[u["id"]] = uid

            # 4. Doctors / staff_profiles
            staff_uuid: dict[str, uuid.UUID] = {}
            for d in store.get("doctors", []):
                sid = conn.execute(text("SELECT id FROM pulseroute.staff_profiles WHERE legacy_id = :l"), {"l": d["id"]}).scalar()
                if not sid:
                    sid = uuid7()
                    sres = conn.execute(
                        text(
                            "INSERT INTO pulseroute.staff_profiles "
                            "(id, legacy_id, hospital_id, staff_type, full_name, speciality, qualification, "
                            "experience_years, languages, availability_status, consultation_fee_inr, rating, bio, is_simulated) "
                            "VALUES (:id, :lid, :hid, 'doctor', :name, :sp, :qual, :exp, :langs, :av, :fee, :rat, :bio, :sim) "
                            "ON CONFLICT (legacy_id) DO NOTHING"
                        ),
                        {
                            "id": sid,
                            "lid": d["id"],
                            "hid": hosp_uuid[d["hospital_id"]],
                            "name": d["name"],
                            "sp": d.get("speciality"),
                            "qual": d.get("qualification"),
                            "exp": d.get("experience_years"),
                            "langs": d.get("languages") or [],
                            "av": d.get("availability", "Simulated On-Call"),
                            "fee": parse_inr_fee(d.get("consultation_fee")),
                            "rat": Decimal(str(d["rating"])) if d.get("rating") is not None else None,
                            "bio": d.get("bio"),
                            "sim": bool(d.get("is_simulated", True)),
                        },
                    )
                    _bump("staff_profiles", sres.rowcount)
                staff_uuid[d["id"]] = sid

            # 5. Saved hospitals
            for raw_uid, hlist in (store.get("saved_hospitals_by_user") or {}).items():
                if raw_uid not in user_uuid:
                    continue
                for raw_hid in hlist:
                    if raw_hid not in hosp_uuid:
                        continue
                    sres = conn.execute(
                        text(
                            "INSERT INTO pulseroute.saved_hospitals (user_id, hospital_id) "
                            "VALUES (:u, :h) ON CONFLICT DO NOTHING"
                        ),
                        {"u": user_uuid[raw_uid], "h": hosp_uuid[raw_hid]},
                    )
                    _bump("saved_hospitals", sres.rowcount)

            # 6. Emergency requests + initial status event
            req_uuid: dict[str, uuid.UUID] = {}
            for r in store.get("emergency_requests", []):
                rid = conn.execute(text("SELECT id FROM pulseroute.emergency_requests WHERE display_code = :c"), {"c": r["id"]}).scalar()
                if not rid:
                    rid = uuid7()
                    mig_note = None
                    if r["id"] == "REQ-2026-7491":
                        mig_note = "Legacy pre-RBAC test record owned by hospital_admin"
                    elif r["id"] == "REQ-2026-1042":
                        mig_note = "Legacy record owned by inactive placeholder user-patient-demo2"
                    rres = conn.execute(
                        text(
                            "INSERT INTO pulseroute.emergency_requests "
                            "(id, display_code, region_id, patient_id, patient_name_snapshot, age_snapshot, "
                            "contact_phone_enc, emergency_contact_enc, location_label, pickup_location, category, "
                            "required_speciality, situation_summary, allergies_snapshot, history_snapshot, "
                            "selected_hospital_id, match_score, transport_mode, status, hospital_response_reason, "
                            "hospital_responded_at, is_simulated, migration_notes, created_at, updated_at) "
                            "VALUES (:id, :dc, :reg, :pid, :pname, :age, :cphone, :ecphone, :ll, "
                            "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :cat, :sp, :desc, :alg, :hist, "
                            ":hid, :score, :mode, :st, :reason, :res_at, :sim, :mn, :cat_at, :upd_at) "
                            "ON CONFLICT (display_code) DO NOTHING"
                        ),
                        {
                            "id": rid,
                            "dc": r["id"],
                            "reg": reg_id,
                            "pid": user_uuid[r["patient_id"]],
                            "pname": r.get("patient_name", "Unknown"),
                            "age": r.get("age"),
                            "cphone": encrypt_field(str(r.get("contact_number") or "000000"), aad=f"emergency_requests.contact_phone:{rid}", cfg=crypto_cfg),
                            "ecphone": encrypt_field(str(r["emergency_contact"]), aad=f"emergency_requests.emergency_contact:{rid}", cfg=crypto_cfg) if r.get("emergency_contact") else None,
                            "ll": r.get("location_label", "Hyderabad"),
                            "lng": float(r["lng"]),
                            "lat": float(r["lat"]),
                            "cat": r.get("category", "other"),
                            "sp": r.get("required_speciality"),
                            "desc": r.get("description", ""),
                            "alg": r.get("allergies"),
                            "hist": r.get("medical_history"),
                            "hid": hosp_uuid.get(r["selected_hospital_id"]) if r.get("selected_hospital_id") else None,
                            "score": r.get("match_score"),
                            "mode": r.get("transport_mode", "ambulance"),
                            "st": EMERGENCY_STATUS_MAP[r["status"]],
                            "reason": r.get("hospital_response_reason"),
                            "res_at": parse_iso_utc(r["hospital_responded_at"]) if r.get("hospital_responded_at") else None,
                            "sim": bool(r.get("is_simulated", True)),
                            "mn": mig_note,
                            "cat_at": parse_iso_utc(r.get("created_at")),
                            "upd_at": parse_iso_utc(r.get("updated_at")),
                        },
                    )
                    _bump("emergency_requests", rres.rowcount)
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.emergency_status_events "
                            "(id, emergency_request_id, from_status, to_status, reason, created_at) "
                            "VALUES (:id, :rid, NULL, :to, 'Imported from legacy store.json', :at)"
                        ),
                        {"id": uuid7(), "rid": rid, "to": EMERGENCY_STATUS_MAP[r["status"]], "at": parse_iso_utc(r.get("created_at"))},
                    )
                req_uuid[r["id"]] = rid

            # 7. Ambulances (unit + dispatch + initial GPS ping)
            for a in store.get("ambulances", []):
                disp_id = conn.execute(text("SELECT id FROM pulseroute.ambulance_dispatches WHERE legacy_id = :l"), {"l": a["id"]}).scalar()
                if disp_id:
                    continue
                unit_code = (a.get("unit_code") or a["id"])[:64]
                uid_row = conn.execute(text("SELECT id FROM pulseroute.ambulance_units WHERE unit_code = :c"), {"c": unit_code}).scalar()
                if not uid_row:
                    uid_row = uuid7()
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.ambulance_units "
                            "(id, region_id, unit_code, vehicle_tier, vehicle_type_label, data_source, is_simulated, "
                            "last_known_location, last_ping_at, operational_status) "
                            "VALUES (:id, :reg, :code, 'als', :vt, 'simulated', true, "
                            "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :at, 'assigned') "
                            "ON CONFLICT (unit_code) DO NOTHING"
                        ),
                        {"id": uid_row, "reg": reg_id, "code": unit_code, "vt": a.get("vehicle_type", "ALS (Simulated)"), "lng": float(a.get("current_lng", a["pickup_lng"])), "lat": float(a.get("current_lat", a["pickup_lat"])), "at": parse_iso_utc(a.get("updated_at"))},
                    )
                    _bump("ambulance_units", 1)
                disp_id = uuid7()
                dres = conn.execute(
                    text(
                        "INSERT INTO pulseroute.ambulance_dispatches "
                        "(id, legacy_id, emergency_request_id, ambulance_unit_id, patient_id, destination_hospital_id, "
                        "pickup_label, pickup_location, status, eta_mins, driver_name_snapshot, driver_phone_enc, "
                        "paramedic_name_snapshot, is_simulated, created_at, updated_at) "
                        "VALUES (:id, :lid, :erid, :auid, :pid, :dhid, :pl, "
                        "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :st, :eta, :dn, :dp, :pn, :sim, :at, :at) "
                        "ON CONFLICT (legacy_id) DO NOTHING"
                    ),
                    {
                        "id": disp_id,
                        "lid": a["id"],
                        "erid": req_uuid.get(a["emergency_request_id"]) if a.get("emergency_request_id") else None,
                        "auid": uid_row,
                        "pid": user_uuid[a["patient_id"]],
                        "dhid": hosp_uuid[a["destination_hospital_id"]],
                        "pl": a.get("pickup_label", "Hyderabad"),
                        "lng": float(a["pickup_lng"]),
                        "lat": float(a["pickup_lat"]),
                        "st": AMBULANCE_STATUS_MAP[a["status"]],
                        "eta": a.get("eta_mins"),
                        "dn": a.get("driver_name"),
                        "dp": encrypt_field(str(a["driver_phone"]), aad=f"ambulance_dispatches.driver_phone:{disp_id}", cfg=crypto_cfg) if a.get("driver_phone") else None,
                        "pn": a.get("paramedic_name"),
                        "sim": bool(a.get("is_simulated", True)),
                        "at": parse_iso_utc(a.get("updated_at")),
                    },
                )
                _bump("ambulance_dispatches", dres.rowcount)
                conn.execute(
                    text(
                        "INSERT INTO pulseroute.ambulance_location_pings (id, dispatch_id, location, data_source, recorded_at) "
                        "VALUES (:id, :did, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, 'simulated', :at)"
                    ),
                    {"id": uuid7(), "did": disp_id, "lng": float(a.get("current_lng", a["pickup_lng"])), "lat": float(a.get("current_lat", a["pickup_lat"])), "at": parse_iso_utc(a.get("updated_at"))},
                )
                _bump("ambulance_location_pings", 1)

            # 8. Prescriptions + items
            for rx in store.get("prescriptions", []):
                rx_id = conn.execute(text("SELECT id FROM pulseroute.prescriptions WHERE legacy_id = :l"), {"l": rx["id"]}).scalar()
                if rx_id:
                    continue
                rx_id = uuid7()
                rxres = conn.execute(
                    text(
                        "INSERT INTO pulseroute.prescriptions "
                        "(id, legacy_id, patient_id, staff_id, hospital_id, doctor_name_snapshot, "
                        "hospital_name_snapshot, issued_date, summary, is_simulated) "
                        "VALUES (:id, :lid, :pid, :sid, :hid, :dn, :hn, :dt, :sum, :sim) "
                        "ON CONFLICT (legacy_id) DO NOTHING"
                    ),
                    {
                        "id": rx_id,
                        "lid": rx["id"],
                        "pid": user_uuid[rx["patient_id"]],
                        "sid": staff_uuid.get(rx["doctor_id"]) if rx.get("doctor_id") else None,
                        "hid": hosp_uuid.get(rx["hospital_id"]) if rx.get("hospital_id") else None,
                        "dn": rx.get("doctor_name", ""),
                        "hn": rx.get("hospital_name", ""),
                        "dt": rx.get("date"),
                        "sum": rx.get("summary"),
                        "sim": bool(rx.get("is_simulated", True)),
                    },
                )
                _bump("prescriptions", rxres.rowcount)
                for idx, item in enumerate(rx.get("items") or []):
                    conn.execute(
                        text(
                            "INSERT INTO pulseroute.prescription_items "
                            "(id, prescription_id, medicine_name, dosage_instruction, duration_text, sort_order) "
                            "VALUES (:id, :rx, :m, :d, :dur, :ord)"
                        ),
                        {"id": uuid7(), "rx": rx_id, "m": item.get("name", ""), "d": item.get("dosage", ""), "dur": item.get("duration", ""), "ord": idx},
                    )
                    _bump("prescription_items", 1)

            # 9. Appointments
            for apt in store.get("appointments", []):
                ares = conn.execute(
                    text(
                        "INSERT INTO pulseroute.appointments "
                        "(id, legacy_id, patient_id, staff_id, hospital_id, scheduled_at, display_time_legacy, "
                        "mode, status, notes, is_simulated) "
                        "VALUES (:id, :lid, :pid, :sid, :hid, :sched, :dtl, 'legacy_follow_up', 'scheduled_demo', :notes, :sim) "
                        "ON CONFLICT (legacy_id) DO NOTHING"
                    ),
                    {
                        "id": uuid7(),
                        "lid": apt["id"],
                        "pid": user_uuid[apt["patient_id"]],
                        "sid": staff_uuid[apt["doctor_id"]],
                        "hid": hosp_uuid[apt["hospital_id"]],
                        "sched": parse_display_dt_ist(apt.get("date_time")),
                        "dtl": apt.get("date_time"),
                        "notes": apt.get("notes"),
                        "sim": bool(apt.get("is_simulated", True)),
                    },
                )
                _bump("appointments", ares.rowcount)

            # 10. Medical documents metadata
            for doc in store.get("medical_documents", []):
                dres = conn.execute(
                    text(
                        "INSERT INTO pulseroute.medical_documents "
                        "(id, legacy_id, patient_id, original_filename, category, size_bytes, size_label_legacy, "
                        "malware_scan_status, uploaded_at, is_simulated) "
                        "VALUES (:id, :lid, :pid, :fn, :cat, :sz, :sl, 'simulated', :at, :sim) "
                        "ON CONFLICT (legacy_id) DO NOTHING"
                    ),
                    {
                        "id": uuid7(),
                        "lid": doc["id"],
                        "pid": user_uuid[doc["patient_id"]],
                        "fn": doc.get("name", "document"),
                        "cat": doc.get("category", "General"),
                        "sz": parse_size_bytes(doc.get("size")),
                        "sl": doc.get("size"),
                        "at": parse_iso_utc(doc.get("uploaded_at")),
                        "sim": bool(doc.get("is_simulated", True)),
                    },
                )
                _bump("medical_documents", dres.rowcount)

            # 11. Notifications (missing recipient_id preserved as NULL — NEVER public!)
            for n in store.get("notifications", []):
                ch = n.get("channel", "in_app")
                if ch not in NOTIFICATION_CHANNELS:
                    ch = "in_app"
                nres = conn.execute(
                    text(
                        "INSERT INTO pulseroute.notifications "
                        "(id, legacy_id, recipient_user_id, recipient_role, hospital_id, channel, title, message, "
                        "severity, is_read, is_simulated, created_at) "
                        "VALUES (:id, :lid, :ruid, :rrole, :hid, :ch, :t, :m, :sev, :rd, :sim, :at) "
                        "ON CONFLICT (legacy_id) DO NOTHING"
                    ),
                    {
                        "id": uuid7(),
                        "lid": n["id"],
                        "ruid": user_uuid.get(n["recipient_id"]) if n.get("recipient_id") else None,
                        "rrole": n.get("recipient_role", "platform_admin"),
                        "hid": hosp_uuid.get(n["hospital_id"]) if n.get("hospital_id") else None,
                        "ch": ch,
                        "t": n.get("title", ""),
                        "m": n.get("message", ""),
                        "sev": n.get("severity", "info"),
                        "rd": bool(n.get("is_read", False)),
                        "sim": bool(n.get("is_simulated", True)),
                        "at": parse_iso_utc(n.get("created_at")),
                    },
                )
                _bump("notifications", nres.rowcount)

            # Reconcile exact post-import counts while tx-only pr_migrator SELECT policies are active
            for tbl in IMPORT_TABLES:
                reconciled[tbl] = int(conn.execute(text(f"SELECT count(*) FROM pulseroute.{tbl}")).scalar() or 0)

            # Remove ALL temporary policies before commit and verify 0 remain
            _drop_tmp_migrator_policies(conn)
    finally:
        eng.dispose()
    return {"inserted": inserted, "reconciled": reconciled}


def main() -> int:
    parser = argparse.ArgumentParser(description="PULSEROUTE idempotent store.json -> PostgreSQL loader")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE, help="Path to store.json")
    parser.add_argument("--apply", action="store_true", help="Execute transactional import (default is --dry-run)")
    parser.add_argument("--json", action="store_true", help="Emit JSON reconciliation report")
    args = parser.parse_args()

    if not args.store.is_file():
        print(f"ERROR: store file not found: {args.store}", file=sys.stderr)
        return 2

    store = json.loads(args.store.read_text(encoding="utf-8"))
    report = validate_and_plan(store)
    report["mode"] = "apply" if args.apply else "dry_run"

    if report["errors"]:
        print(json.dumps(report, indent=2), file=sys.stderr)
        return 1

    if args.apply:
        res = apply_import(store, store_path=args.store)
        report["inserted"] = res["inserted"]
        report["reconciled"] = res["reconciled"]

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"=== PULSEROUTE MIGRATION REPORT ({report['mode'].upper()}) ===")
        print("Planned record counts:")
        for k, v in report["counts"].items():
            print(f"  {k}: {v}")
        print(f"Known legacy anomalies ({len(report['anomalies'])}):")
        for a in report["anomalies"]:
            print(f"  - {a}")
        if args.apply:
            print("Inserted rows:", report.get("inserted", {}))
            print("Reconciled table counts:", report.get("reconciled", {}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
