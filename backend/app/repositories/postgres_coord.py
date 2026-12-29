"""
PostgreSQL Emergency Coordination Repository (Batch 04 — Part A2).

Implements transaction-safe SQL persistence for `/api/coord/*` matching the exact
columns and CHECK constraints of `pulseroute` ACTIVE-CORE tables (`hospitals`,
`hospital_capacity_snapshots`, `emergency_requests`, `emergency_status_events`,
`ambulance_units`, `ambulance_dispatches`, `notifications`).

Guarantees:
- Zero silent fallback to JSON when STORAGE_BACKEND=postgres.
- Row-level locking (`SELECT ... FOR UPDATE`) on `ambulance_units` prevents
  concurrent double-assignment of the same unit.
- Append-only inserts into `hospital_capacity_snapshots` and `emergency_status_events`.
- Operational Control Centre omits private clinical PHI.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import clear_rls_context, get_session_factory, set_rls_context

# Match exact JSON state machine in coordination.py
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

# Maps UI/API dispatch labels to exact `AMBULANCE_DISPATCH_STATUSES` CHECK values in `ambulance.py`
_LABEL_TO_DB_STATUS = {
    "Request submitted": "request_submitted",
    "Awaiting ambulance confirmation": "awaiting_confirmation",
    "Ambulance assigned": "assigned",
    "Ambulance on the way": "en_route",
    "Arrived at pickup": "en_route",
    "Patient picked up": "picked_up",
    "Arrived at hospital": "arrived",
    "Handover completed": "arrived",
    "Cancelled": "cancelled",
}
_DB_TO_LABEL_STATUS = {
    "request_submitted": "Request submitted",
    "awaiting_confirmation": "Awaiting ambulance confirmation",
    "assigned": "Ambulance assigned",
    "en_route": "Ambulance on the way",
    "picked_up": "Patient picked up",
    "arrived": "Arrived at hospital",
    "cancelled": "Cancelled",
}


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _readiness_from_row(r: Any) -> dict[str, Any]:
    updated = r["last_capacity_updated_at"] or r["updated_at"]
    is_stale = True
    age_mins = None
    if updated:
        age_mins = max(0, int((datetime.now(timezone.utc) - updated).total_seconds() // 60))
        is_stale = age_mins > 120
    er_av = r["er_available"]
    beds_av = r["available_beds"]
    icu_av = r["icu_available"]
    is_sim = bool(r["data_source"] == "simulated") if "data_source" in r else True
    if er_av is None or beds_av is None:
        state, label = "unknown", "Status Unknown"
    elif int(er_av) == 0 and int(beds_av) == 0:
        state, label = "at_capacity", "At Capacity"
    elif int(er_av) <= 2 or (icu_av is not None and int(icu_av) <= 1):
        state, label = "limited", "Limited Availability"
    else:
        state, label = "available", "Available (Simulated)" if is_sim else "Available"
    return {
        "state": state,
        "label": label,
        "is_stale": is_stale,
        "age_mins": age_mins,
        "last_updated_at": updated.isoformat() if updated else None,
        "is_simulated": is_sim,
    }


def _resolve_hosp_id(session, raw_id: str) -> str | None:
    return session.execute(
        text("SELECT id::text FROM pulseroute.hospitals WHERE legacy_id = :l OR id::text = :l LIMIT 1"),
        {"l": raw_id},
    ).scalar()


class PostgresCoordinationRepository:
    """Strict PostgreSQL adapter for emergency coordination, readiness & fleet ops."""

    def get_hospital_readiness(self, *, hospital_id: str) -> dict[str, Any] | None:
        session = get_session_factory()()
        try:
            clear_rls_context(session)
            row = session.execute(
                text(
                    "SELECT id::text, COALESCE(legacy_id, id::text) AS public_id, name, district, "
                    "total_beds, available_beds, icu_total, icu_available, er_capacity, er_available, "
                    "ventilators_available, doctors_on_duty, data_source, "
                    "last_capacity_updated_at, updated_at "
                    "FROM pulseroute.hospitals WHERE legacy_id = :l OR id::text = :l LIMIT 1"
                ),
                {"l": hospital_id},
            ).mappings().first()
            session.commit()
            if not row:
                return None
            is_sim = row["data_source"] == "simulated"
            return {
                "hospital": {
                    "id": row["public_id"],
                    "name": row["name"],
                    "district": row["district"],
                    "total_beds": row["total_beds"],
                    "available_beds": row["available_beds"],
                    "icu_total": row["icu_total"],
                    "icu_available": row["icu_available"],
                    "er_capacity": row["er_capacity"],
                    "er_available": row["er_available"],
                    "is_simulated": is_sim,
                },
                "readiness": _readiness_from_row(row),
                "is_simulated": is_sim,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_capacity_history(self, *, user: dict[str, Any], hospital_id: str) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            hid = _resolve_hosp_id(session, hospital_id)
            if not hid:
                return []
            rows = session.execute(
                text(
                    "SELECT id::text, hospital_id::text, available_beds, total_beds, icu_available, icu_total, "
                    "er_available, er_capacity, ventilators_available, doctors_on_duty, recorded_by::text, "
                    "data_source, recorded_at FROM pulseroute.hospital_capacity_snapshots "
                    "WHERE hospital_id = :hid ORDER BY recorded_at DESC LIMIT 50"
                ),
                {"hid": hid},
            ).mappings().all()
            session.commit()
            return [
                {
                    "id": r["id"],
                    "hospital_id": hospital_id,
                    "available_beds": r["available_beds"],
                    "total_beds": r["total_beds"],
                    "icu_available": r["icu_available"],
                    "icu_total": r["icu_total"],
                    "er_available": r["er_available"],
                    "er_capacity": r["er_capacity"],
                    "ventilators_available": r["ventilators_available"],
                    "doctors_on_duty": r["doctors_on_duty"],
                    "recorded_by": r["recorded_by"],
                    "recorded_at": r["recorded_at"].isoformat() if r["recorded_at"] else None,
                    "is_simulated": bool(r["data_source"] == "simulated"),
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_hospital_readiness(
        self, *, user: dict[str, Any], hospital_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id, COALESCE(legacy_id, id::text) AS public_id, name, district, "
                    "total_beds, available_beds, icu_total, icu_available, er_capacity, er_available, "
                    "ventilators_available, doctors_on_duty, data_source "
                    "FROM pulseroute.hospitals WHERE legacy_id = :l OR id::text = :l FOR UPDATE"
                ),
                {"l": hospital_id},
            ).mappings().first()
            if not row:
                raise LookupError("Hospital not found.")
            if user["role"] == "hospital_admin" and str(user.get("hospital_id")) != str(row["id"]):
                raise PermissionError("You may only update your assigned hospital.")
            merged = {k: updates.get(k, row[k]) for k in (
                "total_beds", "available_beds", "icu_total", "icu_available",
                "er_capacity", "er_available", "ventilators_available", "doctors_on_duty",
            )}
            for av, tot in (("available_beds", "total_beds"), ("icu_available", "icu_total"), ("er_available", "er_capacity")):
                if int(merged[av] or 0) > int(merged[tot] or 0):
                    raise ValueError(f"{av} cannot exceed {tot}.")
            session.execute(
                text(
                    "UPDATE pulseroute.hospitals SET "
                    "total_beds = :total_beds, available_beds = :available_beds, "
                    "icu_total = :icu_total, icu_available = :icu_available, "
                    "er_capacity = :er_capacity, er_available = :er_available, "
                    "ventilators_available = :ventilators_available, doctors_on_duty = :doctors_on_duty, "
                    "last_capacity_updated_at = now(), updated_by = :by, updated_at = now() WHERE id = :id"
                ),
                {**merged, "by": user["id"], "id": row["id"]},
            )
            snap_id = uuid7()
            src = row["data_source"] if row["data_source"] in ("live_hmis", "verified_manual", "partner_api", "test", "simulated") else "simulated"
            session.execute(
                text(
                    "INSERT INTO pulseroute.hospital_capacity_snapshots "
                    "(id, hospital_id, total_beds, available_beds, icu_total, icu_available, "
                    "er_capacity, er_available, ventilators_available, doctors_on_duty, "
                    "recorded_by, data_source) "
                    "VALUES (:id, :hid, :total_beds, :available_beds, :icu_total, :icu_available, "
                    ":er_capacity, :er_available, :ventilators_available, :doctors_on_duty, "
                    ":by, :src)"
                ),
                {"id": snap_id, "hid": row["id"], **merged, "by": user["id"], "src": src},
            )
            fresh = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS public_id, name, district, "
                    "total_beds, available_beds, icu_total, icu_available, er_capacity, er_available, "
                    "ventilators_available, doctors_on_duty, data_source, last_capacity_updated_at, updated_at "
                    "FROM pulseroute.hospitals WHERE id = :id"
                ),
                {"id": row["id"]},
            ).mappings().first()
            session.commit()
            return {
                "hospital": dict(fresh),
                "readiness": _readiness_from_row(fresh),
                "snapshot": {
                    "id": str(snap_id),
                    "hospital_id": hospital_id,
                    **merged,
                    "is_simulated": bool(fresh["data_source"] == "simulated"),
                },
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_ambulance_units(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT id::text, unit_code, vehicle_tier, vehicle_type_label, equipment_flags, "
                    "operational_status, data_source, last_ping_at "
                    "FROM pulseroute.ambulance_units ORDER BY unit_code LIMIT 100"
                )
            ).mappings().all()
            session.commit()
            return [
                {
                    "unit_id": r["id"],
                    "unit_code": r["unit_code"],
                    "vehicle_tier": r["vehicle_tier"],
                    "vehicle_type": r["vehicle_type_label"],
                    "equipment": list(r["equipment_flags"] or []),
                    "operational_status": r["operational_status"],
                    "assigned_request_id": None,
                    "is_simulated": bool(r["data_source"] == "simulated"),
                    "last_location_at": r["last_ping_at"].isoformat() if r["last_ping_at"] else None,
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def assign_unit_to_request(
        self, *, user: dict[str, Any], unit_id: str, request_code: str, note: str
    ) -> dict[str, Any]:
        """Atomic unit assignment using FOR UPDATE lock to prevent double assignment."""
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            unit = session.execute(
                text(
                    "SELECT id, unit_code, vehicle_type_label, operational_status "
                    "FROM pulseroute.ambulance_units WHERE id::text = :u OR unit_code = :u FOR UPDATE"
                ),
                {"u": unit_id},
            ).mappings().first()
            if not unit:
                raise LookupError("Ambulance unit not found.")
            if unit["operational_status"] != "available":
                raise RuntimeError(f"Unit {unit['unit_code']} is already assigned or unavailable.")

            req = session.execute(
                text(
                    "SELECT id, patient_id, selected_hospital_id, location_label, status, pickup_location "
                    "FROM pulseroute.emergency_requests WHERE display_code = :c OR id::text = :c FOR UPDATE"
                ),
                {"c": request_code},
            ).mappings().first()
            if not req:
                raise LookupError("Emergency request not found.")
            if user["role"] == "hospital_admin" and str(req["selected_hospital_id"]) != str(user.get("hospital_id")):
                raise PermissionError("Cannot assign an ambulance to another hospital's request.")

            session.execute(
                text("UPDATE pulseroute.ambulance_units SET operational_status = 'assigned', last_ping_at = now() WHERE id = :id"),
                {"id": unit["id"]},
            )
            amb_id = uuid7()
            disp_code = f"AMB-SIM-{str(amb_id).split('-')[0][:6].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.ambulance_dispatches "
                    "(id, legacy_id, emergency_request_id, ambulance_unit_id, patient_id, "
                    "destination_hospital_id, pickup_label, pickup_location, status, is_simulated) "
                    "VALUES (:id, :dc, :rid, :uid, :pid, :hid, :pl, :loc, 'assigned', true)"
                ),
                {
                    "id": amb_id,
                    "dc": disp_code,
                    "rid": req["id"],
                    "uid": unit["id"],
                    "pid": req["patient_id"],
                    "hid": req["selected_hospital_id"],
                    "pl": req["location_label"] or "Hyderabad",
                    "loc": req["pickup_location"],
                },
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.emergency_status_events "
                    "(id, emergency_request_id, from_status, to_status, actor_id, reason) "
                    "VALUES (:id, :rid, :from_st, :to_st, :aid, :reason)"
                ),
                {
                    "id": uuid7(),
                    "rid": req["id"],
                    "from_st": req["status"],
                    "to_st": req["status"],
                    "aid": user["id"],
                    "reason": note.strip() or f"Simulated unit {unit['unit_code']} assigned ({disp_code})",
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
                    "uid": req["patient_id"],
                    "t": f"Simulated Unit Assigned: {unit['unit_code']}",
                    "m": f"Request {request_code} assigned simulated unit. Call 112 for real dispatch.",
                },
            )
            session.commit()
            return {
                "dispatch": {
                    "id": disp_code,
                    "unit_id": str(unit["id"]),
                    "unit_code": unit["unit_code"],
                    "emergency_request_id": request_code,
                    "status": "Ambulance assigned",
                    "live_tracking_connected": False,
                    "is_simulated": True,
                },
                "unit": {
                    "unit_id": str(unit["id"]),
                    "unit_code": unit["unit_code"],
                    "operational_status": "assigned",
                },
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def transition_dispatch(
        self, *, user: dict[str, Any], amb_code: str, new_status_label: str, note: str, eta_mins: int | None = None
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            amb = session.execute(
                text(
                    "SELECT id, COALESCE(legacy_id, id::text) AS display_code, emergency_request_id, "
                    "ambulance_unit_id, patient_id, destination_hospital_id, status "
                    "FROM pulseroute.ambulance_dispatches "
                    "WHERE legacy_id = :c OR id::text = :c FOR UPDATE"
                ),
                {"c": amb_code},
            ).mappings().first()
            if not amb:
                raise LookupError("Ambulance dispatch not found or access denied.")
            if user["role"] == "patient":
                if str(amb["patient_id"]) != str(user["id"]) or new_status_label != "Cancelled":
                    raise PermissionError("Patients may only cancel their own dispatch request.")
            curr_label = _DB_TO_LABEL_STATUS.get(amb["status"], "Request submitted")
            if new_status_label not in DISPATCH_TRANSITIONS.get(curr_label, set()):
                raise RuntimeError(f"Invalid transition: {curr_label} -> {new_status_label}.")
            db_status = _LABEL_TO_DB_STATUS[new_status_label]
            session.execute(
                text("UPDATE pulseroute.ambulance_dispatches SET status = :st, eta_mins = COALESCE(:eta, eta_mins), updated_at = now() WHERE id = :id"),
                {"id": amb["id"], "st": db_status, "eta": eta_mins},
            )
            if new_status_label in ("Handover completed", "Cancelled") and amb["ambulance_unit_id"]:
                session.execute(
                    text("UPDATE pulseroute.ambulance_units SET operational_status = 'available', last_ping_at = now() WHERE id = :uid"),
                    {"uid": amb["ambulance_unit_id"]},
                )
            if amb["emergency_request_id"]:
                req_st = session.execute(
                    text("SELECT status FROM pulseroute.emergency_requests WHERE id = :rid"),
                    {"rid": amb["emergency_request_id"]},
                ).scalar() or "pending_hospital"
                session.execute(
                    text(
                        "INSERT INTO pulseroute.emergency_status_events "
                        "(id, emergency_request_id, from_status, to_status, actor_id, reason) "
                        "VALUES (:id, :rid, :from_st, :to_st, :aid, :reason)"
                    ),
                    {
                        "id": uuid7(),
                        "rid": amb["emergency_request_id"],
                        "from_st": req_st,
                        "to_st": req_st,
                        "aid": user["id"],
                        "reason": f"[Dispatch {new_status_label}] {note.strip()}".strip(),
                    },
                )
            session.commit()
            return {
                "id": amb["display_code"],
                "status": new_status_label,
                "eta_mins": eta_mins,
                "live_tracking_connected": False,
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def request_clarification(self, *, user: dict[str, Any], request_code: str, message: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            req = session.execute(
                text("SELECT id, patient_id, selected_hospital_id, status FROM pulseroute.emergency_requests WHERE display_code = :c OR id::text = :c"),
                {"c": request_code},
            ).mappings().first()
            if not req:
                raise LookupError("Emergency request not found.")
            if user["role"] in ("hospital_admin", "doctor") and str(req["selected_hospital_id"]) != str(user.get("hospital_id")):
                raise PermissionError("Not authorized for this hospital's request.")
            ev_id = uuid7()
            now_dt = datetime.now(timezone.utc)
            session.execute(
                text(
                    "INSERT INTO pulseroute.emergency_status_events "
                    "(id, emergency_request_id, from_status, to_status, actor_id, reason) "
                    "VALUES (:id, :rid, :st, :st, :aid, :msg)"
                ),
                {"id": ev_id, "rid": req["id"], "st": req["status"], "aid": user["id"], "msg": f"[CLARIFICATION] {message.strip()}"},
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.notifications "
                    "(id, recipient_user_id, recipient_role, channel, title, message, severity, is_simulated) "
                    "VALUES (:id, :uid, 'patient', 'in_app', :t, :m, 'warning', true)"
                ),
                {"id": uuid7(), "uid": req["patient_id"], "t": f"Clarification Requested: {request_code}", "m": message.strip()},
            )
            session.commit()
            return {"id": str(ev_id), "by_role": user["role"], "message": message.strip(), "at": now_dt.isoformat()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def control_centre_overview(self, *, user: dict[str, Any], q: str | None = None, status: str | None = None) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            reqs = session.execute(
                text(
                    "SELECT r.display_code AS id, r.category, h.legacy_id AS selected_hospital_id, "
                    "h.name AS selected_hospital_name, r.status, r.transport_mode, r.is_simulated, "
                    "r.created_at, r.updated_at FROM pulseroute.emergency_requests r "
                    "LEFT JOIN pulseroute.hospitals h ON h.id = r.selected_hospital_id "
                    "ORDER BY r.created_at DESC LIMIT 200"
                )
            ).mappings().all()
            hosps = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS id, name, district, available_beds, total_beds, "
                    "er_available, icu_available, data_source, last_capacity_updated_at, updated_at "
                    "FROM pulseroute.hospitals ORDER BY name"
                )
            ).mappings().all()
            units = session.execute(
                text(
                    "SELECT id::text AS unit_id, unit_code, vehicle_type_label AS vehicle_type, "
                    "operational_status, (data_source = 'simulated') AS is_simulated "
                    "FROM pulseroute.ambulance_units ORDER BY unit_code"
                )
            ).mappings().all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        ops_reqs = []
        for r in reqs:
            row = {
                "id": r["id"],
                "category": r["category"],
                "selected_hospital_id": r["selected_hospital_id"],
                "selected_hospital_name": r["selected_hospital_name"],
                "status": r["status"],
                "transport_mode": r["transport_mode"],
                "is_simulated": bool(r["is_simulated"]),
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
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
                "available_beds": h["available_beds"],
                "total_beds": h["total_beds"],
                "er_available": h["er_available"],
                "icu_available": h["icu_available"],
                "readiness": _readiness_from_row(h),
            }
            for h in hosps
        ]
        unit_list = [dict(u) for u in units]
        return {
            "summary": {
                "active_requests": len([r for r in ops_reqs if r["status"] not in ("rejected", "cancelled", "completed")]),
                "pending_hospital_decisions": len([r for r in ops_reqs if "pending" in (r["status"] or "").lower()]),
                "available_units": len([u for u in unit_list if u["operational_status"] == "available"]),
                "assigned_units": len([u for u in unit_list if u["operational_status"] != "available"]),
                "hospitals_requiring_attention": len([x for x in readiness_list if x["readiness"]["state"] in ("limited", "at_capacity", "unknown") or x["readiness"]["is_stale"]]),
            },
            "requests": ops_reqs,
            "units": unit_list,
            "readiness": readiness_list,
            "live_tracking_connected": False,
            "is_simulated": True,
        }

    def emergency_request_detail(self, *, user: dict[str, Any], request_code: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            req = session.execute(
                text(
                    "SELECT r.id, r.display_code, r.patient_id, r.selected_hospital_id, r.category, r.status, "
                    "r.transport_mode, r.location_label, ST_Y(r.pickup_location::geometry) AS lat, "
                    "ST_X(r.pickup_location::geometry) AS lng, r.is_simulated, r.created_at, r.updated_at "
                    "FROM pulseroute.emergency_requests r WHERE r.display_code = :c OR r.id::text = :c LIMIT 1"
                ),
                {"c": request_code},
            ).mappings().first()
            if not req:
                raise LookupError("Emergency request not found or access denied.")

            hosp = None
            readiness = None
            route_estimate = None
            if req["selected_hospital_id"]:
                hosp_row = session.execute(
                    text(
                        "SELECT COALESCE(legacy_id, id::text) AS id, name, district, total_beds, available_beds, "
                        "icu_available, er_available, ST_Y(location::geometry) AS lat, ST_X(location::geometry) AS lng, "
                        "data_source, last_capacity_updated_at, updated_at FROM pulseroute.hospitals WHERE id = :hid"
                    ),
                    {"hid": req["selected_hospital_id"]},
                ).mappings().first()
                if hosp_row:
                    hosp = {
                        "id": hosp_row["id"],
                        "name": hosp_row["name"],
                        "district": hosp_row["district"],
                        "is_simulated": bool(hosp_row["data_source"] == "simulated"),
                    }
                    readiness = _readiness_from_row(hosp_row)
                    if req["lat"] is not None and req["lng"] is not None and hosp_row["lat"] is not None and hosp_row["lng"] is not None:
                        km = round(max(1.0, _haversine_km(float(req["lat"]), float(req["lng"]), float(hosp_row["lat"]), float(hosp_row["lng"])) * 1.35), 1)
                        route_estimate = {
                            "distance_km": km,
                            "duration_mins": max(5, int(round((km / 24.0) * 60))),
                            "traffic_aware": False,
                            "live_tracking_connected": False,
                            "disclaimer": "Estimate Only (Simulated) — not live traffic or active GPS tracking.",
                        }

            disp_row = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS id, status, eta_mins, is_simulated, updated_at "
                    "FROM pulseroute.ambulance_dispatches WHERE emergency_request_id = :rid ORDER BY created_at DESC LIMIT 1"
                ),
                {"rid": req["id"]},
            ).mappings().first()
            events = session.execute(
                text(
                    "SELECT id::text, from_status, to_status, reason, created_at "
                    "FROM pulseroute.emergency_status_events WHERE emergency_request_id = :rid ORDER BY created_at"
                ),
                {"rid": req["id"]},
            ).mappings().all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        disp_st = _DB_TO_LABEL_STATUS.get(disp_row["status"], disp_row["status"]) if disp_row else None
        raw_st = req["status"]
        dims = {
            "emergency_request": raw_st,
            "hospital_acceptance": (
                "Accepted (Simulated)" if raw_st == "accepted"
                else "Declined" if raw_st == "rejected"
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
        return {
            "request": {
                "id": req["display_code"],
                "category": req["category"],
                "status": raw_st,
                "transport_mode": req["transport_mode"],
                "location_label": req["location_label"],
                "is_simulated": bool(req["is_simulated"]),
            },
            "hospital": hosp,
            "hospital_readiness": readiness,
            "dispatch": {
                "id": disp_row["id"],
                "status": disp_st,
                "eta_mins": disp_row["eta_mins"],
                "status_history": [
                    {"status": e["to_status"], "note": e["reason"], "at": e["created_at"].isoformat() if e["created_at"] else None}
                    for e in events
                ],
                "live_tracking_connected": False,
                "is_simulated": True,
            } if disp_row else None,
            "status_dimensions": dims,
            "route_estimate": route_estimate,
            "notifications": [],
            "clarifications": [
                {"id": e["id"], "by_role": "hospital_staff", "message": e["reason"].replace("[CLARIFICATION] ", ""), "at": e["created_at"].isoformat() if e["created_at"] else None}
                for e in events if (e["reason"] or "").startswith("[CLARIFICATION]")
            ],
            "alternatives": [],
            "is_simulated": True,
        }
