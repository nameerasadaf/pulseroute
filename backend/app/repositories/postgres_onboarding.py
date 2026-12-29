"""PostgreSQL repository for production-oriented hospital & doctor onboarding and admin verification.

Security guarantees:
- Lazy `pr_app_rw` pooler session with transaction-local `set_rls_context(...)`.
- Strictly reuses revision 0004 RLS policies on `regions`, `hospitals`, and `staff_profiles`
  (zero new migrations, zero RLS weakening, zero fabricated capacity).
- Newly onboarded hospitals start with `verification_status='pending_review'`, `is_active=false`,
  `is_simulated=false`, and ALL bed/ICU/ER/ventilator/doctor counts = 0.
- Newly onboarded doctors start with `verification_status='unverified'`,
  `availability_status='Pending Verification'`, `is_simulated=false`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.db.base import uuid7
from app.db.session import get_session_factory, set_rls_context


class PostgresOnboardingRepository:
    """Hospital & doctor onboarding plus platform_admin verification queue."""

    def list_regions(self) -> list[dict[str, Any]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id="", role="")
            rows = session.execute(
                text(
                    "SELECT id::text, code, name, state_code, country_code, emergency_number "
                    "FROM pulseroute.regions WHERE is_active = true ORDER BY name ASC"
                )
            ).mappings().all()
            session.commit()
            return [dict(r) for r in rows]
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_hospital_onboarding(
        self,
        *,
        user: dict[str, Any],
        region_id: str,
        name: str,
        district: str,
        address: str,
        phone: str,
        tier: str,
        lat: float,
        lng: float,
        hfr_facility_id: str | None = None,
        accreditation: str | None = None,
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            reg_uuid = session.execute(
                text("SELECT id::text FROM pulseroute.regions WHERE id::text = :r OR code = :r LIMIT 1"),
                {"r": region_id},
            ).scalar()
            if not reg_uuid:
                raise LookupError("Region not found.")
            hid = uuid7()
            lid = f"HOSP-{str(hid).split('-')[0][:8].upper()}"
            session.execute(
                text(
                    "INSERT INTO pulseroute.hospitals "
                    "(id, legacy_id, region_id, name, district, address, phone, tier, accreditation, "
                    "hfr_facility_id, verification_status, location, total_beds, available_beds, "
                    "icu_total, icu_available, er_capacity, er_available, ventilators_available, "
                    "doctors_on_duty, acceptance_status, data_source, is_simulated, is_active, updated_by) "
                    "VALUES (:id, :lid, :rid, :name, :dist, :addr, :phone, :tier, :acc, "
                    ":hfr, 'pending_review', ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, "
                    "0, 0, 0, 0, 0, 0, 0, 0, 'Pending Confirmation', 'verified_manual', false, false, :uby)"
                ),
                {
                    "id": hid,
                    "lid": lid,
                    "rid": reg_uuid,
                    "name": name.strip(),
                    "dist": district.strip(),
                    "addr": address.strip(),
                    "phone": phone.strip(),
                    "tier": tier.strip(),
                    "acc": (accreditation or "").strip() or None,
                    "hfr": (hfr_facility_id or "").strip() or None,
                    "lng": float(lng),
                    "lat": float(lat),
                    "uby": user["id"],
                },
            )
            session.commit()
            return {
                "id": str(hid),
                "legacy_id": lid,
                "region_id": reg_uuid,
                "name": name.strip(),
                "district": district.strip(),
                "address": address.strip(),
                "phone": phone.strip(),
                "tier": tier.strip(),
                "hfr_facility_id": (hfr_facility_id or "").strip() or None,
                "verification_status": "pending_review",
                "is_active": False,
                "is_simulated": False,
                "total_beds": 0,
                "available_beds": 0,
                "icu_total": 0,
                "icu_available": 0,
                "er_capacity": 0,
                "er_available": 0,
                "ventilators_available": 0,
                "doctors_on_duty": 0,
                "acceptance_status": "Pending Confirmation",
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def create_doctor_onboarding(
        self,
        *,
        user: dict[str, Any],
        hospital_id: str,
        full_name: str,
        speciality: str,
        qualification: str | None = None,
        registration_number: str | None = None,
        experience_years: int | None = None,
        languages: list[str] | None = None,
        consultation_fee_inr: float | None = None,
    ) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            hosp_uuid = session.execute(
                text("SELECT id::text FROM pulseroute.hospitals WHERE id::text = :h OR legacy_id = :h LIMIT 1"),
                {"h": hospital_id},
            ).scalar()
            if not hosp_uuid:
                raise LookupError("Hospital not found or not visible for onboarding.")
            if user["role"] == "hospital_admin" and str(user.get("hospital_id") or "") != hosp_uuid:
                raise PermissionError("Hospital admins may only onboard doctors for their own hospital.")
            did = uuid7()
            lid = f"DOC-{str(did).split('-')[0][:8].upper()}"
            langs = [x.strip() for x in (languages or []) if x.strip()]
            session.execute(
                text(
                    "INSERT INTO pulseroute.staff_profiles "
                    "(id, legacy_id, hospital_id, staff_type, full_name, speciality, qualification, "
                    "registration_number, verification_status, experience_years, languages, "
                    "availability_status, consultation_fee_inr, is_simulated) "
                    "VALUES (:id, :lid, :hid, 'doctor', :name, :spec, :qual, :reg, 'unverified', "
                    ":exp, :langs, 'Pending Verification', :fee, false)"
                ),
                {
                    "id": did,
                    "lid": lid,
                    "hid": hosp_uuid,
                    "name": full_name.strip(),
                    "spec": speciality.strip(),
                    "qual": (qualification or "").strip() or None,
                    "reg": (registration_number or "").strip() or None,
                    "exp": experience_years,
                    "langs": langs,
                    "fee": consultation_fee_inr,
                },
            )
            session.commit()
            return {
                "id": str(did),
                "legacy_id": lid,
                "hospital_id": hosp_uuid,
                "name": full_name.strip(),
                "speciality": speciality.strip(),
                "qualification": (qualification or "").strip() or None,
                "registration_number": (registration_number or "").strip() or None,
                "verification_status": "unverified",
                "availability_status": "Pending Verification",
                "experience_years": experience_years,
                "languages": langs,
                "consultation_fee_inr": consultation_fee_inr,
                "is_simulated": False,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_pending(self, *, user: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            h_rows = session.execute(
                text(
                    "SELECT id::text, legacy_id, name, district, tier, hfr_facility_id, "
                    "verification_status, is_active, is_simulated, updated_at "
                    "FROM pulseroute.hospitals "
                    "WHERE verification_status IN ('pending_review', 'unverified', 'suspended') OR is_active = false "
                    "ORDER BY updated_at DESC LIMIT 100"
                )
            ).mappings().all()
            d_rows = session.execute(
                text(
                    "SELECT sp.id::text, sp.legacy_id, sp.hospital_id::text, h.name AS hospital_name, "
                    "sp.full_name, sp.speciality, sp.registration_number, sp.verification_status, "
                    "sp.availability_status, sp.is_simulated, sp.updated_at "
                    "FROM pulseroute.staff_profiles sp "
                    "JOIN pulseroute.hospitals h ON h.id = sp.hospital_id "
                    "WHERE sp.verification_status = 'unverified' "
                    "ORDER BY sp.updated_at DESC LIMIT 100"
                )
            ).mappings().all()
            session.commit()
            return {
                "hospitals": [
                    {**dict(r), "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None}
                    for r in h_rows
                ],
                "doctors": [
                    {**dict(r), "name": r["full_name"], "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None}
                    for r in d_rows
                ],
            }
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def verify_hospital(self, *, user: dict[str, Any], hospital_id: str, decision: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            is_active = decision == "verified"
            row = session.execute(
                text(
                    "UPDATE pulseroute.hospitals "
                    "SET verification_status = :dec, is_active = :act, updated_by = :uby, updated_at = now() "
                    "WHERE id::text = :h OR legacy_id = :h "
                    "RETURNING id::text, legacy_id, name, verification_status, is_active, is_simulated"
                ),
                {"dec": decision, "act": is_active, "uby": user["id"], "h": hospital_id},
            ).mappings().first()
            session.commit()
            if not row:
                raise LookupError("Hospital not found.")
            return dict(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def verify_doctor(self, *, user: dict[str, Any], doctor_id: str, decision: str) -> dict[str, Any]:
        session = get_session_factory()()
        try:
            set_rls_context(session, user_id=user["id"], role=user["role"], hospital_id=user.get("hospital_id"))
            avail = "Available by Schedule" if decision == "verified" else "Pending Verification"
            row = session.execute(
                text(
                    "UPDATE pulseroute.staff_profiles "
                    "SET verification_status = :dec, availability_status = :av, updated_at = now() "
                    "WHERE id::text = :d OR legacy_id = :d "
                    "RETURNING id::text, legacy_id, hospital_id::text, full_name, speciality, "
                    "verification_status, availability_status, is_simulated"
                ),
                {"dec": decision, "av": avail, "d": doctor_id},
            ).mappings().first()
            session.commit()
            if not row:
                raise LookupError("Doctor not found.")
            out = dict(row)
            out["name"] = out["full_name"]
            return out
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
