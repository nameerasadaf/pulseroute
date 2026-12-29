"""
PostgreSQL + PostGIS repository implementation for PULSEROUTE (Phase 2.4).

Security guarantees:
- Uses ONLY the least-privilege lazy `pr_app_rw` pooler engine (port 6543, prepare_threshold=None).
- Sets transaction-local `SET LOCAL search_path = pulseroute, extensions` and `set_rls_context(...)`
  from authenticated FastAPI server-side identity on every protected transaction.
- Pre-auth operations call ONLY the vetted narrow SECURITY DEFINER RPCs from revision `0006`.
- Encrypts sensitive phone/contact fields via `app.security.crypto` before persisting (fail-closed).
- Projects explicit safe DTO dictionaries (never returns raw ORM rows or secrets).
- Never silently falls back to stale JSON on database errors.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.base import uuid7
from app.db.session import clear_rls_context, get_session_factory, set_rate_limit_context, set_rls_context
from app.schemas.dto import (
    build_consent_summary,
    project_audit_event,
    project_consent_event,
    project_doctor,
    project_hospital,
    project_user,
)
from app.security.crypto import blind_index_phone, decrypt_field, encrypt_field

_REV_EM_STATUS = {
    "draft_local": "Draft",
    "submitted": "Submitted",
    "pending_hospital": "Pending Hospital Confirmation",
    "accepted": "Accepted",
    "rejected": "Rejected",
    "cancelled": "Cancelled",
    "completed": "Completed",
}

_FWD_AMB_STATUS = {
    "Request submitted": "request_submitted",
    "Awaiting ambulance confirmation": "awaiting_confirmation",
    "Ambulance assigned": "assigned",
    "Ambulance on the way": "en_route",
    "Patient picked up": "picked_up",
    "Arrived at hospital": "arrived",
    "Cancelled": "cancelled",
}

_REV_AMB_STATUS = {v: k for k, v in _FWD_AMB_STATUS.items()}


def _sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _safe_decrypt(val: bytes | None, *, aad: str) -> str:
    if not val:
        return ""
    try:
        return decrypt_field(bytes(val), aad=aad)
    except Exception:
        return ""


def _open_session() -> Session:
    return get_session_factory()()


class PostgresRepository:
    """Transactional SQLAlchemy repository backing FastAPI when STORAGE_BACKEND=postgres."""

    # --- Pre-auth RPCs (revision 0006) ---

    def lookup_user_for_login(self, email: str) -> dict[str, Any] | None:
        session = _open_session()
        try:
            clear_rls_context(session)
            row = session.execute(
                text("SELECT * FROM pulseroute.auth_lookup_user_for_login(CAST(:em AS extensions.citext))"),
                {"em": email.strip().lower()},
            ).mappings().first()
            session.commit()
            if not row:
                return None
            return {
                "id": str(row["id"]),
                "legacy_id": row["legacy_id"],
                "email": row["email"],
                "password_hash": row["password_hash"],
                "name": row["full_name"],
                "is_active": row["is_active"],
                "is_simulated": row["is_simulated"],
                "role": row["primary_role"],
                "hospital_id": str(row["hospital_id"]) if row["hospital_id"] else None,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def register_patient(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        phone: str = "",
        age: int | None = None,
    ) -> dict[str, Any]:
        uid = uuid7()
        phone_enc = encrypt_field(phone, aad=f"users.phone:{uid}") if phone else None
        phone_bidx = blind_index_phone(phone) if phone else None
        session = _open_session()
        try:
            clear_rls_context(session)
            session.execute(
                text(
                    "SELECT pulseroute.auth_register_patient("
                    ":id, CAST(:em AS extensions.citext), :pw, :name, :pe, :pb, :age)"
                ),
                {
                    "id": uid,
                    "em": email.strip().lower(),
                    "pw": password_hash,
                    "name": full_name.strip(),
                    "pe": phone_enc,
                    "pb": phone_bidx,
                    "age": age,
                },
            )
            session.commit()
            return project_user({
                "id": str(uid),
                "email": email.strip().lower(),
                "role": "patient",
                "name": full_name.strip(),
                "phone": phone,
                "age": age,
                "blood_group": "",
                "allergies": [],
                "conditions": [],
                "medications": [],
                "hospital_id": None,
                "emergency_contacts": [],
                "is_active": True,
                "is_simulated": False,
            })
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_session_record(self, *, user_id: str, role: str, jti: str, expires_at: datetime, user_agent: str = "", ip: str | None = None) -> None:
        session = _open_session()
        try:
            set_rls_context(session, user_id=user_id, role=role)
            session.execute(
                text(
                    "INSERT INTO pulseroute.user_sessions (id, user_id, jti_hash, user_agent, ip_address, expires_at) "
                    "VALUES (:id, :uid, :jh, :ua, CAST(:ip AS inet), :exp)"
                ),
                {"id": uuid7(), "uid": user_id, "jh": _sha256_hex(jti), "ua": (user_agent or "")[:180], "ip": ip, "exp": expires_at},
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_session_and_audit(
        self,
        *,
        user_id: str,
        role: str,
        jti: str,
        expires_at: datetime,
        event_id: str,
        user_agent: str = "",
        ip: str | None = None,
    ) -> None:
        """Persist session and login success audit event in one atomic DB transaction."""
        session = _open_session()
        try:
            set_rls_context(session, user_id=user_id, role=role)
            session.execute(
                text(
                    "INSERT INTO pulseroute.user_sessions (id, user_id, jti_hash, user_agent, ip_address, expires_at) "
                    "VALUES (:id, :uid, :jh, :ua, CAST(:ip AS inet), :exp)"
                ),
                {"id": uuid7(), "uid": user_id, "jh": _sha256_hex(jti), "ua": (user_agent or "")[:180], "ip": ip, "exp": expires_at},
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.audit_logs "
                    "(id, event_id, event_type, action, outcome, actor_user_id, actor_role, "
                    "subject_user_id, resource_type, resource_id, ip_address, metadata_sanitized) "
                    "VALUES (:id, :ev, 'auth', 'login', 'success', :auid, :arole, :suid, 'session', :rid, CAST(:ip AS inet), '{}'::jsonb)"
                ),
                {
                    "id": uuid7(),
                    "ev": event_id,
                    "auid": user_id,
                    "arole": role,
                    "suid": user_id,
                    "rid": jti[:12],
                    "ip": ip,
                },
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def lookup_session_by_jti(self, jti: str) -> dict[str, Any] | None:
        session = _open_session()
        try:
            clear_rls_context(session)
            row = session.execute(
                text("SELECT * FROM pulseroute.auth_lookup_session_by_jti_hash(:jh)"),
                {"jh": _sha256_hex(jti)},
            ).mappings().first()
            session.commit()
            if not row:
                return None
            return dict(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def revoke_session_by_jti(self, *, user_id: str, role: str, jti: str, reason: str = "logout") -> None:
        session = _open_session()
        try:
            set_rls_context(session, user_id=user_id, role=role)
            session.execute(
                text(
                    "UPDATE pulseroute.user_sessions SET revoked_at = now(), revoke_reason = :r "
                    "WHERE jti_hash = :jh AND user_id = :uid AND revoked_at IS NULL"
                ),
                {"jh": _sha256_hex(jti), "uid": user_id, "r": reason},
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def change_password(self, *, user_id: str, role: str, new_password_hash: str) -> bool:
        session = _open_session()
        try:
            set_rls_context(session, user_id=user_id, role=role)
            ok = session.execute(
                text("SELECT pulseroute.auth_change_password(:uid, :pw)"),
                {"uid": user_id, "pw": new_password_hash},
            ).scalar()
            session.commit()
            return bool(ok)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Safe Audit Logging ---

    def record_audit(
        self,
        *,
        event_id: str,
        event_type: str,
        action: str,
        outcome: str,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        subject_user_id: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        session = _open_session()
        try:
            meta_json = json.dumps(metadata or {})
            if actor_user_id and actor_role:
                set_rls_context(session, user_id=actor_user_id, role=actor_role)
                session.execute(
                    text(
                        "INSERT INTO pulseroute.audit_logs "
                        "(id, event_id, event_type, action, outcome, actor_user_id, actor_role, "
                        "subject_user_id, resource_type, resource_id, ip_address, metadata_sanitized) "
                        "VALUES (:id, :ev, :et, :act, :out, :auid, :arole, :suid, :rt, :rid, CAST(:ip AS inet), CAST(:meta AS jsonb))"
                    ),
                    {
                        "id": uuid7(),
                        "ev": event_id,
                        "et": event_type,
                        "act": action,
                        "out": outcome,
                        "auid": actor_user_id,
                        "arole": actor_role,
                        "suid": subject_user_id,
                        "rt": resource_type,
                        "rid": resource_id,
                        "ip": ip_address,
                        "meta": meta_json,
                    },
                )
            elif event_type in ("auth", "rate_limit"):
                clear_rls_context(session)
                session.execute(
                    text(
                        "SELECT pulseroute.record_preauth_audit_event(:ev, :et, :act, :out, CAST(:ip AS inet), CAST(:meta AS jsonb))"
                    ),
                    {"ev": event_id, "et": event_type, "act": action, "out": outcome, "ip": ip_address, "meta": meta_json},
                )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_audit_logs(
        self,
        *,
        user: dict[str, Any],
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
        outcome: str | None = None,
        actor: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        clauses = ["1=1"]
        params: dict[str, Any] = {"lim": max(1, min(limit, 200)), "off": max(0, offset)}
        if action:
            clauses.append("action = :action")
            params["action"] = action
        if outcome:
            clauses.append("outcome = :outcome")
            params["outcome"] = outcome
        if actor:
            clauses.append("(actor_role ILIKE :actor OR CAST(actor_user_id AS text) ILIKE :actor)")
            params["actor"] = f"%{actor}%"
        if date_from:
            clauses.append("occurred_at >= CAST(:dfrom AS timestamptz)")
            params["dfrom"] = date_from
        if date_to:
            clauses.append("occurred_at <= CAST(:dto AS timestamptz)")
            params["dto"] = date_to
        if search:
            clauses.append("(event_type ILIKE :q OR action ILIKE :q OR COALESCE(resource_type,'') ILIKE :q OR COALESCE(resource_id,'') ILIKE :q)")
            params["q"] = f"%{search}%"
        where_sql = " AND ".join(clauses)

        session = _open_session()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            total = session.execute(text(f"SELECT count(*) FROM pulseroute.audit_logs WHERE {where_sql}"), params).scalar() or 0
            rows = session.execute(
                text(
                    f"SELECT event_id, occurred_at, event_type, action, outcome, actor_user_id, actor_role, "
                    f"resource_type, resource_id, ip_address::text, metadata_sanitized "
                    f"FROM pulseroute.audit_logs WHERE {where_sql} "
                    f"ORDER BY occurred_at DESC LIMIT :lim OFFSET :off"
                ),
                params,
            ).mappings().all()
            session.commit()
            return {
                "events": [project_audit_event({**dict(r), "occurred_at": r["occurred_at"].isoformat() if r["occurred_at"] else None}) for r in rows],
                "total": int(total),
                "limit": params["lim"],
                "offset": params["off"],
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Public Directory (safe allowlisted DTOs) ---

    def list_hospitals(self, *, search: str | None = None, speciality: str | None = None, include_operational: bool = False) -> list[dict[str, Any]]:
        session = _open_session()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text(
                    "SELECT h.id, h.legacy_id, h.name, h.district, r.code AS region_code, h.address, h.phone, "
                    "ST_Y(h.location::geometry) AS lat, ST_X(h.location::geometry) AS lng, "
                    "h.accreditation, h.verification_status, h.data_source, h.tier, "
                    "h.total_beds, h.available_beds, h.icu_total, h.icu_available, "
                    "h.er_capacity, h.er_available, h.ventilators_available, "
                    "h.doctors_on_duty, h.nurses_on_duty, h.specialists_on_duty AS specialists_available, "
                    "h.doctor_availability, h.acceptance_status, h.avg_response_mins, "
                    "h.operational_notes AS notes, h.is_simulated, h.last_capacity_updated_at, h.updated_at "
                    "FROM pulseroute.hospitals h JOIN pulseroute.regions r ON r.id = h.region_id "
                    "WHERE h.is_active = true ORDER BY h.name"
                )
            ).mappings().all()
            res_rows = session.execute(
                text("SELECT hospital_id, resource_type, label FROM pulseroute.hospital_resources ORDER BY label")
            ).mappings().all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        res_map: dict[Any, dict[str, list[str]]] = {}
        for rr in res_rows:
            bucket = res_map.setdefault(rr["hospital_id"], {"specialities": [], "facilities": [], "equipment": []})
            key = {"speciality": "specialities", "facility": "facilities", "equipment": "equipment"}.get(rr["resource_type"])
            if key:
                bucket[key].append(rr["label"])

        out = []
        for row in rows:
            b = res_map.get(row["id"], {"specialities": [], "facilities": [], "equipment": []})
            raw = {
                **dict(row),
                "id": row["legacy_id"] or str(row["id"]),
                **b,
                "last_capacity_updated_at": row["last_capacity_updated_at"].isoformat() if row["last_capacity_updated_at"] else None,
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            }
            if search:
                q = search.lower()
                if q not in raw["name"].lower() and q not in raw["district"].lower() and not any(q in s.lower() for s in raw["specialities"]):
                    continue
            if speciality:
                sp = speciality.lower()
                if not any(sp in s.lower() for s in raw["specialities"]):
                    continue
            out.append(project_hospital(raw, include_operational=include_operational))
        return out

    def list_doctors(self) -> list[dict[str, Any]]:
        session = _open_session()
        try:
            clear_rls_context(session)
            rows = session.execute(
                text(
                    "SELECT s.id, s.legacy_id, s.full_name AS name, s.speciality, "
                    "h.legacy_id AS hosp_legacy, s.hospital_id, h.name AS hospital_name, "
                    "s.experience_years, s.languages, s.availability_status AS availability, "
                    "s.qualification, s.rating, s.consultation_fee_inr, s.bio, s.is_simulated "
                    "FROM pulseroute.staff_profiles s JOIN pulseroute.hospitals h ON h.id = s.hospital_id "
                    "WHERE s.staff_type = 'doctor' AND h.is_active = true AND s.verification_status = 'verified' "
                    "ORDER BY s.full_name"
                )
            ).mappings().all()
            session.commit()
            return [
                project_doctor({
                    **dict(r),
                    "id": r["legacy_id"] or str(r["id"]),
                    "hospital_id": r["hosp_legacy"] or str(r["hospital_id"]),
                    "rating": float(r["rating"]) if r["rating"] is not None else None,
                    "consultation_fee": f"₹{r['consultation_fee_inr']:,.0f}" if r["consultation_fee_inr"] is not None else None,
                })
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Append-Only Consent Centre ---

    def list_consents(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = _open_session()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT id, legacy_id, user_id, purpose, scope, language, policy_version, event_type, channel, created_at "
                    "FROM pulseroute.consent_records WHERE user_id = :uid ORDER BY created_at DESC"
                ),
                {"uid": user["id"]},
            ).mappings().all()
            session.commit()
            events = [
                {
                    **dict(r),
                    "id": r["legacy_id"] or str(r["id"]),
                    "user_id": str(r["user_id"]),
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                }
                for r in rows
            ]
            return build_consent_summary(events)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def append_consent_event(
        self,
        *,
        user: dict[str, Any],
        purpose: str,
        scope: list[str],
        language: str = "en",
        policy_version: str = "v1",
        event_type: str = "granted",
        channel: str = "web_portal",
    ) -> dict[str, Any]:
        cid = uuid7()
        session = _open_session()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            session.execute(
                text(
                    "INSERT INTO pulseroute.consent_records "
                    "(id, user_id, purpose, scope, language, policy_version, event_type, channel) "
                    "VALUES (:id, :uid, :purpose, :scope, :lang, :pv, :et, :ch)"
                ),
                {
                    "id": cid,
                    "uid": user["id"],
                    "purpose": purpose,
                    "scope": scope,
                    "lang": language,
                    "pv": policy_version,
                    "et": event_type,
                    "ch": channel,
                },
            )
            session.commit()
            return project_consent_event({
                "id": str(cid),
                "user_id": user["id"],
                "purpose": purpose,
                "scope": scope,
                "language": language,
                "policy_version": policy_version,
                "event_type": event_type,
                "channel": channel,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Rate limiting buckets (PostgreSQL-backed without Redis) ---

    def check_and_increment_rate_limit(self, *, bucket_key: str, window_seconds: int, max_hits: int) -> bool:
        session = _open_session()
        try:
            set_rate_limit_context(session)
            row = session.execute(
                text(
                    "INSERT INTO pulseroute.rate_limit_buckets (bucket_key, window_start, hit_count, expires_at) "
                    "VALUES (:k, now(), 1, now() + make_interval(secs => :win)) "
                    "ON CONFLICT (bucket_key) DO UPDATE SET "
                    "  hit_count = CASE WHEN rate_limit_buckets.expires_at <= now() THEN 1 ELSE rate_limit_buckets.hit_count + 1 END, "
                    "  window_start = CASE WHEN rate_limit_buckets.expires_at <= now() THEN now() ELSE rate_limit_buckets.window_start END, "
                    "  expires_at = CASE WHEN rate_limit_buckets.expires_at <= now() THEN now() + make_interval(secs => :win) ELSE rate_limit_buckets.expires_at END "
                    "RETURNING hit_count"
                ),
                {"k": bucket_key, "win": window_seconds},
            ).scalar()
            session.commit()
            return int(row or 0) <= max_hits
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Saved Hospitals ---

    def get_saved_hospitals(self, *, user: dict[str, Any]) -> list[str]:
        session = _open_session()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT COALESCE(h.legacy_id, h.id::text) FROM pulseroute.saved_hospitals sh "
                    "JOIN pulseroute.hospitals h ON h.id = sh.hospital_id WHERE sh.user_id = :uid"
                ),
                {"uid": user["id"]},
            ).scalars().all()
            session.commit()
            return list(rows)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
