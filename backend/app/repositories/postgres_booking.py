"""
PostgreSQL Plan & Book repository adapter (Batch 03 — Part A1).

Targets the 5 approved tables activated by Alembic revision `0007`:
- pulseroute.ambulance_operators
- pulseroute.ambulance_tariff_rules
- pulseroute.scheduled_ambulance_bookings
- pulseroute.doctor_schedules
- pulseroute.appointment_slots
(plus existing ACTIVE-CORE `appointments`, `staff_profiles`, `hospitals`, `regions`, `notifications`).

Concurrency & security guarantees:
- Uses ONLY the lazy `pr_app_rw` pooler engine (`prepare_threshold=None`).
- Sets transaction-local `SET LOCAL search_path = pulseroute, extensions` and `set_rls_context(...)`.
- Acquires `SELECT ... FOR UPDATE` row lock on `appointment_slots` inside the booking
  transaction, combined with `uq_appointments_active_slot` and `idempotency_key` uniqueness,
  guaranteeing strictly ONE concurrent request can claim an exclusive slot.
- Never silently falls back to JSON on database failure.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.base import uuid7
from app.db.session import clear_rls_context, get_session_factory, set_rls_context

IST = timezone(timedelta(hours=5, minutes=30))
_TERMINAL_APT = {"cancelled", "no_show", "completed"}
_TERMINAL_AMB = {"cancelled", "completed"}
_PROVIDER_APT_STATUS_MAP = {
    "CONFIRMED": "confirmed",
    "CANCELLED": "cancelled",
    "COMPLETED": "completed",
    "NO_SHOW": "no_show",
}
_REV_APT_STATUS = {
    "hold_pending": "PENDING_PROVIDER_CONFIRMATION",
    "requested": "PENDING_PROVIDER_CONFIRMATION",
    "confirmed": "CONFIRMED",
    "rescheduled": "RESCHEDULED",
    "cancelled": "CANCELLED",
    "no_show": "NO_SHOW",
    "completed": "COMPLETED",
    "scheduled_demo": "SCHEDULED_DEMO",
}


def _to_utc_slot(date_str: str, time_str: str) -> tuple[datetime, datetime]:
    d = date.fromisoformat(date_str)
    hh, mm = (int(x) for x in time_str.split(":"))
    start_ist = datetime.combine(d, time(hh, mm), tzinfo=IST)
    start_utc = start_ist.astimezone(timezone.utc)
    return start_utc, start_utc + timedelta(minutes=20)


def _resolve_hosp(session, raw_id: str | None) -> tuple[str | None, str | None]:
    if not raw_id:
        return None, None
    row = session.execute(
        text("SELECT id::text, name FROM pulseroute.hospitals WHERE legacy_id = :l OR id::text = :l LIMIT 1"),
        {"l": raw_id},
    ).first()
    return (row[0], row[1]) if row else (None, None)


def _resolve_staff(session, raw_id: str, *, require_verified: bool = False) -> tuple[str | None, str | None, str | None]:
    extra = " AND s.verification_status = 'verified' AND h.is_active = true" if require_verified else ""
    row = session.execute(
        text(
            "SELECT s.id::text, s.hospital_id::text, s.full_name "
            "FROM pulseroute.staff_profiles s "
            "JOIN pulseroute.hospitals h ON h.id = s.hospital_id "
            f"WHERE (s.legacy_id = :l OR s.id::text = :l){extra} LIMIT 1"
        ),
        {"l": raw_id},
    ).first()
    return (row[0], row[1], row[2]) if row else (None, None, None)


class PostgresBookingRepository:
    """Transaction-safe PostgreSQL persistence for Plan & Book (requires revision `0007`)."""

    # --- Scheduled Ambulance Bookings ---

    def list_ambulance_bookings(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT id, display_code, patient_id, pickup_label, destination_label, "
                    "destination_hospital_id, scheduled_pickup_at, vehicle_tier, estimated_fare_inr, "
                    "fare_breakdown_json, status, cancellation_reason, is_simulated, created_at, updated_at "
                    "FROM pulseroute.scheduled_ambulance_bookings ORDER BY created_at DESC LIMIT 200"
                )
            ).mappings().all()
            session.commit()
            return [self._serialize_amb(r) for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_ambulance_booking(
        self,
        *,
        user: dict[str, Any],
        payload: dict[str, Any],
        estimate: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            if idempotency_key:
                dup = session.execute(
                    text(
                        "SELECT id, display_code, patient_id, pickup_label, destination_label, "
                        "destination_hospital_id, scheduled_pickup_at, vehicle_tier, estimated_fare_inr, "
                        "fare_breakdown_json, status, cancellation_reason, is_simulated, created_at, updated_at "
                        "FROM pulseroute.scheduled_ambulance_bookings "
                        "WHERE patient_id = :pid AND idempotency_key = :ik LIMIT 1"
                    ),
                    {"pid": user["id"], "ik": idempotency_key},
                ).mappings().first()
                if dup:
                    session.commit()
                    return self._serialize_amb(dup), True

            reg_id = session.execute(
                text("SELECT id FROM pulseroute.regions WHERE is_active = true ORDER BY code LIMIT 1")
            ).scalar()
            dest_hid, dest_hname = _resolve_hosp(session, payload.get("destination_hospital_id"))
            if payload.get("destination_hospital_id") and not dest_hid:
                raise LookupError("Selected destination hospital not found.")
            dest_label = dest_hname or payload["destination_label"]
            start_utc, end_utc = _to_utc_slot(payload["scheduled_date"], payload["scheduled_time"])

            req_eq = [
                k for k in ("wheelchair", "stretcher", "oxygen", "attendant")
                if payload.get(f"{k}_required")
            ]
            bid = uuid7()
            display_code = f"SAB-2026-{str(bid).split('-')[0][:6].upper()}"
            import json
            session.execute(
                text(
                    "INSERT INTO pulseroute.scheduled_ambulance_bookings "
                    "(id, display_code, idempotency_key, region_id, patient_id, pickup_label, pickup_location, "
                    "destination_label, destination_hospital_id, destination_location, scheduled_pickup_at, "
                    "window_end_at, vehicle_tier, required_equipment, attendant_required, estimated_fare_inr, "
                    "fare_breakdown_json, status, is_simulated) "
                    "VALUES (:id, :dc, :ik, :reg, :pid, :pl, ST_SetSRID(ST_MakePoint(:plng, :plat), 4326)::geography, "
                    ":dl, :dhid, ST_SetSRID(ST_MakePoint(:dlng, :dlat), 4326)::geography, :start_at, :end_at, "
                    ":tier, :eq, :att, :fare, CAST(:fb AS jsonb), 'requested', true)"
                ),
                {
                    "id": bid,
                    "dc": display_code,
                    "ik": idempotency_key,
                    "reg": reg_id,
                    "pid": user["id"],
                    "pl": payload["pickup_label"].strip(),
                    "plng": float(payload["pickup_lng"]),
                    "plat": float(payload["pickup_lat"]),
                    "dl": dest_label,
                    "dhid": dest_hid,
                    "dlng": float(payload["dest_lng"]),
                    "dlat": float(payload["dest_lat"]),
                    "start_at": start_utc,
                    "end_at": end_utc,
                    "tier": payload["tier_id"],
                    "eq": req_eq,
                    "att": bool(payload.get("attendant_required")),
                    "fare": Decimal(str(estimate["breakdown"]["total_estimate_inr"])).quantize(Decimal("0.01")),
                    "fb": json.dumps(estimate),
                },
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.notifications "
                    "(id, recipient_user_id, recipient_role, channel, title, message, severity, is_simulated) "
                    "VALUES (:id, :uid, 'patient', 'in_app', :t, :m, 'info', true)"
                ),
                {
                    "id": uuid7(),
                    "uid": user["id"],
                    "t": f"Scheduled Ambulance Request {display_code}",
                    "m": f"Requested for {payload['scheduled_date']} at {payload['scheduled_time']}. Pending provider confirmation (Simulated).",
                },
            )
            row = session.execute(
                text(
                    "SELECT id, display_code, patient_id, pickup_label, destination_label, "
                    "destination_hospital_id, scheduled_pickup_at, vehicle_tier, estimated_fare_inr, "
                    "fare_breakdown_json, status, cancellation_reason, is_simulated, created_at, updated_at "
                    "FROM pulseroute.scheduled_ambulance_bookings WHERE id = :id"
                ),
                {"id": bid},
            ).mappings().first()
            session.commit()
            return self._serialize_amb(row), False
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def cancel_ambulance_booking(self, *, user: dict[str, Any], display_code: str, reason: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text("SELECT id, status FROM pulseroute.scheduled_ambulance_bookings WHERE display_code = :c FOR UPDATE"),
                {"c": display_code},
            ).first()
            if not row:
                raise LookupError("Scheduled ambulance booking not found or access denied.")
            if row[1] in _TERMINAL_AMB:
                raise RuntimeError(f"Booking already {row[1]}.")
            session.execute(
                text(
                    "UPDATE pulseroute.scheduled_ambulance_bookings "
                    "SET status = 'cancelled', cancellation_reason = :r, updated_at = now() WHERE id = :id"
                ),
                {"id": row[0], "r": reason or "Cancelled by patient"},
            )
            updated = session.execute(
                text(
                    "SELECT id, display_code, patient_id, pickup_label, destination_label, "
                    "destination_hospital_id, scheduled_pickup_at, vehicle_tier, estimated_fare_inr, "
                    "fare_breakdown_json, status, cancellation_reason, is_simulated, created_at, updated_at "
                    "FROM pulseroute.scheduled_ambulance_bookings WHERE id = :id"
                ),
                {"id": row[0]},
            ).mappings().first()
            session.commit()
            return self._serialize_amb(updated)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def reschedule_ambulance_booking(
        self,
        *,
        user: dict[str, Any],
        display_code: str,
        scheduled_date: str,
        scheduled_time: str,
    ) -> dict[str, Any]:
        start_utc, end_utc = _to_utc_slot(scheduled_date, scheduled_time)
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text("SELECT id, status FROM pulseroute.scheduled_ambulance_bookings WHERE display_code = :c FOR UPDATE"),
                {"c": display_code},
            ).first()
            if not row:
                raise LookupError("Scheduled ambulance booking not found or access denied.")
            if row[1] in _TERMINAL_AMB:
                raise RuntimeError("Cannot reschedule a cancelled or completed booking.")
            session.execute(
                text(
                    "UPDATE pulseroute.scheduled_ambulance_bookings "
                    "SET scheduled_pickup_at = :st, window_end_at = :en, status = 'rescheduled', updated_at = now() "
                    "WHERE id = :id"
                ),
                {"id": row[0], "st": start_utc, "en": end_utc},
            )
            updated = session.execute(
                text(
                    "SELECT id, display_code, patient_id, pickup_label, destination_label, "
                    "destination_hospital_id, scheduled_pickup_at, vehicle_tier, estimated_fare_inr, "
                    "fare_breakdown_json, status, cancellation_reason, is_simulated, created_at, updated_at "
                    "FROM pulseroute.scheduled_ambulance_bookings WHERE id = :id"
                ),
                {"id": row[0]},
            ).mappings().first()
            session.commit()
            return self._serialize_amb(updated)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def search_doctors(
        self,
        *,
        search: str | None = None,
        speciality: str | None = None,
        hospital_id: str | None = None,
        mode: str | None = None,
        max_fee: float | None = None,
        available_only: bool = False,
    ) -> list[dict[str, Any]]:
        """Return strictly verified doctors at active hospitals with published consultation modes."""
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text(
                    "SELECT s.id, s.legacy_id, s.full_name AS name, s.speciality, "
                    "s.qualification, s.experience_years, s.languages, s.rating, "
                    "s.consultation_fee_inr, s.availability_status AS availability, "
                    "s.verification_status, s.bio, s.is_simulated, "
                    "s.hospital_id, h.legacy_id AS hosp_legacy, h.name AS hospital_name "
                    "FROM pulseroute.staff_profiles s "
                    "JOIN pulseroute.hospitals h ON h.id = s.hospital_id "
                    "WHERE s.staff_type = 'doctor' "
                    "AND s.verification_status = 'verified' "
                    "AND h.is_active = true "
                    "ORDER BY s.full_name"
                )
            ).mappings().all()
            mode_rows = session.execute(
                text(
                    "SELECT staff_id, array_agg(DISTINCT consultation_mode) AS modes "
                    "FROM pulseroute.doctor_schedules "
                    "WHERE is_active = true GROUP BY staff_id"
                )
            ).all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        mode_map = {r[0]: sorted(r[1] or []) for r in mode_rows}
        out: list[dict[str, Any]] = []
        for r in rows:
            doc_modes = mode_map.get(r["id"], [])
            fee_num = float(r["consultation_fee_inr"]) if r["consultation_fee_inr"] is not None else 0.0
            hid_out = r["hosp_legacy"] or str(r["hospital_id"])
            item = {
                "id": r["legacy_id"] or str(r["id"]),
                "name": r["name"],
                "speciality": r["speciality"] or "",
                "qualification": r["qualification"],
                "experience_years": r["experience_years"],
                "languages": list(r["languages"] or []),
                "rating": float(r["rating"]) if r["rating"] is not None else None,
                "consultation_fee": f"₹{fee_num:,.0f}" if r["consultation_fee_inr"] is not None else None,
                "consultation_fee_num": fee_num,
                "availability": r["availability"] or "",
                "verification_status": r["verification_status"],
                "hospital_id": hid_out,
                "hospital_name": r["hospital_name"],
                "bio": r["bio"],
                "modes": doc_modes,
                "video_provider_connected": False,
                "video_status": "not_connected",
                "is_simulated": bool(r["is_simulated"]),
                "schedule_is_simulated": bool(r["is_simulated"]),
            }
            if search:
                q = search.strip().lower()
                if q not in item["name"].lower() and q not in item["speciality"].lower() and q not in item["hospital_name"].lower():
                    continue
            if speciality and speciality.lower() not in item["speciality"].lower():
                continue
            if hospital_id and hid_out != hospital_id and str(r["hospital_id"]) != hospital_id:
                continue
            if mode and mode not in doc_modes:
                continue
            if max_fee is not None and fee_num > max_fee:
                continue
            if available_only and ("off" in item["availability"].lower() or "pending" in item["availability"].lower()):
                continue
            out.append(item)
        return out

    # --- Transaction-Safe Appointment Slot Locking ---

    def book_appointment_atomic(
        self,
        *,
        user: dict[str, Any],
        doctor_id: str,
        consultation_mode: str,
        scheduled_date: str,
        slot_time: str,
        reason: str,
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """
        Transaction-safe slot reservation using `SELECT ... FOR UPDATE` on `appointment_slots`
        plus `uq_appointments_active_slot` and `uq_appointments_patient_idempotency`.
        """
        start_utc, end_utc = _to_utc_slot(scheduled_date, slot_time)
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            if idempotency_key:
                dup = session.execute(
                    text(
                        "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                        "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                        "FROM pulseroute.appointments a "
                        "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                        "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                        "WHERE a.patient_id = :pid AND a.idempotency_key = :ik LIMIT 1"
                    ),
                    {"pid": user["id"], "ik": idempotency_key},
                ).mappings().first()
                if dup:
                    session.commit()
                    return self._serialize_apt(dup), True

            staff_uuid, hosp_uuid, doc_name = _resolve_staff(session, doctor_id, require_verified=True)
            if not staff_uuid or not hosp_uuid:
                raise LookupError("Verified doctor at an active hospital not found.")

            # Serialize concurrent requests by the same patient for the same timestamp
            # even when they target different doctors/slots (paired with uq_appointments_active_patient_time).
            lock_key = f"pr:apt:patient:{user['id']}:{start_utc.isoformat()}"
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lk, 0))"),
                {"lk": lock_key},
            )

            # Prevent overlapping active appointment for the same patient at the same time
            overlap = session.execute(
                text(
                    "SELECT 1 FROM pulseroute.appointments "
                    "WHERE patient_id = :pid AND scheduled_at = :st "
                    "AND status NOT IN ('cancelled', 'no_show', 'completed') LIMIT 1"
                ),
                {"pid": user["id"], "st": start_utc},
            ).first()
            if overlap:
                raise RuntimeError("You already have another active appointment at this date and time.")

            # Lock existing slot row and reject deactivated schedules
            slot = session.execute(
                text(
                    "SELECT s.id, s.slot_status, s.held_by_user_id, "
                    "COALESCE(ds.is_active, true) AS schedule_active "
                    "FROM pulseroute.appointment_slots s "
                    "LEFT JOIN pulseroute.doctor_schedules ds ON ds.id = s.schedule_id "
                    "WHERE s.staff_id = :sid AND s.slot_start_at = :st AND s.consultation_mode = :m "
                    "FOR UPDATE OF s"
                ),
                {"sid": staff_uuid, "st": start_utc, "m": consultation_mode},
            ).first()
            if not slot:
                raise LookupError("No published availability slot exists for this date, time, and consultation mode.")
            if not slot[3]:
                raise RuntimeError("This doctor's schedule for the selected slot is no longer active.")
            if slot[1] != "available":
                raise RuntimeError("This slot is already booked or blocked. Please choose another time.")

            session.execute(
                text(
                    "UPDATE pulseroute.appointment_slots "
                    "SET slot_status = 'booked', held_by_user_id = :uid, version = version + 1 "
                    "WHERE id = :id"
                ),
                {"id": slot[0], "uid": user["id"]},
            )
            aid = uuid7()
            legacy_code = f"APT-2026-{str(aid).split('-')[0][:6].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.appointments "
                    "(id, legacy_id, idempotency_key, slot_id, patient_id, staff_id, hospital_id, "
                    "scheduled_at, display_time_legacy, mode, status, notes, is_simulated) "
                    "VALUES (:id, :lid, :ik, :slot, :pid, :sid, :hid, :st, :dtl, :mode, 'requested', :notes, false)"
                ),
                {
                    "id": aid,
                    "lid": legacy_code,
                    "ik": idempotency_key,
                    "slot": slot[0],
                    "pid": user["id"],
                    "sid": staff_uuid,
                    "hid": hosp_uuid,
                    "st": start_utc,
                    "dtl": f"{scheduled_date} {slot_time}",
                    "mode": consultation_mode,
                    "notes": reason.strip(),
                },
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.notifications "
                    "(id, recipient_user_id, recipient_role, channel, title, message, severity, is_simulated) "
                    "VALUES (:id, :uid, 'patient', 'in_app', :t, :m, 'info', false)"
                ),
                {
                    "id": uuid7(),
                    "uid": user["id"],
                    "t": f"Appointment Requested: {legacy_code}",
                    "m": f"{doc_name} on {scheduled_date} at {slot_time} ({consultation_mode}). Pending provider confirmation.",
                },
            )
            row = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "WHERE a.id = :id"
                ),
                {"id": aid},
            ).mappings().first()
            session.commit()
            return self._serialize_apt(row), False
        except IntegrityError as exc:
            session.rollback()
            raise RuntimeError("This slot is already booked or overlaps with another active appointment.") from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_doctor_slots(self, *, doctor_id: str, date_str: str, mode: str) -> list[dict[str, Any]]:
        d = date.fromisoformat(date_str)
        day_start = datetime.combine(d, time(0, 0), tzinfo=IST).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            staff_uuid, _, _ = _resolve_staff(session, doctor_id, require_verified=True)
            if not staff_uuid:
                return []
            now_utc = datetime.now(timezone.utc)
            rows = session.execute(
                text(
                    "SELECT s.slot_start_at, s.slot_status FROM pulseroute.appointment_slots s "
                    "LEFT JOIN pulseroute.doctor_schedules ds ON ds.id = s.schedule_id "
                    "WHERE s.staff_id = :sid AND s.consultation_mode = :m "
                    "AND (s.schedule_id IS NULL OR ds.is_active = true) "
                    "AND s.slot_start_at >= :s AND s.slot_start_at < :e "
                    "AND s.slot_start_at > :now_utc ORDER BY s.slot_start_at"
                ),
                {"sid": staff_uuid, "m": mode, "s": day_start, "e": day_end, "now_utc": now_utc},
            ).all()
            session.commit()
            return [
                {
                    "time": r[0].astimezone(IST).strftime("%H:%M"),
                    "available": r[1] == "available",
                    "mode": mode,
                    "video_provider_connected": False if mode == "video" else None,
                    "video_status": "not_connected" if mode == "video" else None,
                    "is_simulated": False,
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_my_bookings(self, *, user: dict[str, Any]) -> dict[str, Any]:
        ambs = self.list_ambulance_bookings(user=user)
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            apt_rows = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "ORDER BY a.created_at DESC LIMIT 200"
                )
            ).mappings().all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        apts = [self._serialize_apt(r) for r in apt_rows]
        combined = ambs + apts
        return {
            "bookings": combined,
            "upcoming": [b for b in combined if str(b.get("status", "")).upper() in {"CONFIRMED", "SCHEDULED_DEMO"}],
            "pending": [b for b in combined if "PENDING" in str(b.get("status", "")).upper() or "REQUESTED" in str(b.get("status", "")).upper()],
            "completed": [b for b in combined if str(b.get("status", "")).upper() == "COMPLETED"],
            "cancelled": [b for b in combined if str(b.get("status", "")).upper() in {"CANCELLED", "NO_SHOW"}],
            "is_simulated": any(bool(b.get("is_simulated")) for b in combined),
        }

    def reschedule_appointment_atomic(
        self,
        *,
        user: dict[str, Any],
        apt_code: str,
        scheduled_date: str,
        slot_time: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """
        Transaction-safe appointment rescheduling:
        - Locks current appointment row FOR UPDATE & validates ownership/non-terminal state.
        - Locks the target new slot row FOR UPDATE (rejects booked/blocked/missing slots).
        - Prevents overlapping active appointments for the same patient at the new timestamp.
        - Reserves new slot atomically and releases old slot only after successful update.
        - Appends reschedule audit trail into `appointments.notes` and emits notification.
        - Rolls back atomically on any failure.
        """
        start_utc, _ = _to_utc_slot(scheduled_date, slot_time)
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            apt = session.execute(
                text(
                    "SELECT id, patient_id, staff_id, hospital_id, slot_id, mode, status, "
                    "display_time_legacy, notes FROM pulseroute.appointments "
                    "WHERE legacy_id = :c OR id::text = :c FOR UPDATE"
                ),
                {"c": apt_code},
            ).mappings().first()
            if not apt:
                raise LookupError("Appointment not found or access denied.")
            if user["role"] != "platform_admin" and str(apt["patient_id"]) != str(user["id"]):
                raise PermissionError("Not authorized to reschedule this appointment.")
            if apt["status"] in _TERMINAL_APT:
                raise RuntimeError("Cannot reschedule a cancelled, completed, or no-show appointment.")

            # Serialize concurrent requests by the same patient for the target timestamp
            lock_key = f"pr:apt:patient:{apt['patient_id']}:{start_utc.isoformat()}"
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lk, 0))"),
                {"lk": lock_key},
            )

            # Prevent overlapping active appointment for the same patient at target time
            overlap = session.execute(
                text(
                    "SELECT 1 FROM pulseroute.appointments "
                    "WHERE patient_id = :pid AND id <> :aid AND scheduled_at = :st "
                    "AND status NOT IN ('cancelled', 'no_show', 'completed') LIMIT 1"
                ),
                {"pid": apt["patient_id"], "aid": apt["id"], "st": start_utc},
            ).first()
            if overlap:
                raise RuntimeError("You already have another active appointment at this time.")

            # Lock target new slot row and verify its schedule is still active
            new_slot = session.execute(
                text(
                    "SELECT s.id, s.slot_status, COALESCE(ds.is_active, true) AS schedule_active "
                    "FROM pulseroute.appointment_slots s "
                    "LEFT JOIN pulseroute.doctor_schedules ds ON ds.id = s.schedule_id "
                    "WHERE s.staff_id = :sid AND s.slot_start_at = :st AND s.consultation_mode = :m "
                    "FOR UPDATE OF s"
                ),
                {"sid": apt["staff_id"], "st": start_utc, "m": apt["mode"]},
            ).first()
            if not new_slot:
                raise LookupError("Selected time slot is not available in this doctor's schedule.")
            if not new_slot[2]:
                raise RuntimeError("This doctor's schedule for the selected slot is no longer active.")
            if apt["slot_id"] and str(new_slot[0]) == str(apt["slot_id"]):
                raise RuntimeError("Appointment is already scheduled for that slot.")
            if new_slot[1] != "available":
                raise RuntimeError("Selected new slot is already booked or blocked.")

            old_slot_id = apt["slot_id"]
            if old_slot_id:
                session.execute(
                    text("SELECT id FROM pulseroute.appointment_slots WHERE id = :id FOR UPDATE"),
                    {"id": old_slot_id},
                )

            # Reserve new slot first
            session.execute(
                text(
                    "UPDATE pulseroute.appointment_slots "
                    "SET slot_status = 'booked', held_by_user_id = :pid, version = version + 1 "
                    "WHERE id = :sid"
                ),
                {"sid": new_slot[0], "pid": apt["patient_id"]},
            )
            # Update appointment atomically
            prev_label = apt["display_time_legacy"] or "previous slot"
            trail = f"[Rescheduled from {prev_label} to {scheduled_date} {slot_time}]"
            if reason.strip():
                trail = f"{trail} {reason.strip()}"
            merged_notes = f"{(apt['notes'] or '').strip()}\n{trail}".strip()
            session.execute(
                text(
                    "UPDATE pulseroute.appointments "
                    "SET slot_id = :new_slot, scheduled_at = :st, display_time_legacy = :dtl, "
                    "status = 'rescheduled', notes = :notes, updated_at = now() "
                    "WHERE id = :id"
                ),
                {
                    "id": apt["id"],
                    "new_slot": new_slot[0],
                    "st": start_utc,
                    "dtl": f"{scheduled_date} {slot_time}",
                    "notes": merged_notes,
                },
            )
            # Release old slot ONLY after new slot reservation and appointment update succeed
            if old_slot_id:
                session.execute(
                    text(
                        "UPDATE pulseroute.appointment_slots "
                        "SET slot_status = 'available', held_by_user_id = NULL, version = version + 1 "
                        "WHERE id = :oid"
                    ),
                    {"oid": old_slot_id},
                )
            session.execute(
                text(
                    "INSERT INTO pulseroute.notifications "
                    "(id, recipient_user_id, recipient_role, channel, title, message, severity, is_simulated) "
                    "VALUES (:id, :uid, 'patient', 'in_app', :t, :m, 'info', true)"
                ),
                {
                    "id": uuid7(),
                    "uid": apt["patient_id"],
                    "t": f"Appointment Rescheduled: {apt_code}",
                    "m": f"Moved to {scheduled_date} at {slot_time}. Previous slot released (Simulated).",
                },
            )
            updated = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "WHERE a.id = :id"
                ),
                {"id": apt["id"]},
            ).mappings().first()
            session.commit()
            return self._serialize_apt(updated)
        except IntegrityError as exc:
            session.rollback()
            raise RuntimeError("Selected slot is already booked or overlaps with another active appointment.") from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def cancel_appointment_atomic(
        self,
        *,
        user: dict[str, Any],
        apt_code: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """Cancel an appointment and release its reserved slot atomically."""
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            apt = session.execute(
                text(
                    "SELECT id, patient_id, slot_id, status, notes FROM pulseroute.appointments "
                    "WHERE legacy_id = :c OR id::text = :c FOR UPDATE"
                ),
                {"c": apt_code},
            ).mappings().first()
            if not apt:
                raise LookupError("Appointment not found or access denied.")
            if apt["status"] in _TERMINAL_APT:
                raise RuntimeError("Appointment is already finalized.")
            trail = f"[Cancelled by {user['role']}] {reason.strip()}".strip()
            session.execute(
                text(
                    "UPDATE pulseroute.appointments "
                    "SET status = 'cancelled', notes = :notes, updated_at = now() WHERE id = :id"
                ),
                {"id": apt["id"], "notes": f"{(apt['notes'] or '').strip()}\n{trail}".strip()},
            )
            if apt["slot_id"]:
                session.execute(
                    text(
                        "UPDATE pulseroute.appointment_slots "
                        "SET slot_status = 'available', held_by_user_id = NULL, version = version + 1 "
                        "WHERE id = :sid"
                    ),
                    {"sid": apt["slot_id"]},
                )
            updated = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "WHERE a.id = :id"
                ),
                {"id": apt["id"]},
            ).mappings().first()
            session.commit()
            return self._serialize_apt(updated)
        except IntegrityError as exc:
            session.rollback()
            raise RuntimeError("Selected slot is already booked or overlaps with another active appointment.") from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_doctor_availability(
        self,
        *,
        user: dict[str, Any],
        doctor_id: str,
        slots: list[str],
        modes: list[str],
        publish_days: int = 7,
    ) -> dict[str, Any]:
        """Publish doctor schedule rules and materialize available appointment_slots rows (ON CONFLICT DO NOTHING)."""
        valid_slots = sorted({s.strip() for s in slots if len(s.strip()) == 5 and ":" in s})
        valid_modes = [m for m in modes if m in ("in_person", "video")] or ["in_person"]
        if not valid_slots:
            raise ValueError("Provide at least one valid HH:MM time slot.")
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            staff_uuid, hosp_uuid, _ = _resolve_staff(session, doctor_id)
            if not staff_uuid or not hosp_uuid:
                raise LookupError("Doctor not found.")
            if user["role"] == "hospital_admin" and str(user.get("hospital_id")) != str(hosp_uuid):
                raise PermissionError("Not authorized to manage this hospital's doctor schedule.")

            first_hh, first_mm = (int(x) for x in valid_slots[0].split(":"))
            last_hh, last_mm = (int(x) for x in valid_slots[-1].split(":"))
            start_t = time(first_hh, first_mm)
            end_t = (datetime.combine(date.today(), time(last_hh, last_mm)) + timedelta(minutes=20)).time()

            # Deactivate previous schedules instead of deleting (preserves FK on booked appointment_slots!)
            session.execute(
                text("UPDATE pulseroute.doctor_schedules SET is_active = false WHERE staff_id = :sid"),
                {"sid": staff_uuid},
            )
            created_sched_ids: dict[str, Any] = {}
            for m in valid_modes:
                for dow in range(7):
                    sch_id = uuid7()
                    session.execute(
                        text(
                            "INSERT INTO pulseroute.doctor_schedules "
                            "(id, staff_id, hospital_id, day_of_week, start_time, end_time, "
                            "slot_duration_mins, consultation_mode, is_active) "
                            "VALUES (:id, :sid, :hid, :dow, :st, :en, 20, :m, true)"
                        ),
                        {
                            "id": sch_id,
                            "sid": staff_uuid,
                            "hid": hosp_uuid,
                            "dow": dow,
                            "st": start_t,
                            "en": end_t,
                            "m": m,
                        },
                    )
                    created_sched_ids[(m, dow)] = sch_id

            # Materialize upcoming slots without overwriting already booked slots
            today = datetime.now(IST).date()
            published_count = 0
            for offset in range(1, max(1, min(publish_days, 30)) + 1):
                target_date = today + timedelta(days=offset)
                dow = target_date.weekday()
                for m in valid_modes:
                    for hhmm in valid_slots:
                        st_utc, en_utc = _to_utc_slot(target_date.isoformat(), hhmm)
                        res = session.execute(
                            text(
                                "INSERT INTO pulseroute.appointment_slots "
                                "(id, schedule_id, staff_id, hospital_id, slot_start_at, slot_end_at, "
                                "consultation_mode, slot_status, version) "
                                "VALUES (:id, :sch, :sid, :hid, :st, :en, :m, 'available', 1) "
                                "ON CONFLICT DO NOTHING"
                            ),
                            {
                                "id": uuid7(),
                                "sch": created_sched_ids[(m, dow)],
                                "sid": staff_uuid,
                                "hid": hosp_uuid,
                                "st": st_utc,
                                "en": en_utc,
                                "m": m,
                            },
                        )
                        published_count += res.rowcount or 0
            session.commit()
            return {
                "slots": valid_slots,
                "modes": valid_modes,
                "published_slots_count": published_count,
                "is_simulated": False,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def provider_update_appointment_status(self, *, user: dict[str, Any], apt_code: str, status_label: str) -> dict[str, Any]:
        db_status = _PROVIDER_APT_STATUS_MAP.get(status_label)
        if not db_status:
            raise ValueError(f"Invalid status: {status_label}")
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id, patient_id, hospital_id, slot_id, status, display_time_legacy, notes "
                    "FROM pulseroute.appointments WHERE legacy_id = :c OR id::text = :c FOR UPDATE"
                ),
                {"c": apt_code},
            ).mappings().first()
            if not row:
                raise LookupError("Appointment not found or access denied.")
            if row["status"] in _TERMINAL_APT:
                raise RuntimeError(f"Appointment is already finalized ({row['status']}).")
            trail = f"[Provider ({user['role']}) marked {status_label}]"
            merged_notes = f"{(row['notes'] or '').strip()}\n{trail}".strip()
            session.execute(
                text("UPDATE pulseroute.appointments SET status = :st, notes = :notes, updated_at = now() WHERE id = :id"),
                {"id": row["id"], "st": db_status, "notes": merged_notes},
            )
            if db_status in ("cancelled", "no_show") and row["slot_id"]:
                session.execute(
                    text("UPDATE pulseroute.appointment_slots SET slot_status = 'available', held_by_user_id = NULL, version = version + 1 WHERE id = :sid"),
                    {"sid": row["slot_id"]},
                )
            # Emit patient notification: scoped RPC for assigned doctor, direct insert for hospital_admin/platform_admin
            notif_title = f"Appointment {apt_code}: {status_label.title()}"
            notif_msg = f"Status updated for {row['display_time_legacy'] or 'your appointment'}."
            notif_sev = "success" if db_status == "confirmed" else "info"
            if user["role"] == "doctor":
                session.execute(
                    text("SELECT pulseroute.notify_patient_for_assigned_appointment(:aid, :t, :m, :sev)"),
                    {"aid": row["id"], "t": notif_title, "m": notif_msg, "sev": notif_sev},
                )
            elif user["role"] == "platform_admin" or (user["role"] == "hospital_admin" and user.get("hospital_id")):
                session.execute(
                    text(
                        "INSERT INTO pulseroute.notifications "
                        "(id, recipient_user_id, recipient_role, hospital_id, channel, title, message, severity, is_simulated) "
                        "VALUES (:id, :uid, 'patient', :hid, 'in_app', :t, :m, :sev, false)"
                    ),
                    {
                        "id": uuid7(),
                        "uid": row["patient_id"],
                        "hid": user.get("hospital_id") or row["hospital_id"],
                        "t": notif_title,
                        "m": notif_msg,
                        "sev": notif_sev,
                    },
                )
            updated = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.scheduled_at, a.display_time_legacy, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "WHERE a.id = :id"
                ),
                {"id": row["id"]},
            ).mappings().first()
            session.commit()
            return self._serialize_apt(updated)
        except IntegrityError as exc:
            session.rollback()
            raise RuntimeError("Selected slot is already booked or overlaps with another active appointment.") from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @staticmethod
    def _serialize_amb(r: Any) -> dict[str, Any]:
        pickup_dt = r["scheduled_pickup_at"]
        ist_dt = pickup_dt.astimezone(IST) if pickup_dt else None
        est = r["fare_breakdown_json"] or {"breakdown": {"total_estimate_inr": float(r["estimated_fare_inr"] or 0)}, "estimate_only": True, "is_simulated": True}
        return {
            "id": r["display_code"],
            "booking_type": "ambulance",
            "patient_id": str(r["patient_id"]),
            "pickup_label": r["pickup_label"],
            "destination_label": r["destination_label"],
            "destination_hospital_id": str(r["destination_hospital_id"]) if r["destination_hospital_id"] else None,
            "scheduled_date": ist_dt.strftime("%Y-%m-%d") if ist_dt else None,
            "scheduled_time": ist_dt.strftime("%H:%M") if ist_dt else None,
            "tier_id": r["vehicle_tier"],
            "tier_label": str(r["vehicle_tier"]).replace("_", " ").title(),
            "estimate": est,
            "status": str(r["status"]).upper() if r["status"] != "requested" else "PENDING_PROVIDER_CONFIRMATION",
            "cancellation_reason": r["cancellation_reason"],
            "is_simulated": r["is_simulated"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }

    @staticmethod
    def _serialize_apt(r: Any) -> dict[str, Any]:
        is_video = r["mode"] == "video"
        return {
            "id": r["id"],
            "booking_type": "appointment",
            "patient_id": str(r["patient_id"]),
            "doctor_name": r["doctor_name"],
            "speciality": r["speciality"],
            "hospital_name": r["hospital_name"],
            "date_time": r["display_time_legacy"] or (r["scheduled_at"].astimezone(IST).strftime("%Y-%m-%d %H:%M") if r["scheduled_at"] else None),
            "mode": r["mode"],
            "video_provider_connected": False if is_video else None,
            "video_status": "not_connected" if is_video else None,
            "status": _REV_APT_STATUS.get(r["status"], str(r["status"]).upper()),
            "notes": r["notes"],
            "is_simulated": r["is_simulated"],
        }
