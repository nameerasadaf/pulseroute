"""
Operational PostgreSQL repository methods (Phase 2.4 continuation).
Split cleanly from `postgres_repo.py` so each module stays compact and reviewable.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import get_session_factory, set_rls_context
from app.repositories.postgres_repo import _REV_AMB_STATUS, _REV_EM_STATUS, _FWD_AMB_STATUS, _safe_decrypt
from app.schemas.dto import project_hospital, project_user
from app.security.crypto import blind_index_phone, encrypt_field


def _resolve_hospital_uuid(session, raw_id: str | None) -> str | None:
    if not raw_id:
        return None
    row = session.execute(
        text("SELECT id::text FROM pulseroute.hospitals WHERE legacy_id = :l OR id::text = :l LIMIT 1"),
        {"l": raw_id},
    ).scalar()
    return row


def _resolve_staff_uuid(session, raw_id: str | None) -> tuple[str | None, str | None]:
    if not raw_id:
        return None, None
    row = session.execute(
        text("SELECT id::text, hospital_id::text FROM pulseroute.staff_profiles WHERE legacy_id = :l OR id::text = :l LIMIT 1"),
        {"l": raw_id},
    ).first()
    return (row[0], row[1]) if row else (None, None)


class PostgresOpsRepository:
    """Clinical, emergency, ambulance, notification, and admin PostgreSQL operations."""

    def get_user_profile(self, *, user_id: str, role: str, hospital_id: str | None = None) -> dict[str, Any] | None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user_id, role=role, hospital_id=hospital_id)
            row = session.execute(
                text(
                    "SELECT u.id, u.legacy_id, u.email::text, u.full_name, u.phone_enc, u.is_active, "
                    "u.is_simulated, u.created_at, u.updated_at, "
                    "pp.id AS pp_id, pp.age_reported, pp.blood_group, pp.allergies, pp.conditions, pp.current_medications "
                    "FROM pulseroute.users u "
                    "LEFT JOIN pulseroute.patient_profiles pp ON pp.user_id = u.id "
                    "WHERE u.id = :uid LIMIT 1"
                ),
                {"uid": user_id},
            ).mappings().first()
            if not row:
                session.commit()
                return None
            contacts = []
            if row["pp_id"]:
                c_rows = session.execute(
                    text(
                        "SELECT id, name, relationship, phone_enc, notify_sms, notify_whatsapp "
                        "FROM pulseroute.emergency_contacts WHERE patient_id = :pid ORDER BY priority_order"
                    ),
                    {"pid": row["pp_id"]},
                ).mappings().all()
                for c in c_rows:
                    contacts.append({
                        "id": str(c["id"]),
                        "name": c["name"],
                        "relation": c["relationship"],
                        "phone": _safe_decrypt(c["phone_enc"], aad=f"emergency_contacts.phone:{row['pp_id']}"),
                        "notify_sms": c["notify_sms"],
                        "notify_whatsapp": c["notify_whatsapp"],
                    })
            session.commit()
            return project_user({
                "id": str(row["id"]),
                "email": row["email"],
                "role": role,
                "name": row["full_name"],
                "phone": _safe_decrypt(row["phone_enc"], aad=f"users.phone:{row['id']}"),
                "age": row["age_reported"],
                "blood_group": row["blood_group"] or "",
                "allergies": list(row["allergies"] or []),
                "conditions": list(row["conditions"] or []),
                "medications": list(row["current_medications"] or []),
                "hospital_id": hospital_id,
                "emergency_contacts": contacts,
                "is_active": row["is_active"],
                "is_simulated": row["is_simulated"],
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            })
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_own_profile(self, *, user: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            # Column-level UPDATE grant on users allows ONLY full_name, phone_enc, phone_bidx, last_login_at, updated_at
            user_sets = ["updated_at = now()"]
            user_params: dict[str, Any] = {"uid": user["id"]}
            if "name" in updates:
                user_sets.append("full_name = :name")
                user_params["name"] = updates["name"].strip()
            if "phone" in updates:
                phone_str = (updates["phone"] or "").strip()
                user_sets.append("phone_enc = :pe")
                user_sets.append("phone_bidx = :pb")
                user_params["pe"] = encrypt_field(phone_str, aad=f"users.phone:{user['id']}") if phone_str else None
                user_params["pb"] = blind_index_phone(phone_str) if phone_str else None
            session.execute(text(f"UPDATE pulseroute.users SET {', '.join(user_sets)} WHERE id = :uid"), user_params)

            # Update patient_profiles when health fields provided
            pp_keys = {"age", "blood_group", "allergies", "conditions", "medications", "emergency_contacts"}
            if pp_keys & set(updates.keys()):
                pp_id = session.execute(text("SELECT id FROM pulseroute.patient_profiles WHERE user_id = :u"), {"u": user["id"]}).scalar()
                if not pp_id:
                    pp_id = uuid7()
                    session.execute(text("INSERT INTO pulseroute.patient_profiles (id, user_id) VALUES (:id, :u)"), {"id": pp_id, "u": user["id"]})
                pp_sets = ["updated_at = now()"]
                pp_params: dict[str, Any] = {"pid": pp_id}
                for src_k, dst_k in (("age", "age_reported"), ("blood_group", "blood_group"), ("allergies", "allergies"), ("conditions", "conditions"), ("medications", "current_medications")):
                    if src_k in updates:
                        pp_sets.append(f"{dst_k} = :{src_k}")
                        pp_params[src_k] = updates[src_k]
                session.execute(text(f"UPDATE pulseroute.patient_profiles SET {', '.join(pp_sets)} WHERE id = :pid"), pp_params)
                if "emergency_contacts" in updates:
                    session.execute(text("DELETE FROM pulseroute.emergency_contacts WHERE patient_id = :pid"), {"pid": pp_id})
                    for idx, ec in enumerate(updates["emergency_contacts"] or [], start=1):
                        phone_val = str(ec.get("phone") or "").strip()
                        if not phone_val:
                            continue
                        session.execute(
                            text(
                                "INSERT INTO pulseroute.emergency_contacts "
                                "(id, patient_id, name, relationship, phone_enc, notify_sms, notify_whatsapp, priority_order) "
                                "VALUES (:id, :pid, :n, :r, :pe, :sms, :wa, :ord)"
                            ),
                            {
                                "id": uuid7(),
                                "pid": pp_id,
                                "n": str(ec.get("name", "Contact"))[:120],
                                "r": str(ec.get("relation", "Family"))[:64],
                                "pe": encrypt_field(phone_val, aad=f"emergency_contacts.phone:{pp_id}"),
                                "sms": bool(ec.get("notify_sms", True)),
                                "wa": bool(ec.get("notify_whatsapp", False)),
                                "ord": idx,
                            },
                        )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        return self.get_user_profile(user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id")) or {}

    def list_emergency_requests(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT er.id, er.display_code, er.patient_id, er.patient_name_snapshot, er.age_snapshot, "
                    "er.contact_phone_enc, er.emergency_contact_enc, er.location_label, "
                    "ST_Y(er.pickup_location::geometry) AS lat, ST_X(er.pickup_location::geometry) AS lng, "
                    "er.category, er.required_speciality, er.situation_summary, er.allergies_snapshot, er.history_snapshot, "
                    "er.selected_hospital_id, h.legacy_id AS hosp_legacy, h.name AS hosp_name, "
                    "er.match_score, er.transport_mode, er.status, er.hospital_response_reason, "
                    "er.hospital_responded_at, er.is_simulated, er.created_at, er.updated_at "
                    "FROM pulseroute.emergency_requests er "
                    "LEFT JOIN pulseroute.hospitals h ON h.id = er.selected_hospital_id "
                    "ORDER BY er.created_at DESC LIMIT 200"
                )
            ).mappings().all()
            session.commit()
            return [
                {
                    "id": r["display_code"],
                    "patient_id": str(r["patient_id"]),
                    "patient_name": r["patient_name_snapshot"],
                    "age": r["age_snapshot"],
                    "contact_number": _safe_decrypt(r["contact_phone_enc"], aad=f"emergency_requests.contact_phone:{r['id']}"),
                    "emergency_contact": _safe_decrypt(r["emergency_contact_enc"], aad=f"emergency_requests.emergency_contact:{r['id']}"),
                    "location_label": r["location_label"],
                    "lat": float(r["lat"]) if r["lat"] is not None else None,
                    "lng": float(r["lng"]) if r["lng"] is not None else None,
                    "category": r["category"],
                    "required_speciality": r["required_speciality"],
                    "description": r["situation_summary"],
                    "allergies": r["allergies_snapshot"] or "",
                    "medical_history": r["history_snapshot"] or "",
                    "selected_hospital_id": r["hosp_legacy"] or (str(r["selected_hospital_id"]) if r["selected_hospital_id"] else None),
                    "selected_hospital_name": r["hosp_name"] or "Not Selected Yet",
                    "match_score": r["match_score"],
                    "transport_mode": r["transport_mode"],
                    "status": _REV_EM_STATUS.get(r["status"], r["status"]),
                    "hospital_response_reason": r["hospital_response_reason"],
                    "hospital_responded_at": r["hospital_responded_at"].isoformat() if r["hospital_responded_at"] else None,
                    "is_simulated": r["is_simulated"],
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                    "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_emergency_request(self, *, user: dict[str, Any], payload: dict[str, Any], idempotency_key: str | None = None) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            reg_id = session.execute(text("SELECT id FROM pulseroute.regions WHERE is_active = true ORDER BY code LIMIT 1")).scalar()
            hid = _resolve_hospital_uuid(session, payload.get("selected_hospital_id"))
            pp_id = session.execute(text("SELECT id FROM pulseroute.patient_profiles WHERE user_id = :u"), {"u": user["id"]}).scalar()
            rid = uuid7()
            display_code = f"REQ-2026-{str(rid).split('-')[0].upper()}"
            db_status = "pending_hospital" if hid else "submitted"
            session.execute(
                text(
                    "INSERT INTO pulseroute.emergency_requests "
                    "(id, display_code, idempotency_key, region_id, patient_id, patient_profile_id, "
                    "patient_name_snapshot, age_snapshot, contact_phone_enc, emergency_contact_enc, "
                    "location_label, pickup_location, category, required_speciality, situation_summary, "
                    "allergies_snapshot, history_snapshot, selected_hospital_id, match_score, "
                    "transport_mode, status, is_simulated) "
                    "VALUES (:id, :dc, :ik, :reg, :pid, :ppid, :pname, :age, :cphone, :ecphone, "
                    ":ll, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :cat, :sp, :desc, "
                    ":alg, :hist, :hid, :score, :mode, :st, true)"
                ),
                {
                    "id": rid,
                    "dc": display_code,
                    "ik": idempotency_key,
                    "reg": reg_id,
                    "pid": user["id"],
                    "ppid": pp_id,
                    "pname": payload["patient_name"],
                    "age": payload.get("age"),
                    "cphone": encrypt_field(payload["contact_number"], aad=f"emergency_requests.contact_phone:{rid}"),
                    "ecphone": encrypt_field(payload["emergency_contact"], aad=f"emergency_requests.emergency_contact:{rid}") if payload.get("emergency_contact") else None,
                    "ll": payload["location_label"],
                    "lng": float(payload["lng"]),
                    "lat": float(payload["lat"]),
                    "cat": payload["category"],
                    "sp": payload.get("required_speciality"),
                    "desc": payload["description"],
                    "alg": payload.get("allergies") or "",
                    "hist": payload.get("medical_history") or "",
                    "hid": hid,
                    "score": payload.get("match_score"),
                    "mode": payload.get("transport_mode", "ambulance"),
                    "st": db_status,
                },
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.emergency_status_events "
                    "(id, emergency_request_id, from_status, to_status, actor_id, reason) "
                    "VALUES (:id, :rid, NULL, :to, :aid, 'Submitted via API')"
                ),
                {"id": uuid7(), "rid": rid, "to": db_status, "aid": user["id"]},
            )
            hosp_name = session.execute(text("SELECT name FROM pulseroute.hospitals WHERE id = :h"), {"h": hid}).scalar() if hid else "Not Selected Yet"
            session.commit()
            now_s = datetime.now(timezone.utc).isoformat()
            return {
                "id": display_code,
                "patient_id": user["id"],
                **payload,
                "selected_hospital_name": hosp_name,
                "status": _REV_EM_STATUS[db_status],
                "hospital_response_reason": None,
                "created_at": now_s,
                "updated_at": now_s,
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def decide_emergency_request(self, *, user: dict[str, Any], display_code: str, decision: str, reason: str) -> dict[str, Any] | None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text("SELECT id, status, selected_hospital_id FROM pulseroute.emergency_requests WHERE display_code = :c"),
                {"c": display_code},
            ).first()
            if not row:
                session.commit()
                return None
            new_status = "accepted" if decision == "accept" else "rejected"
            final_reason = reason.strip() or ("Emergency bay & specialist team alerted (Demo confirmation)." if decision == "accept" else "")
            session.execute(
                text(
                    "UPDATE pulseroute.emergency_requests SET status = :st, hospital_response_reason = :r, "
                    "hospital_responded_by = :uid, hospital_responded_at = now(), updated_at = now() WHERE id = :id"
                ),
                {"st": new_status, "r": final_reason, "uid": user["id"], "id": row[0]},
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.emergency_status_events "
                    "(id, emergency_request_id, from_status, to_status, actor_id, reason) "
                    "VALUES (:id, :rid, :fr, :to, :aid, :r)"
                ),
                {"id": uuid7(), "rid": row[0], "fr": row[1], "to": new_status, "aid": user["id"], "r": final_reason},
            )
            session.commit()
            return {"id": display_code, "status": _REV_EM_STATUS[new_status], "hospital_response_reason": final_reason}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_notifications(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS id, recipient_role, channel, title, message, "
                    "severity, is_read, is_simulated, created_at "
                    "FROM pulseroute.notifications ORDER BY created_at DESC LIMIT 200"
                )
            ).mappings().all()
            session.commit()
            return [{**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def mark_notifications_read(self, *, user: dict[str, Any]) -> None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            session.execute(text("UPDATE pulseroute.notifications SET is_read = true, read_at = now() WHERE is_read = false"))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_records(self, *, user: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rxs = session.execute(
                text(
                    "SELECT id, COALESCE(legacy_id, id::text) AS code, patient_id, doctor_name_snapshot, "
                    "hospital_name_snapshot, issued_date, summary, is_simulated "
                    "FROM pulseroute.prescriptions ORDER BY issued_date DESC"
                )
            ).mappings().all()
            rx_out = []
            for rx in rxs:
                items = session.execute(
                    text("SELECT medicine_name AS name, dosage_instruction AS dosage, duration_text AS duration FROM pulseroute.prescription_items WHERE prescription_id = :id ORDER BY sort_order"),
                    {"id": rx["id"]},
                ).mappings().all()
                rx_out.append({
                    "id": rx["code"],
                    "patient_id": str(rx["patient_id"]),
                    "doctor_name": rx["doctor_name_snapshot"],
                    "hospital_name": rx["hospital_name_snapshot"],
                    "date": rx["issued_date"].isoformat() if rx["issued_date"] else None,
                    "summary": rx["summary"],
                    "items": [dict(i) for i in items],
                    "is_simulated": rx["is_simulated"],
                })
            apts = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, a.patient_id, s.full_name AS doctor_name, "
                    "s.speciality, h.name AS hospital_name, a.display_time_legacy, a.scheduled_at, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id "
                    "ORDER BY a.created_at DESC"
                )
            ).mappings().all()
            docs = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS id, patient_id, original_filename AS name, "
                    "category, uploaded_at, COALESCE(size_label_legacy, size_bytes::text) AS size, is_simulated "
                    "FROM pulseroute.medical_documents ORDER BY uploaded_at DESC"
                )
            ).mappings().all()
            session.commit()
            return {
                "prescriptions": rx_out,
                "appointments": [{
                    "id": a["id"],
                    "patient_id": str(a["patient_id"]),
                    "doctor_name": a["doctor_name"],
                    "speciality": a["speciality"],
                    "hospital_name": a["hospital_name"],
                    "date_time": a["display_time_legacy"] or (a["scheduled_at"].isoformat() if a["scheduled_at"] else None),
                    "mode": a["mode"],
                    "status": a["status"],
                    "notes": a["notes"],
                    "is_simulated": a["is_simulated"],
                } for a in apts],
                "medical_documents": [{**dict(d), "patient_id": str(d["patient_id"]), "uploaded_at": d["uploaded_at"].isoformat() if d["uploaded_at"] else None} for d in docs],
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def toggle_saved_hospital(self, *, user: dict[str, Any], raw_hospital_id: str) -> tuple[list[str], str]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            hid = _resolve_hospital_uuid(session, raw_hospital_id)
            if not hid:
                raise LookupError("Hospital not found.")
            existing = session.execute(
                text("SELECT 1 FROM pulseroute.saved_hospitals WHERE user_id = :u AND hospital_id = :h"),
                {"u": user["id"], "h": hid},
            ).scalar()
            if existing:
                session.execute(text("DELETE FROM pulseroute.saved_hospitals WHERE user_id = :u AND hospital_id = :h"), {"u": user["id"], "h": hid})
                action = "removed"
            else:
                session.execute(text("INSERT INTO pulseroute.saved_hospitals (user_id, hospital_id) VALUES (:u, :h)"), {"u": user["id"], "h": hid})
                action = "saved"
            saved = session.execute(
                text(
                    "SELECT COALESCE(h.legacy_id, h.id::text) FROM pulseroute.saved_hospitals sh "
                    "JOIN pulseroute.hospitals h ON h.id = sh.hospital_id WHERE sh.user_id = :u"
                ),
                {"u": user["id"]},
            ).scalars().all()
            session.commit()
            return list(saved), action
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_ambulances(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT ad.id, COALESCE(ad.legacy_id, ad.id::text) AS code, er.display_code AS req_code, "
                    "ad.patient_id, ad.pickup_label, ST_Y(ad.pickup_location::geometry) AS pickup_lat, "
                    "ST_X(ad.pickup_location::geometry) AS pickup_lng, h.legacy_id AS dest_legacy, h.name AS dest_name, "
                    "ad.status, au.unit_code, au.vehicle_type_label, ad.eta_mins, ad.driver_name_snapshot, "
                    "ad.paramedic_name_snapshot, ad.is_simulated, ad.updated_at "
                    "FROM pulseroute.ambulance_dispatches ad "
                    "JOIN pulseroute.hospitals h ON h.id = ad.destination_hospital_id "
                    "LEFT JOIN pulseroute.emergency_requests er ON er.id = ad.emergency_request_id "
                    "LEFT JOIN pulseroute.ambulance_units au ON au.id = ad.ambulance_unit_id "
                    "ORDER BY ad.created_at DESC LIMIT 100"
                )
            ).mappings().all()
            session.commit()
            return [{
                "id": r["code"],
                "emergency_request_id": r["req_code"],
                "patient_id": str(r["patient_id"]),
                "pickup_label": r["pickup_label"],
                "pickup_lat": float(r["pickup_lat"]) if r["pickup_lat"] is not None else None,
                "pickup_lng": float(r["pickup_lng"]) if r["pickup_lng"] is not None else None,
                "destination_hospital_id": r["dest_legacy"],
                "destination_hospital_name": r["dest_name"],
                "status": _REV_AMB_STATUS.get(r["status"], r["status"]),
                "unit_code": r["unit_code"],
                "vehicle_type": r["vehicle_type_label"],
                "driver_name": r["driver_name_snapshot"],
                "paramedic_name": r["paramedic_name_snapshot"],
                "eta_mins": r["eta_mins"],
                "is_simulated": r["is_simulated"],
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            } for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def admin_overview(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            stats = session.execute(
                text(
                    "SELECT count(*) AS total_hospitals, COALESCE(sum(total_beds),0) AS total_beds, "
                    "COALESCE(sum(available_beds),0) AS available_beds, COALESCE(sum(icu_total),0) AS total_icu, "
                    "COALESCE(sum(icu_available),0) AS available_icu, COALESCE(sum(er_available),0) AS total_er_open "
                    "FROM pulseroute.hospitals WHERE is_active = true"
                )
            ).mappings().first()
            rc = session.execute(
                text(
                    "SELECT count(*) AS requests_total, "
                    "count(*) FILTER (WHERE status = 'pending_hospital') AS requests_pending, "
                    "count(*) FILTER (WHERE status = 'accepted') AS requests_accepted, "
                    "count(*) FILTER (WHERE status = 'rejected') AS requests_rejected "
                    "FROM pulseroute.emergency_requests"
                )
            ).mappings().first()
            amb_cnt = session.execute(text("SELECT count(*) FROM pulseroute.ambulance_dispatches")).scalar() or 0
            doc_cnt = session.execute(text("SELECT count(*) FROM pulseroute.staff_profiles WHERE staff_type = 'doctor'")).scalar() or 0
            session.commit()
            return {
                "stats": {**{k: int(v) for k, v in stats.items()}, **{k: int(v) for k, v in rc.items()}, "active_ambulances": int(amb_cnt), "doctors_listed": int(doc_cnt)},
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_emergency_request(self, *, user: dict[str, Any], display_code: str) -> dict[str, Any] | None:
        all_reqs = self.list_emergency_requests(user=user)
        return next((r for r in all_reqs if r["id"] == display_code), None)

    def update_hospital_capacity(self, *, user: dict[str, Any], raw_hospital_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            hid = _resolve_hospital_uuid(session, raw_hospital_id)
            if not hid:
                session.commit()
                return None
            allowed_cols = {
                "available_beds": "available_beds",
                "total_beds": "total_beds",
                "icu_available": "icu_available",
                "icu_total": "icu_total",
                "er_available": "er_available",
                "er_capacity": "er_capacity",
                "ventilators_available": "ventilators_available",
                "doctors_on_duty": "doctors_on_duty",
                "doctor_availability": "doctor_availability",
                "phone": "phone",
                "address": "address",
                "notes": "operational_notes",
            }
            sets = ["updated_at = now()", "last_capacity_updated_at = now()", "updated_by = :uid"]
            params: dict[str, Any] = {"hid": hid, "uid": user["id"]}
            for k, col in allowed_cols.items():
                if k in updates:
                    sets.append(f"{col} = :{k}")
                    params[k] = updates[k]
            res = session.execute(
                text(f"UPDATE pulseroute.hospitals SET {', '.join(sets)} WHERE id = :hid RETURNING id, total_beds, available_beds, icu_total, icu_available, er_capacity, er_available, ventilators_available, doctors_on_duty, data_source"),
                params,
            ).mappings().first()
            if not res:
                session.commit()
                return None
            session.execute(
                text(
                    "INSERT INTO pulseroute.hospital_capacity_snapshots "
                    "(id, hospital_id, available_beds, total_beds, icu_available, icu_total, er_available, er_capacity, ventilators_available, doctors_on_duty, data_source, recorded_by) "
                    "VALUES (:id, :hid, :ab, :tb, :ia, :it, :ea, :ec, :va, :dod, :src, :uid)"
                ),
                {"id": uuid7(), "hid": hid, "ab": res["available_beds"], "tb": res["total_beds"], "ia": res["icu_available"], "it": res["icu_total"], "ea": res["er_available"], "ec": res["er_capacity"], "va": res["ventilators_available"], "dod": res["doctors_on_duty"], "src": res["data_source"], "uid": user["id"]},
            )
            row = session.execute(
                text(
                    "SELECT h.id, h.legacy_id, h.name, h.district, r.code AS region_code, h.address, h.phone, "
                    "ST_Y(h.location::geometry) AS lat, ST_X(h.location::geometry) AS lng, "
                    "h.accreditation, h.verification_status, h.data_source, h.tier, "
                    "h.total_beds, h.available_beds, h.icu_total, h.icu_available, "
                    "h.er_capacity, h.er_available, h.ventilators_available, h.doctors_on_duty, "
                    "h.nurses_on_duty, h.specialists_on_duty AS specialists_available, "
                    "h.doctor_availability, h.acceptance_status, h.avg_response_mins, "
                    "h.operational_notes AS notes, h.is_simulated, h.last_capacity_updated_at, h.updated_at "
                    "FROM pulseroute.hospitals h JOIN pulseroute.regions r ON r.id = h.region_id WHERE h.id = :hid"
                ),
                {"hid": hid},
            ).mappings().first()
            session.commit()
            return project_hospital({
                **dict(row),
                "id": row["legacy_id"] or str(row["id"]),
                "last_capacity_updated_at": row["last_capacity_updated_at"].isoformat() if row["last_capacity_updated_at"] else None,
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            }, include_operational=True)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_ambulance(self, *, user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            hid = _resolve_hospital_uuid(session, payload["destination_hospital_id"])
            if not hid:
                raise LookupError("Destination hospital not found.")
            er_uuid = None
            if payload.get("emergency_request_id"):
                er_uuid = session.execute(
                    text("SELECT id::text FROM pulseroute.emergency_requests WHERE display_code = :c OR id::text = :c LIMIT 1"),
                    {"c": payload["emergency_request_id"]},
                ).scalar()
                if not er_uuid:
                    raise PermissionError("Emergency request not accessible.")
            did = uuid7()
            disp_code = f"AMB-SIM-{str(did).split('-')[0][:6].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.ambulance_dispatches "
                    "(id, legacy_id, emergency_request_id, patient_id, destination_hospital_id, pickup_label, pickup_location, status, is_simulated) "
                    "VALUES (:id, :lid, :erid, :pid, :hid, :pl, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, 'request_submitted', true)"
                ),
                {"id": did, "lid": disp_code, "erid": er_uuid, "pid": user["id"], "hid": hid, "pl": payload["pickup_label"], "lng": float(payload["pickup_lng"]), "lat": float(payload["pickup_lat"])},
            )
            hosp_name = session.execute(text("SELECT name FROM pulseroute.hospitals WHERE id = :h"), {"h": hid}).scalar()
            session.commit()
            return {
                "id": disp_code,
                "emergency_request_id": payload.get("emergency_request_id"),
                "patient_id": user["id"],
                "pickup_label": payload["pickup_label"],
                "pickup_lat": payload["pickup_lat"],
                "pickup_lng": payload["pickup_lng"],
                "destination_hospital_id": payload["destination_hospital_id"],
                "destination_hospital_name": hosp_name,
                "status": "Request submitted",
                "vehicle_type": payload.get("vehicle_type"),
                "eta_mins": None,
                "is_simulated": True,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_ambulance_status(self, *, user: dict[str, Any], amb_code: str, status_label: str, eta_mins: int | None = None) -> dict[str, Any] | None:
        db_status = _FWD_AMB_STATUS.get(status_label)
        if not db_status:
            raise ValueError(f"Invalid ambulance status: {status_label}")
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text("SELECT id FROM pulseroute.ambulance_dispatches WHERE legacy_id = :c OR id::text = :c LIMIT 1"),
                {"c": amb_code},
            ).first()
            if not row:
                session.commit()
                return None
            sets = ["status = :st", "updated_at = now()"]
            params: dict[str, Any] = {"id": row[0], "st": db_status}
            if eta_mins is not None:
                sets.append("eta_mins = :eta")
                params["eta"] = eta_mins
            session.execute(text(f"UPDATE pulseroute.ambulance_dispatches SET {', '.join(sets)} WHERE id = :id"), params)
            session.commit()
            ambs = self.list_ambulances(user=user)
            return next((a for a in ambs if a["id"] == amb_code), None)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_consultation(self, *, user: dict[str, Any], payload: dict[str, Any], idempotency_key: str | None = None) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            sid, hid = _resolve_staff_uuid(session, payload["doctor_id"])
            if not sid or not hid:
                raise LookupError("Doctor not found.")
            cid = uuid7()
            code = f"CONS-{str(cid).split('-')[0].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.consultations "
                    "(id, legacy_id, idempotency_key, patient_id, staff_id, hospital_id, reason, preferred_time_label, status, is_simulated) "
                    "VALUES (:id, :lid, :ik, :pid, :sid, :hid, :reason, :pt, 'requested', true)"
                ),
                {"id": cid, "lid": code, "ik": idempotency_key, "pid": user["id"], "sid": sid, "hid": hid, "reason": payload["reason"], "pt": payload.get("preferred_time", "Tomorrow Morning")},
            )
            doc = session.execute(
                text("SELECT s.full_name, s.speciality, h.name AS hospital_name FROM pulseroute.staff_profiles s JOIN pulseroute.hospitals h ON h.id = s.hospital_id WHERE s.id = :sid"),
                {"sid": sid},
            ).mappings().first()
            session.commit()
            return {
                "id": code,
                "patient_id": user["id"],
                "patient_name": user["name"],
                "doctor_id": payload["doctor_id"],
                "doctor_name": doc["full_name"] if doc else "",
                "speciality": doc["speciality"] if doc else "",
                "hospital_name": doc["hospital_name"] if doc else "",
                "reason": payload["reason"],
                "preferred_time": payload.get("preferred_time", "Tomorrow Morning"),
                "status": "Requested (Demo)",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
