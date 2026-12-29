"""
PostgreSQL Repository for Batch 06 (`platform_support.py`).

Targets tables activated by Alembic revision `0009` (+ `consent_records`, `appointments`, `medication_reminders`):
- `pulseroute.user_preferences`
- `pulseroute.whatsapp_bindings` (stores encrypted placeholder phone + blind index; zero plaintext phones)
- `pulseroute.offline_sync_events` (idempotent `(user_id, idempotency_key)` replay; never dispatched)
- `pulseroute.feedback_entries` (owner create/read, platform_admin read)

Guarantees:
- Lazy `pr_app_rw` pooler engine with transaction-local `set_rls_context(...)`.
- Zero silent JSON fallback on database failure.
- WhatsApp `opt_in_status` stays `'not_connected'` until real Meta verification exists.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import get_session_factory, set_rls_context
from app.security.crypto import blind_index_value, encrypt_field

_DEFAULT_PREFS = {
    "preferred_language": "en",
    "font_scale": 1.0,
    "high_contrast": False,
    "reduced_motion": False,
    "voice_input_opt_in": False,
    "quiet_hours_start": None,
    "quiet_hours_end": None,
    "bypass_quiet_hours_emergency": True,
    "notification_categories": {
        "emergency": True, "appointments": True, "reminders": True, "family": True, "services": True,
    },
}


def _parse_hhmm(raw: str | None) -> time | None:
    if not raw or ":" not in raw:
        return None
    hh, mm = raw.split(":", 1)
    return time(int(hh), int(mm))


class PostgresPlatformSupportRepository:
    """Transaction-safe PostgreSQL persistence for Batch 06 (requires revision `0009`)."""

    # --- Preferences ---

    def get_preferences(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT preferred_language, font_scale, high_contrast, reduced_motion, "
                    "voice_input_opt_in, quiet_hours_start, quiet_hours_end, "
                    "bypass_quiet_hours_emergency, updated_at "
                    "FROM pulseroute.user_preferences WHERE user_id = :uid LIMIT 1"
                ),
                {"uid": user["id"]},
            ).mappings().first()
            session.commit()
            if not row:
                return dict(_DEFAULT_PREFS)
            return {
                "preferred_language": row["preferred_language"],
                "font_scale": float(row["font_scale"]),
                "high_contrast": bool(row["high_contrast"]),
                "reduced_motion": bool(row["reduced_motion"]),
                "voice_input_opt_in": bool(row["voice_input_opt_in"]),
                "quiet_hours_start": row["quiet_hours_start"].strftime("%H:%M") if row["quiet_hours_start"] else None,
                "quiet_hours_end": row["quiet_hours_end"].strftime("%H:%M") if row["quiet_hours_end"] else None,
                "bypass_quiet_hours_emergency": bool(row["bypass_quiet_hours_emergency"]),
                "notification_categories": dict(_DEFAULT_PREFS["notification_categories"]),
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_preferences(self, *, user: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
        curr = self.get_preferences(user=user)
        merged = {**curr, **updates}
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            session.execute(
                text(
                    "INSERT INTO pulseroute.user_preferences "
                    "(user_id, preferred_language, font_scale, high_contrast, reduced_motion, "
                    "voice_input_opt_in, quiet_hours_start, quiet_hours_end, bypass_quiet_hours_emergency, updated_at) "
                    "VALUES (:uid, :lang, :fs, :hc, :rm, :vi, :qs, :qe, :bq, now()) "
                    "ON CONFLICT (user_id) DO UPDATE SET "
                    "preferred_language = EXCLUDED.preferred_language, "
                    "font_scale = EXCLUDED.font_scale, "
                    "high_contrast = EXCLUDED.high_contrast, "
                    "reduced_motion = EXCLUDED.reduced_motion, "
                    "voice_input_opt_in = EXCLUDED.voice_input_opt_in, "
                    "quiet_hours_start = EXCLUDED.quiet_hours_start, "
                    "quiet_hours_end = EXCLUDED.quiet_hours_end, "
                    "bypass_quiet_hours_emergency = EXCLUDED.bypass_quiet_hours_emergency, "
                    "updated_at = now()"
                ),
                {
                    "uid": user["id"],
                    "lang": merged["preferred_language"],
                    "fs": Decimal(str(merged["font_scale"])).quantize(Decimal("0.01")),
                    "hc": bool(merged["high_contrast"]),
                    "rm": bool(merged["reduced_motion"]),
                    "vi": bool(merged["voice_input_opt_in"]),
                    "qs": _parse_hhmm(merged.get("quiet_hours_start")),
                    "qe": _parse_hhmm(merged.get("quiet_hours_end")),
                    "bq": bool(merged.get("bypass_quiet_hours_emergency", True)),
                },
            )
            session.commit()
            return merged
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- WhatsApp Readiness (Always `not_connected`, Zero PHI) ---

    def get_whatsapp_binding(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT opt_in_status, category_prefs_json, updated_at "
                    "FROM pulseroute.whatsapp_bindings WHERE user_id = :uid LIMIT 1"
                ),
                {"uid": user["id"]},
            ).mappings().first()
            session.commit()
            if not row:
                return {
                    "opt_in_status": "not_connected",
                    "category_prefs": {"emergency_status": False, "appointment_reminders": False, "service_updates": False},
                }
            return {
                "opt_in_status": row["opt_in_status"],
                "category_prefs": dict(row["category_prefs_json"] or {}),
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def save_whatsapp_prefs(
        self, *, user: dict[str, Any], consent_opt_in: bool, category_prefs: dict[str, bool]
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            cid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.consent_records "
                    "(id, user_id, purpose, scope, language, policy_version, event_type, channel) "
                    "VALUES (:id, :uid, 'whatsapp_alerts_readiness', :sc, 'en', 'v1', :ev, 'web_portal')"
                ),
                {
                    "id": cid,
                    "uid": user["id"],
                    "sc": [k for k, v in category_prefs.items() if v],
                    "ev": "granted" if consent_opt_in else "withdrawn",
                },
            )
            placeholder = user.get("phone") or f"unverified:{user['id']}"
            enc = encrypt_field(placeholder, aad=f"whatsapp_bindings:{user['id']}:phone_enc".encode("utf-8"))
            bidx = blind_index_value(placeholder, namespace="whatsapp_phone")
            session.execute(
                text(
                    "INSERT INTO pulseroute.whatsapp_bindings "
                    "(id, user_id, phone_enc, phone_bidx, opt_in_status, category_prefs_json, consent_record_id, updated_at) "
                    "VALUES (:id, :uid, :enc, :bidx, 'not_connected', CAST(:prefs AS jsonb), :cid, now()) "
                    "ON CONFLICT (user_id) DO UPDATE SET "
                    "opt_in_status = 'not_connected', "
                    "category_prefs_json = EXCLUDED.category_prefs_json, "
                    "consent_record_id = EXCLUDED.consent_record_id, "
                    "updated_at = now()"
                ),
                {
                    "id": uuid7(),
                    "uid": user["id"],
                    "enc": enc,
                    "bidx": bidx,
                    "prefs": json.dumps(category_prefs),
                    "cid": cid,
                },
            )
            session.commit()
            return {
                "opt_in_status": "not_connected",
                "consent_requested": consent_opt_in,
                "category_prefs": category_prefs,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Unified Internal Reminders ---

    def list_reminders(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            apts = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, s.full_name AS doctor_name, "
                    "a.display_time_legacy, a.scheduled_at "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "WHERE a.patient_id = :uid AND a.status NOT IN ('cancelled', 'completed', 'no_show') "
                    "ORDER BY a.scheduled_at LIMIT 50"
                ),
                {"uid": user["id"]},
            ).mappings().all()
            meds = session.execute(
                text(
                    "SELECT id::text, medication_name, schedule_time "
                    "FROM pulseroute.medication_reminders WHERE patient_id = :uid AND is_active = true LIMIT 50"
                ),
                {"uid": user["id"]},
            ).mappings().all()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        items = [
            {
                "id": f"REM-APT-{r['id']}",
                "kind": "appointment",
                "title": f"Appointment: {r['doctor_name']}",
                "when": r["display_time_legacy"] or (r["scheduled_at"].isoformat() if r["scheduled_at"] else None),
                "channel": "in_app",
                "external_sent": False,
            }
            for r in apts
        ]
        items.extend(
            {
                "id": f"REM-MED-{m['id']}",
                "kind": "medication",
                "title": f"Medication: {m['medication_name']}",
                "when": m["schedule_time"],
                "channel": "in_app",
                "external_sent": False,
            }
            for m in meds
        )
        return items

    # --- Offline Sync Events (Idempotent Replay; Never Dispatched) ---

    def list_offline_sync_events(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT id::text, user_id::text, client_device_id, idempotency_key, "
                    "entity_type, sync_status, received_at "
                    "FROM pulseroute.offline_sync_events ORDER BY received_at DESC LIMIT 50"
                )
            ).mappings().all()
            session.commit()
            return [
                {
                    **dict(r),
                    "received_at": r["received_at"].isoformat() if r["received_at"] else None,
                    "note": "Received by server queue. NOT dispatched or hospital-confirmed.",
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def sync_offline_event(
        self,
        *,
        user: dict[str, Any],
        client_device_id: str,
        idempotency_key: str,
        entity_type: str,
    ) -> tuple[dict[str, Any], bool]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            dup = session.execute(
                text(
                    "SELECT id::text, user_id::text, client_device_id, idempotency_key, "
                    "entity_type, sync_status, received_at "
                    "FROM pulseroute.offline_sync_events "
                    "WHERE user_id = :uid AND idempotency_key = :ik LIMIT 1"
                ),
                {"uid": user["id"], "ik": idempotency_key},
            ).mappings().first()
            if dup:
                session.commit()
                return {
                    **dict(dup),
                    "received_at": dup["received_at"].isoformat() if dup["received_at"] else None,
                    "note": "Received by server queue. NOT dispatched or hospital-confirmed.",
                }, True

            eid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.offline_sync_events "
                    "(id, user_id, client_device_id, idempotency_key, entity_type, sync_status) "
                    "VALUES (:id, :uid, :dev, :ik, :et, 'sent')"
                ),
                {"id": eid, "uid": user["id"], "dev": client_device_id, "ik": idempotency_key, "et": entity_type},
            )
            session.commit()
            return {
                "id": str(eid),
                "user_id": user["id"],
                "client_device_id": client_device_id,
                "idempotency_key": idempotency_key,
                "entity_type": entity_type,
                "sync_status": "sent",
                "received_at": datetime.now(timezone.utc).isoformat(),
                "note": "Received by server queue. NOT dispatched or hospital-confirmed.",
            }, False
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Feedback & Safety Flags ---

    def list_feedback(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT id::text, user_id::text, target_type, target_id::text, "
                    "rating, comment, is_safety_flag, created_at "
                    "FROM pulseroute.feedback_entries ORDER BY created_at DESC LIMIT 100"
                )
            ).mappings().all()
            session.commit()
            return [
                {**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else None}
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def submit_feedback(
        self,
        *,
        user: dict[str, Any],
        target_type: str,
        target_id: str,
        rating: int,
        comment: str,
        is_safety_flag: bool,
    ) -> dict[str, Any]:
        # `feedback_entries.target_type` excludes `'platform'`; normalize cleanly to `'hospital'`
        db_target_type = target_type if target_type != "platform" else "hospital"
        try:
            db_target_id = uuid.UUID(target_id)
        except ValueError:
            db_target_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"pulseroute:{target_type}:{target_id}")
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            fid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.feedback_entries "
                    "(id, user_id, target_type, target_id, rating, comment, is_safety_flag) "
                    "VALUES (:id, :uid, :tt, :tid, :rt, :cm, :sf)"
                ),
                {
                    "id": fid,
                    "uid": user["id"],
                    "tt": db_target_type,
                    "tid": db_target_id,
                    "rt": int(rating),
                    "cm": comment.strip(),
                    "sf": bool(is_safety_flag),
                },
            )
            session.commit()
            return {
                "id": str(fid),
                "user_id": user["id"],
                "target_type": db_target_type,
                "target_id": str(db_target_id),
                "rating": int(rating),
                "comment": comment.strip(),
                "is_safety_flag": bool(is_safety_flag),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
