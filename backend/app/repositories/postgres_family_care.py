"""
PostgreSQL Repository for Batch 04 — ALL 16+ endpoints covered with exact schema column parity.

Targets: `family_circles`, `family_memberships`, `family_permissions`, `medical_documents`,
`patient_profiles`, `consultations`, `appointments`, `prescriptions`, `qr_tokens`,
`er_handover_packets`, `consent_records`, `notifications`, `emergency_requests`.

Guarantees:
- Lazy `pr_app_rw` pooler engine with transaction-local `set_rls_context(...)`.
- Zero silent JSON fallback on database failure.
- Stores ONLY SHA-256 token digests (`token_hash`, `invite_token_hash`).
- Blind-indexed contact lookup via `blind_index_value`.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import get_session_factory, set_rls_context
from app.security.crypto import blind_index_value, decrypt_field

PRIVATE_DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "private_documents"


def _doc_row_to_dict(r: Any) -> dict[str, Any]:
    return {
        "id": r["legacy_id"] or str(r["id"]),
        "patient_id": str(r["patient_id"]),
        "title": r["original_filename"],
        "category": r["category"],
        "document_date": r["uploaded_at"].date().isoformat() if r["uploaded_at"] else None,
        "provider_name": "PostgreSQL Metadata",
        "mime_type": r["mime_type"],
        "size_bytes": r["size_bytes"] or 0,
        "has_file": bool(r["object_storage_key"]),
        "sha256_checksum": r["sha256_checksum"],
        "shared_with_family": bool(r["shared_with_family"]) if "shared_with_family" in r else False,
        "archived": bool(r["archived_at"]) if "archived_at" in r else False,
        "archived_at": r["archived_at"].isoformat() if "archived_at" in r and r["archived_at"] else None,
        "source_type": r["source_type"] if "source_type" in r else "patient_uploaded",
        "verification_status": r["verification_status"] if "verification_status" in r else "patient_entered",
        "is_simulated": bool(r["is_simulated"]),
        "created_at": r["uploaded_at"].isoformat() if r["uploaded_at"] else None,
    }


class PostgresFamilyCareRepository:
    """Complete transaction-safe PostgreSQL repository for `family_care.py`."""

    # --- Family Circle ---

    def ensure_circle(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id::text, owner_patient_id::text, created_at "
                    "FROM pulseroute.family_circles WHERE owner_patient_id = :uid LIMIT 1"
                ),
                {"uid": user["id"]},
            ).mappings().first()
            if not row:
                cid = uuid7()
                session.execute(
                    text("INSERT INTO pulseroute.family_circles (id, owner_patient_id) VALUES (:id, :uid)"),
                    {"id": cid, "uid": user["id"]},
                )
                row = session.execute(
                    text("SELECT id::text, owner_patient_id::text, created_at FROM pulseroute.family_circles WHERE id = :id"),
                    {"id": cid},
                ).mappings().first()
            session.commit()
            return {
                "id": row["id"],
                "owner_patient_id": row["owner_patient_id"],
                "name": f"{user.get('name', 'Member')}'s Family Circle",
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def invite_member(
        self,
        *,
        user: dict[str, Any],
        email: str,
        relationship: str,
        invite_token_hash: str,
        initial_scopes: list[str],
    ) -> dict[str, Any]:
        circle = self.ensure_circle(user=user)
        contact_bidx = blind_index_value(email.strip().lower(), namespace="family_invite_email")
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            dup = session.execute(
                text(
                    "SELECT 1 FROM pulseroute.family_memberships "
                    "WHERE circle_id = :cid AND invited_contact_bidx = :bidx "
                    "AND status IN ('invited', 'active') LIMIT 1"
                ),
                {"cid": circle["id"], "bidx": contact_bidx},
            ).first()
            if dup:
                raise RuntimeError("An active or pending invitation already exists for this email.")

            target_uid = session.execute(
                text("SELECT id FROM pulseroute.users WHERE lower(email::text) = lower(:em) LIMIT 1"),
                {"em": email.strip()},
            ).scalar()
            mid = uuid7()
            now = datetime.now(timezone.utc)
            exp = now + timedelta(days=7)
            session.execute(
                text(
                    "INSERT INTO pulseroute.family_memberships "
                    "(id, circle_id, member_user_id, invited_contact_bidx, relationship, "
                    "invite_token_hash, invite_expires_at, status) "
                    "VALUES (:id, :cid, :muid, :bidx, :rel, :th, :exp, 'invited')"
                ),
                {
                    "id": mid,
                    "cid": circle["id"],
                    "muid": target_uid,
                    "bidx": contact_bidx,
                    "rel": relationship.strip(),
                    "th": invite_token_hash,
                    "exp": exp,
                },
            )
            _cat_map = {
                "emergency_status": "emergency_alerts",
                "ambulance_tracking": "live_location",
                "hospital_destination": "emergency_alerts",
                "appointments": "appointments",
                "medical_records": "records_read",
                "medication_reminders": "medical_summary",
                "recovery_updates": "medical_summary",
                "emergency_notifications": "emergency_alerts",
            }
            for sc in sorted({_cat_map.get(s) for s in initial_scopes if _cat_map.get(s)}):
                session.execute(
                    text(
                        "INSERT INTO pulseroute.family_permissions "
                        "(id, membership_id, permission_category, granted, granted_at) "
                        "VALUES (:id, :mid, :cat, true, now()) ON CONFLICT DO NOTHING"
                    ),
                    {"id": uuid7(), "mid": mid, "cat": sc},
                )
            session.commit()
            return {
                "id": str(mid),
                "circle_id": circle["id"],
                "owner_patient_id": user["id"],
                "invited_email": email.strip().lower(),
                "member_user_id": str(target_uid) if target_uid else None,
                "relationship": relationship.strip(),
                "invite_expires_at": exp.isoformat(),
                "status": "invited",
                "created_at": now.isoformat(),
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def respond_invitation(self, *, user: dict[str, Any], membership_id: str, decision: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id, circle_id::text, member_user_id::text, relationship, status, invite_expires_at "
                    "FROM pulseroute.family_memberships WHERE id::text = :id FOR UPDATE"
                ),
                {"id": membership_id},
            ).mappings().first()
            if not row:
                raise LookupError("Invitation not found.")
            if row["member_user_id"] and row["member_user_id"] != str(user["id"]):
                raise PermissionError("Only the invited independent account may respond.")
            if row["status"] != "invited":
                raise RuntimeError(f"Invitation is already {row['status']}.")
            if row["invite_expires_at"] and row["invite_expires_at"] <= datetime.now(timezone.utc):
                raise RuntimeError("Invitation has expired.")
            new_status = "active" if decision == "accept" else "revoked"
            session.execute(
                text(
                    "UPDATE pulseroute.family_memberships "
                    "SET status = :st, member_user_id = :uid, revoked_at = CASE WHEN :st = 'revoked' THEN now() ELSE NULL END "
                    "WHERE id = :id"
                ),
                {"id": row["id"], "st": new_status, "uid": user["id"]},
            )
            session.commit()
            return {"id": str(row["id"]), "circle_id": row["circle_id"], "status": "active" if decision == "accept" else "declined"}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_permissions(self, *, user: dict[str, Any], membership_id: str, updates: list[dict[str, Any]]) -> dict[str, Any]:
        _cat_map = {
            "emergency_status": "emergency_alerts",
            "ambulance_tracking": "live_location",
            "hospital_destination": "emergency_alerts",
            "appointments": "appointments",
            "medical_records": "records_read",
            "medication_reminders": "medical_summary",
            "recovery_updates": "medical_summary",
            "emergency_notifications": "emergency_alerts",
        }
        now = datetime.now(timezone.utc)
        for item in updates:
            cat = _cat_map.get(item["scope"], "emergency_alerts")
            exp = now + timedelta(hours=int(item["expires_hours"])) if item.get("expires_hours") else None
            self.set_permission(user=user, membership_id=membership_id, category=cat, granted=bool(item["granted"]), expires_at=exp)
        return {"id": membership_id, "updated_scopes": [u["scope"] for u in updates]}

    def set_permission(
        self, *, user: dict[str, Any], membership_id: str, category: str, granted: bool, expires_at: datetime | None
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            now = datetime.now(timezone.utc)
            session.execute(
                text(
                    "INSERT INTO pulseroute.family_permissions "
                    "(id, membership_id, permission_category, granted, granted_at, expires_at, revoked_at) "
                    "VALUES (:id, :mid, :cat, :g, :ga, :ea, :ra) "
                    "ON CONFLICT (membership_id, permission_category) DO UPDATE SET "
                    "granted = EXCLUDED.granted, granted_at = EXCLUDED.granted_at, "
                    "expires_at = EXCLUDED.expires_at, revoked_at = EXCLUDED.revoked_at"
                ),
                {
                    "id": uuid7(),
                    "mid": membership_id,
                    "cat": category,
                    "g": granted,
                    "ga": now if granted else None,
                    "ea": expires_at if granted else None,
                    "ra": None if granted else now,
                },
            )
            session.execute(
                text(
                    "INSERT INTO pulseroute.consent_records "
                    "(id, user_id, purpose, scope, language, policy_version, event_type, channel) "
                    "VALUES (:id, :uid, :purpose, :scope, 'en', 'v1', :ev, 'family_circle')"
                ),
                {
                    "id": uuid7(),
                    "uid": user["id"],
                    "purpose": f"family_circle:{category}",
                    "scope": [category, f"member:{membership_id}"],
                    "ev": "granted" if granted else "withdrawn",
                },
            )
            session.commit()
            return {"membership_id": membership_id, "category": category, "granted": granted}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def remove_member(self, *, user: dict[str, Any], membership_id: str) -> None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT m.id, c.owner_patient_id::text "
                    "FROM pulseroute.family_memberships m "
                    "JOIN pulseroute.family_circles c ON c.id = m.circle_id "
                    "WHERE m.id::text = :id FOR UPDATE OF m"
                ),
                {"id": membership_id},
            ).first()
            if not row:
                raise LookupError("Family membership not found.")
            if user["role"] != "platform_admin" and str(row[1]) != str(user["id"]):
                raise PermissionError("Only the circle owner may remove members.")
            session.execute(
                text("UPDATE pulseroute.family_memberships SET status = 'revoked', revoked_at = now() WHERE id = :id"),
                {"id": row[0]},
            )
            session.execute(
                text("UPDATE pulseroute.family_permissions SET granted = false, revoked_at = now() WHERE membership_id = :id"),
                {"id": row[0]},
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def leave_circle(self, *, user: dict[str, Any], circle_id: str) -> None:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id FROM pulseroute.family_memberships "
                    "WHERE circle_id::text = :cid AND member_user_id = :uid AND status = 'active' LIMIT 1"
                ),
                {"cid": circle_id, "uid": user["id"]},
            ).first()
            if not row:
                raise LookupError("Active membership in this circle not found.")
            # Revoking membership immediately terminates access under 0013 (m.status = 'active')
            # and 0011 blocks self-reactivation. Do not attempt owner-only family_permissions UPDATE.
            session.execute(
                text("UPDATE pulseroute.family_memberships SET status = 'revoked', revoked_at = now() WHERE id = :id"),
                {"id": row[0]},
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def family_dashboard(self, *, user: dict[str, Any], available_scopes: list[str]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            circle = session.execute(
                text("SELECT id::text, owner_patient_id::text, created_at FROM pulseroute.family_circles WHERE owner_patient_id = :uid LIMIT 1"),
                {"uid": user["id"]},
            ).mappings().first()
            own_members = []
            if circle:
                rows = session.execute(
                    text(
                        "SELECT id::text, circle_id::text, member_user_id::text, relationship, status, "
                        "invite_expires_at, revoked_at, created_at "
                        "FROM pulseroute.family_memberships WHERE circle_id = :cid ORDER BY created_at DESC"
                    ),
                    {"cid": circle["id"]},
                ).mappings().all()
                own_members = [
                    {**dict(r), "invite_expires_at": r["invite_expires_at"].isoformat() if r["invite_expires_at"] else None, "created_at": r["created_at"].isoformat() if r["created_at"] else None}
                    for r in rows
                ]
            inv_rows = session.execute(
                text(
                    "SELECT id::text, circle_id::text, relationship, status, invite_expires_at "
                    "FROM pulseroute.family_memberships WHERE member_user_id = :uid AND status = 'invited'"
                ),
                {"uid": user["id"]},
            ).mappings().all()
            shared_rows = session.execute(
                text(
                    "SELECT m.id::text AS membership_id, m.circle_id::text, m.relationship "
                    "FROM pulseroute.family_memberships m "
                    "WHERE m.member_user_id = :uid AND m.status = 'active'"
                ),
                {"uid": user["id"]},
            ).mappings().all()
            shared_with_me = []
            for r in shared_rows:
                perm_rows = session.execute(
                    text(
                        "SELECT permission_category FROM pulseroute.family_permissions "
                        "WHERE membership_id = CAST(:mid AS uuid) "
                        "AND granted = true AND revoked_at IS NULL "
                        "AND (expires_at IS NULL OR expires_at > now()) "
                        "ORDER BY permission_category"
                    ),
                    {"mid": r["membership_id"]},
                ).all()
                shared_with_me.append(
                    {
                        "circle_id": r["circle_id"],
                        "owner_name": "Circle Owner",
                        "relationship": r["relationship"],
                        "active_scopes": [p[0] for p in perm_rows],
                    }
                )
            session.commit()
            return {
                "own_circle": {"id": circle["id"], "owner_patient_id": circle["owner_patient_id"], "name": f"{user.get('name', 'Member')}'s Family Circle"} if circle else None,
                "own_members": own_members,
                "pending_invitations": [{**dict(r), "invite_expires_at": r["invite_expires_at"].isoformat() if r["invite_expires_at"] else None} for r in inv_rows],
                "shared_with_me": shared_with_me,
                "available_scopes": available_scopes,
                "guardianship_notice": "Independent adult accounts only. Minor/dependent guardianship verification is not yet enabled.",
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Medical Documents (Metadata + Private File Reference) ---

    def list_documents_meta(
        self,
        *,
        user: dict[str, Any],
        category: str | None = None,
        q: str | None = None,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            sql = (
                "SELECT id, legacy_id, patient_id, original_filename, category, object_storage_key, "
                "mime_type, size_bytes, sha256_checksum, shared_with_family, archived_at, "
                "source_type, verification_status, uploaded_at, is_simulated "
                "FROM pulseroute.medical_documents WHERE 1=1"
            )
            params: dict[str, Any] = {}
            if not include_archived:
                sql += " AND archived_at IS NULL"
            if category:
                sql += " AND lower(category) = lower(:cat)"
                params["cat"] = category
            if q:
                sql += " AND (lower(original_filename) LIKE :q OR lower(category) LIKE :q)"
                params["q"] = f"%{q.lower()}%"
            sql += " ORDER BY uploaded_at DESC LIMIT 100"
            rows = session.execute(text(sql), params).mappings().all()
            session.commit()
            return [_doc_row_to_dict(r) for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_document_meta(
        self,
        *,
        user: dict[str, Any],
        title: str,
        category: str,
        shared_with_family: bool = False,
        storage_key: str | None = None,
        mime_type: str | None = None,
        size_bytes: int = 0,
        sha256_checksum: str | None = None,
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            did = uuid7()
            lid = f"DOC-{str(did).split('-')[0][:8].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.medical_documents "
                    "(id, legacy_id, patient_id, original_filename, category, object_storage_key, "
                    "mime_type, size_bytes, sha256_checksum, malware_scan_status, shared_with_family, is_simulated) "
                    "VALUES (:id, :lid, :uid, :fn, :cat, :sk, :mt, :sb, :sha, 'simulated', :swf, true)"
                ),
                {
                    "id": did,
                    "lid": lid,
                    "uid": user["id"],
                    "fn": title.strip()[:160],
                    "cat": category,
                    "sk": storage_key,
                    "mt": mime_type,
                    "sb": size_bytes,
                    "sha": sha256_checksum,
                    "swf": bool(shared_with_family),
                },
            )
            row = session.execute(
                text(
                    "SELECT id, legacy_id, patient_id, original_filename, category, object_storage_key, "
                    "mime_type, size_bytes, sha256_checksum, shared_with_family, archived_at, "
                    "source_type, verification_status, uploaded_at, is_simulated "
                    "FROM pulseroute.medical_documents WHERE id = :id"
                ),
                {"id": did},
            ).mappings().first()
            session.commit()
            return _doc_row_to_dict(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def patch_document(
        self,
        *,
        user: dict[str, Any],
        doc_id: str,
        shared_with_family: bool | None = None,
        archived: bool | None = None,
    ) -> dict[str, Any]:
        """Persist sharing & archival atomically, owner-only, with append-only consent audit."""
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id, legacy_id, patient_id, shared_with_family, archived_at "
                    "FROM pulseroute.medical_documents "
                    "WHERE legacy_id = :d OR id::text = :d FOR UPDATE"
                ),
                {"d": doc_id},
            ).mappings().first()
            if not row:
                raise LookupError("Document not found.")
            if str(row["patient_id"]) != str(user["id"]):
                raise PermissionError("Only the document owner may modify sharing or archival.")

            new_shared = row["shared_with_family"] if shared_with_family is None else bool(shared_with_family)
            if archived is None:
                new_archived_at = row["archived_at"]
            elif archived:
                new_archived_at = row["archived_at"] or datetime.now(timezone.utc)
            else:
                new_archived_at = None

            session.execute(
                text(
                    "UPDATE pulseroute.medical_documents "
                    "SET shared_with_family = :swf, archived_at = :aa "
                    "WHERE id = :id"
                ),
                {"id": row["id"], "swf": new_shared, "aa": new_archived_at},
            )
            if shared_with_family is not None and new_shared != bool(row["shared_with_family"]):
                session.execute(
                    text(
                        "INSERT INTO pulseroute.consent_records "
                        "(id, user_id, purpose, scope, language, policy_version, event_type, channel) "
                        "VALUES (:id, :uid, 'medical_document_family_sharing', :sc, 'en', 'v1', :ev, 'web_portal')"
                    ),
                    {
                        "id": uuid7(),
                        "uid": user["id"],
                        "sc": [f"document:{row['legacy_id'] or row['id']}", "records_read"],
                        "ev": "granted" if new_shared else "withdrawn",
                    },
                )
            fresh = session.execute(
                text(
                    "SELECT id, legacy_id, patient_id, original_filename, category, object_storage_key, "
                    "mime_type, size_bytes, sha256_checksum, shared_with_family, archived_at, "
                    "source_type, verification_status, uploaded_at, is_simulated "
                    "FROM pulseroute.medical_documents WHERE id = :id"
                ),
                {"id": row["id"]},
            ).mappings().first()
            session.commit()
            return _doc_row_to_dict(fresh)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def publish_hospital_document(
        self,
        *,
        user: dict[str, Any],
        patient_id: str,
        title: str,
        category: str,
        hospital_name: str,
    ) -> dict[str, Any]:
        """Clinician/hospital_admin publishes a simulated report directly into patient's records."""
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            did = uuid7()
            lid = f"HDOC-{str(did).split('-')[0][:8].upper()}"
            safe_fn = title.strip()[:160]
            session.execute(
                text(
                    "INSERT INTO pulseroute.medical_documents "
                    "(id, legacy_id, patient_id, original_filename, category, malware_scan_status, "
                    "shared_with_family, source_type, verification_status, is_simulated) "
                    "VALUES (:id, :lid, :pid, :fn, :cat, 'simulated', false, 'hospital_published', 'hospital_published_simulated', true)"
                ),
                {"id": did, "lid": lid, "pid": patient_id, "fn": safe_fn, "cat": category},
            )
            hosp_id = user.get("hospital_id")
            if user["role"] == "platform_admin" or (user["role"] == "hospital_admin" and hosp_id):
                session.execute(
                    text(
                        "INSERT INTO pulseroute.notifications "
                        "(id, recipient_user_id, recipient_role, hospital_id, channel, title, message, severity, is_simulated) "
                        "VALUES (:id, :pid, 'patient', :hid, 'in_app', :t, :m, 'info', true)"
                    ),
                    {
                        "id": uuid7(),
                        "pid": patient_id,
                        "hid": hosp_id,
                        "t": f"New Hospital Report: {safe_fn[:80]}",
                        "m": f"Published by {hospital_name.strip()} (Simulated). View in Medical Records.",
                    },
                )
            session.commit()
            return {
                "id": str(did),
                "legacy_id": lid,
                "patient_id": patient_id,
                "original_filename": safe_fn,
                "category": category,
                "mime_type": None,
                "size_bytes": None,
                "sha256_checksum": None,
                "shared_with_family": False,
                "archived_at": None,
                "source_type": "hospital_published",
                "verification_status": "hospital_published_simulated",
                "is_simulated": True,
                "simulation_disclosure": "Simulated hospital-published report — no live HMIS connected.",
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_document_for_download(self, *, user: dict[str, Any], doc_id: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT id, legacy_id, patient_id::text, original_filename, object_storage_key, "
                    "mime_type, shared_with_family, archived_at "
                    "FROM pulseroute.medical_documents WHERE legacy_id = :d OR id::text = :d LIMIT 1"
                ),
                {"d": doc_id},
            ).mappings().first()
            session.commit()
            if not row:
                raise LookupError("Medical document not found or access denied.")
            is_owner = row["patient_id"] == str(user["id"])
            is_consented_caregiver = (
                user["role"] == "family_caregiver"
                and bool(row["shared_with_family"])
                and row["archived_at"] is None
            )
            # Row visibility is already enforced by PostgreSQL RLS (0004 + 0013);
            # block unconditional platform_admin bypass and non-shared/archived caregiver downloads.
            if not (is_owner or is_consented_caregiver):
                raise PermissionError("Not authorized to download this document.")
            return dict(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Health Profile ---

    def get_health_profile(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text(
                    "SELECT blood_group, allergies, conditions, current_medications "
                    "FROM pulseroute.patient_profiles WHERE user_id = :uid LIMIT 1"
                ),
                {"uid": user["id"]},
            ).mappings().first()
            session.commit()
            if not row:
                return {"blood_group": "", "allergies": [], "conditions": [], "medications": [], "emergency_contacts": [], "accessibility_requirements": [], "data_provenance": "patient_entered", "provider_verified": False}
            return {
                "blood_group": row["blood_group"] or "",
                "allergies": list(row["allergies"] or []),
                "conditions": list(row["conditions"] or []),
                "medications": list(row["current_medications"] or []),
                "emergency_contacts": [],
                "accessibility_requirements": [],
                "data_provenance": "patient_entered",
                "provider_verified": False,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_health_profile(self, *, user: dict[str, Any], updates: dict[str, Any]) -> list[str]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            curr = session.execute(
                text("SELECT id, blood_group, allergies, conditions, current_medications FROM pulseroute.patient_profiles WHERE user_id = :uid LIMIT 1"),
                {"uid": user["id"]},
            ).mappings().first()
            bg = updates.get("blood_group", curr["blood_group"] if curr else None)
            alg = updates.get("allergies", list(curr["allergies"]) if curr and curr["allergies"] else [])
            cond = updates.get("conditions", list(curr["conditions"]) if curr and curr["conditions"] else [])
            meds = updates.get("medications", list(curr["current_medications"]) if curr and curr["current_medications"] else [])
            if curr:
                session.execute(
                    text(
                        "UPDATE pulseroute.patient_profiles "
                        "SET blood_group = :bg, allergies = :alg, conditions = :cond, current_medications = :meds, updated_at = now() "
                        "WHERE id = :id"
                    ),
                    {"id": curr["id"], "bg": bg, "alg": alg, "cond": cond, "meds": meds},
                )
            else:
                session.execute(
                    text(
                        "INSERT INTO pulseroute.patient_profiles (id, user_id, blood_group, allergies, conditions, current_medications) "
                        "VALUES (:id, :uid, :bg, :alg, :cond, :meds)"
                    ),
                    {"id": uuid7(), "uid": user["id"], "bg": bg, "alg": alg, "cond": cond, "meds": meds},
                )
            session.commit()
            return list(updates.keys())
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Consultations ---

    def list_care_consultations(self, *, user: dict[str, Any]) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            cons = session.execute(
                text(
                    "SELECT COALESCE(c.legacy_id, c.id::text) AS id, s.full_name AS doctor_name, "
                    "h.name AS hospital_name, c.reason, c.preferred_time_label AS preferred_time, c.status, c.is_simulated "
                    "FROM pulseroute.consultations c "
                    "JOIN pulseroute.staff_profiles s ON s.id = c.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = c.hospital_id ORDER BY c.created_at DESC LIMIT 50"
                )
            ).mappings().all()
            apts = session.execute(
                text(
                    "SELECT COALESCE(a.legacy_id, a.id::text) AS id, s.full_name AS doctor_name, "
                    "h.name AS hospital_name, a.display_time_legacy AS date_time, a.mode, a.status, a.notes, a.is_simulated "
                    "FROM pulseroute.appointments a "
                    "JOIN pulseroute.staff_profiles s ON s.id = a.staff_id "
                    "JOIN pulseroute.hospitals h ON h.id = a.hospital_id ORDER BY a.created_at DESC LIMIT 50"
                )
            ).mappings().all()
            rxs = session.execute(
                text(
                    "SELECT COALESCE(legacy_id, id::text) AS id, doctor_name_snapshot AS doctor_name, "
                    "hospital_name_snapshot AS hospital_name, issued_date, summary, is_simulated "
                    "FROM pulseroute.prescriptions ORDER BY created_at DESC LIMIT 50"
                )
            ).mappings().all()
            docs = session.execute(
                text(
                    "SELECT id, legacy_id, patient_id, original_filename, category, object_storage_key, "
                    "mime_type, size_bytes, sha256_checksum, shared_with_family, archived_at, "
                    "source_type, verification_status, uploaded_at, is_simulated "
                    "FROM pulseroute.medical_documents ORDER BY uploaded_at DESC LIMIT 50"
                )
            ).mappings().all()
            session.commit()
            return {
                "consultations": [dict(c) for c in cons],
                "appointments": [dict(a) for a in apts],
                "related_prescriptions": [{**dict(r), "date": r["issued_date"].isoformat() if r["issued_date"] else None} for r in rxs],
                "related_documents": [_doc_row_to_dict(d) for d in docs],
                "is_simulated": True,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- PULSE PASS ---

    def create_qr_token(self, *, user: dict[str, Any], token_hash: str, allowed_scopes: list[str], expires_at: datetime) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            pid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.qr_tokens (id, patient_id, token_hash, allowed_scope, expires_at, scan_count) "
                    "VALUES (:id, :uid, :th, :sc, :ea, 0)"
                ),
                {"id": pid, "uid": user["id"], "th": token_hash, "sc": allowed_scopes, "ea": expires_at},
            )
            session.commit()
            return {"id": str(pid), "patient_id": user["id"], "allowed_scopes": allowed_scopes, "expires_at": expires_at.isoformat(), "revoked_at": None, "scan_count": 0}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_qr_tokens(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text("SELECT id::text, allowed_scope, expires_at, revoked_at, last_scanned_at, scan_count, created_at FROM pulseroute.qr_tokens ORDER BY created_at DESC LIMIT 50")
            ).mappings().all()
            session.commit()
            return [
                {
                    "id": r["id"],
                    "allowed_scopes": list(r["allowed_scope"] or []),
                    "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
                    "revoked_at": r["revoked_at"].isoformat() if r["revoked_at"] else None,
                    "last_scanned_at": r["last_scanned_at"].isoformat() if r["last_scanned_at"] else None,
                    "scan_count": r["scan_count"],
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def revoke_qr_token(self, *, user: dict[str, Any], pass_id: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            now = datetime.now(timezone.utc)
            res = session.execute(
                text("UPDATE pulseroute.qr_tokens SET revoked_at = :now WHERE id::text = :id AND revoked_at IS NULL"),
                {"id": pass_id, "now": now},
            )
            if not res.rowcount:
                raise LookupError("Pass not found or already revoked.")
            session.commit()
            return {"ok": True, "pass_id": pass_id, "revoked_at": now.isoformat()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def resolve_qr_token(self, *, user: dict[str, Any], token_hash: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            row = session.execute(
                text("SELECT id, patient_id::text, allowed_scope, expires_at, revoked_at FROM pulseroute.qr_tokens WHERE token_hash = :th FOR UPDATE"),
                {"th": token_hash},
            ).mappings().first()
            if not row:
                raise LookupError("Invalid or unrecognized pass token.")
            if row["revoked_at"] is not None:
                raise RuntimeError("This PULSE PASS has been revoked.")
            if row["expires_at"] <= datetime.now(timezone.utc):
                raise RuntimeError("This PULSE PASS has expired.")
            session.execute(
                text("UPDATE pulseroute.qr_tokens SET scan_count = scan_count + 1, last_scanned_at = now() WHERE id = :id"),
                {"id": row["id"]},
            )
            session.commit()
            return {"pass_id": str(row["id"]), "patient_id": row["patient_id"], "allowed_scopes": list(row["allowed_scope"] or []), "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def resolve_public_qr_pass(self, *, token_hash: str) -> dict[str, Any]:
        """
        Resolve a public Emergency Health QR Pass via narrow SECURITY DEFINER RPC (migration 0017).
        Preserves FORCE RLS, consent scope filtering, expiry, revocation & anonymous audit logging.
        """
        session = get_session_factory()()
        try:
            res = session.execute(
                text("SELECT pulseroute.resolve_public_qr_pass(:th)"),
                {"th": token_hash},
            ).scalar()
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        if not isinstance(res, dict) or res.get("status") != "ok":
            raise LookupError("This Emergency Health QR Pass is invalid or no longer active.")

        shared_data: dict[str, Any] = dict(res.get("shared_data") or {})
        allowed_scopes = list(res.get("allowed_scopes") or [])

        if "emergency_contacts" in allowed_scopes:
            contacts: list[dict[str, str]] = []
            seen_phones: set[str] = set()

            def _try_decrypt_hex(hex_val: str | None, aad_str: str) -> str | None:
                if not hex_val:
                    return None
                try:
                    raw = bytes.fromhex(hex_val)
                    return decrypt_field(raw, aad=aad_str)
                except Exception:
                    return None

            # Authorized Family Circle contacts first
            for fc in (res.get("family_contacts_enc") or []):
                phone = _try_decrypt_hex(fc.get("phone_enc_hex"), f"users.phone:{fc.get('member_user_id')}")
                if not phone:
                    continue
                digits = re.sub(r"\D+", "", phone)
                if not digits or digits in seen_phones:
                    continue
                seen_phones.add(digits)
                contacts.append({
                    "name": str(fc.get("name") or "Authorized Family Contact"),
                    "relation": str(fc.get("relation") or "Family Member"),
                    "phone": phone,
                    "source": "authorized_family",
                })

            # Patient-designated emergency contacts
            for ec in (res.get("contacts_enc") or []):
                phone = _try_decrypt_hex(
                    ec.get("phone_enc_hex"),
                    f"emergency_contacts.phone:{ec.get('patient_profile_id')}",
                )
                if not phone:
                    continue
                digits = re.sub(r"\D+", "", phone)
                if not digits or digits in seen_phones:
                    continue
                seen_phones.add(digits)
                contacts.append({
                    "name": str(ec.get("name") or "Emergency Contact"),
                    "relation": str(ec.get("relation") or "Contact"),
                    "phone": phone,
                    "source": "patient_emergency_contact",
                })

            shared_data["emergency_contacts"] = contacts

        return {
            "pass_id": res["pass_id"],
            "purpose": "Emergency Health Pass",
            "allowed_scopes": allowed_scopes,
            "data_provenance": "patient_entered",
            "shared_data": shared_data,
            "expires_at": res["expires_at"],
            "is_simulated": bool(res.get("is_simulated", False)),
            "privacy_notice": "Consent-based emergency summary only. Full medical records remain private.",
        }

    # --- PULSE BRIDGE ---

    def list_handover_packets(self, *, user: dict[str, Any]) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            rows = session.execute(
                text(
                    "SELECT p.id::text, r.display_code AS emergency_request_id, h.name AS destination_hospital_name, "
                    "p.sbar_json, p.acknowledged_at, p.is_simulated, p.created_at "
                    "FROM pulseroute.er_handover_packets p "
                    "JOIN pulseroute.emergency_requests r ON r.id = p.emergency_request_id "
                    "LEFT JOIN pulseroute.hospitals h ON h.id = r.selected_hospital_id "
                    "ORDER BY p.created_at DESC LIMIT 50"
                )
            ).mappings().all()
            session.commit()
            return [
                {
                    "id": r["id"],
                    "emergency_request_id": r["emergency_request_id"],
                    "destination_hospital_name": r["destination_hospital_name"],
                    "sbar": r["sbar_json"],
                    "status": "Handover Acknowledged (Simulated)" if r["acknowledged_at"] else "Prepared (Simulated)",
                    "acknowledged_at": r["acknowledged_at"].isoformat() if r["acknowledged_at"] else None,
                    "is_simulated": bool(r["is_simulated"]),
                    "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                }
                for r in rows
            ]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_handover_packet(self, *, user: dict[str, Any], emergency_request_code: str, operational_notes: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            req = session.execute(
                text("SELECT id, category, allergies_snapshot FROM pulseroute.emergency_requests WHERE display_code = :c OR id::text = :c LIMIT 1"),
                {"c": emergency_request_code},
            ).mappings().first()
            if not req:
                raise LookupError("Emergency request not found or access denied.")
            sbar = {
                "situation": f"Emergency category: {req['category']}",
                "background": {"allergies_self_reported": [req["allergies_snapshot"]] if req["allergies_snapshot"] else []},
                "assessment": "No clinician vitals recorded in simulation mode.",
                "recommendation": operational_notes.strip() or "Receiving ER team to perform independent clinical assessment upon arrival.",
            }
            pid = uuid7()
            session.execute(
                text(
                    "INSERT INTO pulseroute.er_handover_packets "
                    "(id, emergency_request_id, authored_by_user_id, sbar_json, verified_verbally_by_staff, is_simulated) "
                    "VALUES (:id, :rid, :uid, CAST(:sbar AS jsonb), false, true)"
                ),
                {"id": pid, "rid": req["id"], "uid": user["id"], "sbar": json.dumps(sbar)},
            )
            session.commit()
            return {"id": str(pid), "emergency_request_id": emergency_request_code, "sbar": sbar, "status": "Prepared (Simulated)", "is_simulated": True}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def acknowledge_handover_packet(self, *, user: dict[str, Any], packet_id: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            now = datetime.now(timezone.utc)
            res = session.execute(
                text("UPDATE pulseroute.er_handover_packets SET acknowledged_at = :now, verified_verbally_by_staff = true WHERE id::text = :id AND acknowledged_at IS NULL"),
                {"id": packet_id, "now": now},
            )
            if not res.rowcount:
                raise LookupError("Handover packet not found or already acknowledged.")
            session.commit()
            return {"id": packet_id, "status": "Handover Acknowledged (Simulated)", "acknowledged_at": now.isoformat()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
