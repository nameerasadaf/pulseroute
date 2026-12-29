"""
PostgreSQL Repository for Batch 05 — ALL 20+ endpoints covered with exact schema column parity.

Targets: `prescriptions`, `prescription_items`, `medication_reminders`, `discharge_plans`,
`recovery_checkins`, `pharmacies`, `pharmacy_orders`, `laboratories`, `lab_orders`,
`lab_reports`, `blood_requests`, `scheme_packages`, `insurance_policies`, `cost_estimates`,
`preauth_requests`.

Guarantees:
- Lazy `pr_app_rw` pooler engine with transaction-local `set_rls_context(...)`.
- Zero silent JSON fallback on database failure.
- AES-256-GCM encryption for `insurance_policies.policy_number_enc` (`policy_number_last4` masked).
- Fixed-precision `Decimal` INR financial amounts.
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import clear_rls_context, get_session_factory, set_rls_context
from app.security.crypto import encrypt_field

_PHARM_STATUS_MAP = {
    "Draft": "requested",
    "Submitted": "requested",
    "Awaiting pharmacy review": "requested",
    "Availability confirmed in demo": "confirmed",
    "Unavailable": "cancelled",
    "Cancelled": "cancelled",
    "Completed in demo": "completed",
}


class PostgresServicesAffordRepository:
    """Complete transaction-safe PostgreSQL repository for `services_afford.py`."""

    # --- Prescriptions ---

    def list_prescriptions(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text(
                    "SELECT id, COALESCE(legacy_id, id::text) AS display_id, patient_id::text, "
                    "doctor_name_snapshot AS doctor_name, hospital_name_snapshot AS hospital_name, "
                    "issued_date, summary, is_simulated FROM pulseroute.prescriptions ORDER BY created_at DESC LIMIT 100"
                )
            ).mappings().all()
            out = []
            for r in rows:
                items = session.execute(
                    text("SELECT medicine_name, dosage_instruction, duration_text FROM pulseroute.prescription_items WHERE prescription_id = :pid ORDER BY sort_order"),
                    {"pid": r["id"]},
                ).mappings().all()
                out.append({
                    "id": r["display_id"],
                    "patient_id": r["patient_id"],
                    "doctor_name": r["doctor_name"],
                    "hospital_name": r["hospital_name"],
                    "date": r["issued_date"].isoformat() if r["issued_date"] else None,
                    "notes": r["summary"],
                    "items": [{"medicine_name": i["medicine_name"], "dosage": i["dosage_instruction"], "instructions": i["dosage_instruction"], "duration": i["duration_text"]} for i in items],
                    "ai_generated": False,
                    "is_simulated": bool(r["is_simulated"]),
                })
            session.commit()
            return out
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_prescription(self, *, user: dict[str, Any], patient_id: str, items: list[dict[str, Any]], notes: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rx_id = uuid7()
            lid = f"RX-{str(rx_id).split('-')[0][:8].upper()}"
            hname = "PULSEROUTE Demo Hospital"
            hid = user.get("hospital_id")
            if hid:
                found = session.execute(
                    text("SELECT name FROM pulseroute.hospitals WHERE id::text = :h OR legacy_id = :h LIMIT 1"),
                    {"h": hid},
                ).scalar()
                if found:
                    hname = found
            session.execute(
                text(
                    "INSERT INTO pulseroute.prescriptions "
                    "(id, legacy_id, patient_id, doctor_name_snapshot, hospital_name_snapshot, issued_date, summary, is_simulated) "
                    "VALUES (:id, :lid, :pid, :dn, :hn, CURRENT_DATE, :sm, true)"
                ),
                {"id": rx_id, "lid": lid, "pid": patient_id, "dn": user.get("name", "Clinician"), "hn": hname, "sm": notes.strip()},
            )
            for idx, it in enumerate(items):
                session.execute(
                    text(
                        "INSERT INTO pulseroute.prescription_items (id, prescription_id, medicine_name, dosage_instruction, duration_text, sort_order) "
                        "VALUES (:id, :rx, :mn, :di, :dt, :so)"
                    ),
                    {
                        "id": uuid7(),
                        "rx": rx_id,
                        "mn": it["medicine_name"],
                        "di": f"{it['dosage']} — {it['instructions']}",
                        "dt": it.get("duration") or "As directed",
                        "so": idx,
                    },
                )
            session.commit()
            return {"id": lid, "patient_id": patient_id, "doctor_name": user.get("name", "Clinician"), "items": items, "ai_generated": False, "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Medication Reminders & Adherence ---

    def list_med_reminders(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT id::text, medication_name, dosage_label, schedule_time, adherence_log_json, provenance, created_at FROM pulseroute.medication_reminders WHERE is_active = true ORDER BY created_at DESC LIMIT 100")
            ).mappings().all()
            session.commit()
            return [
                {"id": r["id"], "medication_name": r["medication_name"], "dosage_label": r["dosage_label"], "schedule_time": r["schedule_time"], "adherence_log": list(r["adherence_log_json"] or []), "provenance": r["provenance"], "created_at": r["created_at"].isoformat() if r["created_at"] else None}
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_med_reminder(self, *, user: dict[str, Any], medication_name: str, schedule_time: str, dosage_label: str = "") -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rid = uuid7()
            session.execute(
                text("INSERT INTO pulseroute.medication_reminders (id, patient_id, medication_name, dosage_label, schedule_time, provenance) VALUES (:id, :uid, :m, :d, :t, 'patient_reported')"),
                {"id": rid, "uid": user["id"], "m": medication_name.strip(), "d": dosage_label.strip(), "t": schedule_time},
            )
            session.commit()
            return {"id": str(rid), "patient_id": user["id"], "medication_name": medication_name.strip(), "dosage_label": dosage_label.strip(), "schedule_time": schedule_time, "adherence_log": [], "provenance": "patient_reported"}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def log_med_adherence(self, *, user: dict[str, Any], reminder_id: str, taken: bool, note: str = "") -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            entry = {"taken": taken, "note": note.strip(), "at": datetime.now(timezone.utc).isoformat(), "provenance": "patient_reported"}
            res = session.execute(
                text("UPDATE pulseroute.medication_reminders SET adherence_log_json = CAST(:entry AS jsonb) || COALESCE(adherence_log_json, '[]'::jsonb), updated_at = now() WHERE id::text = :id"),
                {"id": reminder_id, "entry": json.dumps([entry])},
            )
            if not res.rowcount:
                raise LookupError("Medication reminder not found or access denied.")
            session.commit()
            return {"id": reminder_id, "logged": entry}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Recovery Hub & Discharge Plans ---

    def get_recovery_hub(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            plans = session.execute(
                text("SELECT id::text, patient_id::text, milestones_json, checklist_json, status, created_at FROM pulseroute.discharge_plans ORDER BY created_at DESC LIMIT 20")
            ).mappings().all()
            chks = session.execute(
                text("SELECT id::text, symptoms_note, completed_tasks, shared_with_caregivers, provenance, created_at FROM pulseroute.recovery_checkins ORDER BY created_at DESC LIMIT 30")
            ).mappings().all()
            rems = session.execute(
                text("SELECT id::text, medication_name, schedule_time FROM pulseroute.medication_reminders WHERE is_active = true LIMIT 10")
            ).mappings().all()
            session.commit()
            return {
                "discharge_plans": [{"id": p["id"], "patient_id": p["patient_id"], "instructions": (p["milestones_json"] or [{}])[0].get("instructions", ""), "status": p["status"], "created_at": p["created_at"].isoformat() if p["created_at"] else None} for p in plans],
                "check_ins": [{**dict(c), "completed_tasks": list(c["completed_tasks"] or []), "created_at": c["created_at"].isoformat() if c["created_at"] else None} for c in chks],
                "follow_up_appointments": [],
                "medication_reminders": [dict(r) for r in rems],
                "safety_guidance": "Contact a qualified healthcare professional for worsening symptoms. Call 112 immediately for emergencies.",
                "auto_diagnosis_enabled": False,
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_recovery_checkin(self, *, user: dict[str, Any], symptoms_note: str, completed_tasks: list[str], shared_with_caregivers: bool) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            cid = uuid7()
            session.execute(
                text("INSERT INTO pulseroute.recovery_checkins (id, patient_id, symptoms_note, completed_tasks, shared_with_caregivers, provenance) VALUES (:id, :uid, :s, :tasks, :sh, 'patient_reported')"),
                {"id": cid, "uid": user["id"], "s": symptoms_note.strip(), "tasks": completed_tasks, "sh": shared_with_caregivers},
            )
            session.commit()
            return {"id": str(cid), "patient_id": user["id"], "symptoms_note": symptoms_note.strip(), "completed_tasks": completed_tasks, "shared_with_caregivers": shared_with_caregivers, "provenance": "patient_reported", "automated_diagnosis": None}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_discharge_plan(self, *, user: dict[str, Any], patient_id: str, hospital_id: str, instructions: str, daily_tasks: list[str]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            hid = session.execute(
                text("SELECT id FROM pulseroute.hospitals WHERE legacy_id = :h OR id::text = :h LIMIT 1"),
                {"h": hospital_id},
            ).scalar()
            if not hid:
                raise LookupError("Hospital not found.")
            did = uuid7()
            session.execute(
                text("INSERT INTO pulseroute.discharge_plans (id, patient_id, hospital_id, checklist_json, milestones_json, status) VALUES (:id, :pid, :hid, CAST(:chk AS jsonb), CAST(:mil AS jsonb), 'active')"),
                {"id": did, "pid": patient_id, "hid": hid, "chk": json.dumps([{"task": t} for t in daily_tasks]), "mil": json.dumps([{"instructions": instructions.strip()}])},
            )
            session.commit()
            return {"id": str(did), "patient_id": patient_id, "status": "active", "instructions": instructions.strip()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Pharmacies & Orders ---

    def list_pharmacies(self, *, q: str | None = None) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text("SELECT id::text, name, verification_status, supports_delivery, is_24x7, is_simulated FROM pulseroute.pharmacies WHERE is_active = true ORDER BY name")
            ).mappings().all()
            session.commit()
            out = [dict(r) for r in rows]
            if q:
                out = [p for p in out if q.lower() in p["name"].lower()]
            return out
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_pharmacy_orders(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT display_code AS id, pharmacy_id::text, fulfillment_mode, estimated_total_inr, status, is_simulated, created_at FROM pulseroute.pharmacy_orders ORDER BY created_at DESC LIMIT 100")
            ).mappings().all()
            session.commit()
            return [{**dict(r), "estimated_total_inr": float(r["estimated_total_inr"] or 0), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_pharmacy_order(self, *, user: dict[str, Any], pharmacy_id: str, fulfillment_mode: str, estimated_total_inr: float = 450.0) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            ph_uuid = session.execute(text("SELECT id FROM pulseroute.pharmacies WHERE id::text = :p LIMIT 1"), {"p": pharmacy_id}).scalar()
            if not ph_uuid:
                raise LookupError("Pharmacy not found.")
            oid = uuid7()
            dc = f"PHR-{str(oid).split('-')[0][:8].upper()}"
            session.execute(
                text("INSERT INTO pulseroute.pharmacy_orders (id, display_code, patient_id, pharmacy_id, fulfillment_mode, estimated_total_inr, status, is_simulated) VALUES (:id, :dc, :uid, :phid, :fm, :est, 'requested', true)"),
                {"id": oid, "dc": dc, "uid": user["id"], "phid": ph_uuid, "fm": fulfillment_mode, "est": Decimal(str(estimated_total_inr)).quantize(Decimal("0.01"))},
            )
            session.commit()
            return {"id": dc, "pharmacy_id": str(ph_uuid), "fulfillment_mode": fulfillment_mode, "status": "requested", "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_pharmacy_order_status(self, *, user: dict[str, Any], order_code: str, status_label: str, estimated_total_inr: float | None = None) -> dict[str, Any]:
        db_st = _PHARM_STATUS_MAP.get(status_label)
        if not db_st:
            raise ValueError(f"Invalid pharmacy status: {status_label}")
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            res = session.execute(
                text("UPDATE pulseroute.pharmacy_orders SET status = :st, estimated_total_inr = COALESCE(:est, estimated_total_inr), updated_at = now() WHERE display_code = :c OR id::text = :c"),
                {"c": order_code, "st": db_st, "est": Decimal(str(estimated_total_inr)).quantize(Decimal("0.01")) if estimated_total_inr is not None else None},
            )
            if not res.rowcount:
                raise LookupError("Pharmacy order not found or access denied.")
            session.commit()
            return {"id": order_code, "status": status_label, "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Laboratories, Orders & Reports ---

    def list_labs(self) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text("SELECT id::text, name, verification_status, supports_home_collection, is_simulated FROM pulseroute.laboratories WHERE is_active = true ORDER BY name")
            ).mappings().all()
            session.commit()
            return [dict(r) for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_lab_orders(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT display_code AS id, laboratory_id::text, test_codes, collection_mode, estimated_total_inr, status, is_simulated, created_at FROM pulseroute.lab_orders ORDER BY created_at DESC LIMIT 100")
            ).mappings().all()
            session.commit()
            return [{**dict(r), "test_codes": list(r["test_codes"] or []), "estimated_total_inr": float(r["estimated_total_inr"] or 0), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_lab_order(self, *, user: dict[str, Any], laboratory_id: str, test_codes: list[str], collection_mode: str, estimated_total_inr: float) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            lab_uuid = session.execute(text("SELECT id FROM pulseroute.laboratories WHERE id::text = :l LIMIT 1"), {"l": laboratory_id}).scalar()
            if not lab_uuid:
                raise LookupError("Laboratory not found.")
            oid = uuid7()
            dc = f"LABO-{str(oid).split('-')[0][:8].upper()}"
            session.execute(
                text("INSERT INTO pulseroute.lab_orders (id, display_code, patient_id, laboratory_id, test_codes, collection_mode, estimated_total_inr, status, is_simulated) VALUES (:id, :dc, :uid, :lid, :tc, :cm, :est, 'requested', true)"),
                {"id": oid, "dc": dc, "uid": user["id"], "lid": lab_uuid, "tc": test_codes, "cm": collection_mode, "est": Decimal(str(estimated_total_inr)).quantize(Decimal("0.01"))},
            )
            session.commit()
            return {"id": dc, "laboratory_id": str(lab_uuid), "test_codes": test_codes, "collection_mode": collection_mode, "status": "requested", "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_lab_order(self, *, user: dict[str, Any], order_code: str, status: str | None = None) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            if user["role"] == "patient" and status and status != "cancelled":
                raise PermissionError("Patients may only cancel their lab request.")
            res = session.execute(
                text("UPDATE pulseroute.lab_orders SET status = COALESCE(:st, status), updated_at = now() WHERE display_code = :c OR id::text = :c"),
                {"c": order_code, "st": status},
            )
            if not res.rowcount:
                raise LookupError("Lab order not found or access denied.")
            session.commit()
            return {"id": order_code, "status": status}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_lab_reports(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT id::text, lab_order_id::text, has_abnormal_flag, verified_by_lab, issued_at FROM pulseroute.lab_reports ORDER BY issued_at DESC NULLS LAST LIMIT 50")
            ).mappings().all()
            session.commit()
            return [{**dict(r), "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Blood Requests ---

    def create_blood_request(self, *, user: dict[str, Any], blood_bank_ref: str, blood_bank_name: str, blood_group: str, component_type: str, units_needed: int, notes: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            bid = uuid7()
            code = f"BLD-{str(bid).split('-')[0][:8].upper()}"
            session.execute(
                text("INSERT INTO pulseroute.blood_requests (id, display_code, patient_id, blood_bank_ref, blood_bank_name, blood_group, component_type, units_needed, status, notes, is_simulated) VALUES (:id, :dc, :uid, :bref, :bname, :bg, :ct, :un, 'provider_confirmation_pending', :n, true)"),
                {"id": bid, "dc": code, "uid": user["id"], "bref": blood_bank_ref, "bname": blood_bank_name, "bg": blood_group.upper(), "ct": component_type, "un": units_needed, "n": notes.strip()},
            )
            session.commit()
            return {"id": code, "patient_id": user["id"], "blood_bank_id": blood_bank_ref, "blood_bank_name": blood_bank_name, "blood_group": blood_group.upper(), "component_type": component_type, "units_needed": units_needed, "status": "provider_confirmation_pending", "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_blood_requests(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT display_code AS id, blood_bank_ref AS blood_bank_id, blood_bank_name, blood_group, component_type, units_needed, status, notes, response_note, is_simulated, created_at FROM pulseroute.blood_requests ORDER BY created_at DESC LIMIT 100")
            ).mappings().all()
            session.commit()
            return [{**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_blood_request(self, *, user: dict[str, Any], req_code: str, status: str, response_note: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            res = session.execute(
                text("UPDATE pulseroute.blood_requests SET status = :st, response_note = :rn, updated_at = now() WHERE display_code = :c OR id::text = :c"),
                {"c": req_code, "st": status, "rn": response_note.strip()},
            )
            if not res.rowcount:
                raise LookupError("Blood request not found or access denied.")
            session.commit()
            return {"id": req_code, "status": status, "response_note": response_note.strip()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Affordability, Schemes, Insurance & Preauth ---

    def list_cost_estimates(self) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text("SELECT id::text, procedure_label AS service_name, min_estimate_inr, max_estimate_inr, breakdown_json, disclaimer, data_source, updated_at FROM pulseroute.cost_estimates ORDER BY updated_at DESC LIMIT 100")
            ).mappings().all()
            session.commit()
            return [
                {
                    "id": r["id"],
                    "service_name": r["service_name"],
                    "base_inr": float(r["min_estimate_inr"]),
                    "additional_charges_inr": max(0.0, float(r["max_estimate_inr"] - r["min_estimate_inr"])),
                    "estimated_total_inr": float(r["max_estimate_inr"]),
                    "disclaimer": r["disclaimer"],
                    "is_simulated": r["data_source"] == "simulated",
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_schemes(self) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text("SELECT id::text, scheme_code, package_code, procedure_name AS name, indicative_limit_inr, source_reference AS official_source_url, data_source FROM pulseroute.scheme_packages ORDER BY scheme_code LIMIT 100")
            ).mappings().all()
            session.commit()
            return [
                {**dict(r), "indicative_limit_inr": float(r["indicative_limit_inr"]) if r["indicative_limit_inr"] is not None else None, "verification_status": "unverified_reference", "integration_connected": False}
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def add_insurance_policy(self, *, user: dict[str, Any], payer_name: str, policy_type: str, policy_number: str, valid_until: str | None = None) -> dict[str, Any]:
        pid = uuid7()
        enc = encrypt_field(policy_number.strip(), aad=f"insurance_policies:{pid}:policy_number_enc".encode("utf-8"))
        last4 = policy_number.strip()[-4:]
        vu = date.fromisoformat(valid_until) if valid_until else None
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            session.execute(
                text("INSERT INTO pulseroute.insurance_policies (id, patient_id, payer_name, policy_type, policy_number_enc, policy_number_last4, valid_until, verification_status) VALUES (:id, :uid, :payer, :ptype, :enc, :l4, :vu, 'unverified')"),
                {"id": pid, "uid": user["id"], "payer": payer_name.strip(), "ptype": policy_type, "enc": enc, "l4": last4, "vu": vu},
            )
            session.commit()
            return {"id": str(pid), "payer_name": payer_name.strip(), "policy_type": policy_type, "policy_number_masked": f"****{last4}", "policy_number_last4": last4, "valid_until": valid_until, "verification_status": "unverified", "eligibility_confirmed": False, "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_insurance_policies(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT id::text, payer_name, policy_type, policy_number_last4, valid_until, verification_status FROM pulseroute.insurance_policies ORDER BY created_at DESC LIMIT 50")
            ).mappings().all()
            session.commit()
            return [{"id": r["id"], "payer_name": r["payer_name"], "policy_type": r["policy_type"], "policy_number_masked": f"****{r['policy_number_last4'] or '****'}", "policy_number_last4": r["policy_number_last4"], "valid_until": r["valid_until"].isoformat() if r["valid_until"] else None, "verification_status": r["verification_status"], "eligibility_confirmed": False, "is_simulated": True} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_preauth_requests(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            rows = session.execute(
                text("SELECT id::text, policy_id::text, hospital_id::text, requested_amount_inr, status, payer_ref, created_at FROM pulseroute.preauth_requests ORDER BY created_at DESC LIMIT 50")
            ).mappings().all()
            session.commit()
            return [{**dict(r), "requested_amount_inr": float(r["requested_amount_inr"] or 0), "blocks_emergency_care": False, "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_preauth_request(self, *, user: dict[str, Any], policy_id: str, hospital_id: str, requested_amount_inr: float) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            hid = session.execute(text("SELECT id FROM pulseroute.hospitals WHERE legacy_id = :h OR id::text = :h LIMIT 1"), {"h": hospital_id}).scalar()
            if not hid:
                raise LookupError("Hospital not found.")
            pid = uuid7()
            session.execute(
                text("INSERT INTO pulseroute.preauth_requests (id, patient_id, policy_id, hospital_id, requested_amount_inr, status) VALUES (:id, :uid, :pol, :hid, :amt, 'submitted')"),
                {"id": pid, "uid": user["id"], "pol": policy_id, "hid": hid, "amt": Decimal(str(requested_amount_inr)).quantize(Decimal("0.01"))},
            )
            session.commit()
            return {"id": str(pid), "policy_id": policy_id, "requested_amount_inr": requested_amount_inr, "status": "submitted", "blocks_emergency_care": False}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_preauth_status(self, *, user: dict[str, Any], req_id: str, status: str) -> dict[str, Any]:
        db_st = {"approved_demo": "approved", "rejected_demo": "rejected"}.get(status, status)
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            res = session.execute(
                text("UPDATE pulseroute.preauth_requests SET status = :st, updated_at = now() WHERE id::text = :id"),
                {"id": req_id, "st": db_st},
            )
            if not res.rowcount:
                raise LookupError("Preauthorization request not found or access denied.")
            session.commit()
            return {"id": req_id, "status": status}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Batch 07A: Diet & Nutrition (revision 0011) ---

    def get_diet_hub(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            plans = session.execute(
                text(
                    "SELECT id::text, patient_id::text, authored_by_name AS authored_by, title, "
                    "restrictions, guidelines, hydration_target_glasses, source_type, created_at "
                    "FROM pulseroute.diet_plans ORDER BY created_at DESC LIMIT 30"
                )
            ).mappings().all()
            logs = session.execute(
                text(
                    "SELECT id::text, meal_note, water_glasses, restrictions_followed, provenance, created_at "
                    "FROM pulseroute.diet_logs ORDER BY created_at DESC LIMIT 30"
                )
            ).mappings().all()
            session.commit()
            log_list = [{**dict(l), "created_at": l["created_at"].isoformat() if l["created_at"] else None} for l in logs]
            return {
                "diet_plans": [{**dict(p), "restrictions": list(p["restrictions"] or []), "created_at": p["created_at"].isoformat() if p["created_at"] else None} for p in plans],
                "meal_logs": log_list,
                "hydration_glasses_recent": sum(int(l["water_glasses"]) for l in log_list[:10]),
                "note": "Patient-logged meals & hydration tracking. Clinician plans are explicitly labelled; no automated diet prescriptions.",
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_diet_plan(
        self,
        *,
        user: dict[str, Any],
        patient_id: str,
        title: str,
        restrictions: list[str],
        guidelines: str,
        hydration_target_glasses: int,
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            did = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.diet_plans "
                    "(id, patient_id, authored_by_name, title, restrictions, guidelines, hydration_target_glasses, source_type) "
                    "VALUES (:id, :pid, :ab, :t, :res, :gl, :ht, 'clinician_provided_simulated')"
                ),
                {
                    "id": did,
                    "pid": patient_id,
                    "ab": user.get("name", user["role"]),
                    "t": title.strip(),
                    "res": [r.strip() for r in restrictions if r.strip()],
                    "gl": guidelines.strip(),
                    "ht": int(hydration_target_glasses),
                },
            )
            session.commit()
            return {
                "id": str(did),
                "patient_id": patient_id,
                "authored_by": user.get("name", user["role"]),
                "title": title.strip(),
                "restrictions": [r.strip() for r in restrictions if r.strip()],
                "guidelines": guidelines.strip(),
                "hydration_target_glasses": int(hydration_target_glasses),
                "source_type": "clinician_provided_simulated",
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def log_diet_meal(
        self,
        *,
        user: dict[str, Any],
        meal_note: str,
        water_glasses: int,
        restrictions_followed: bool,
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(
                session,
                user_id=user["id"],
                role=user["role"],
                hospital_id=user.get("hospital_id"),
                operator_id=user.get("operator_id"),
                pharmacy_id=user.get("pharmacy_id"),
                laboratory_id=user.get("laboratory_id"),
                payer_code=user.get("payer_code"),
            )
            lid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.diet_logs (id, patient_id, meal_note, water_glasses, restrictions_followed, provenance) "
                    "VALUES (:id, :uid, :mn, :wg, :rf, 'patient_reported')"
                ),
                {"id": lid, "uid": user["id"], "mn": meal_note.strip(), "wg": int(water_glasses), "rf": bool(restrictions_followed)},
            )
            session.commit()
            return {
                "id": str(lid),
                "patient_id": user["id"],
                "meal_note": meal_note.strip(),
                "water_glasses": int(water_glasses),
                "restrictions_followed": bool(restrictions_followed),
                "provenance": "patient_reported",
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
