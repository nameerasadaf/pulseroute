"""Protect clinical ownership (patient_id, hospital_id, staff_id) on appointments and consultations.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-23

HARDENED IN BATCH 01 (still NOT applied remotely — awaiting approval).
Does NOT modify already-applied revisions 0001-0004.

Protections (BEFORE INSERT AND BEFORE UPDATE):
- INSERT:
  * Verifies `staff_id` belongs to `NEW.hospital_id` (blocks cross-hospital staff assignment).
  * On `appointments`: verifies `consultation_id` (when set) belongs to the SAME `patient_id`
    and `hospital_id` (blocks cross-patient clinical reference).
  * On `appointments`: verifies `rescheduled_from_id` (when set) belongs to the SAME `patient_id`.
- UPDATE:
  * Keeps `patient_id` and `hospital_id` immutable (referrals/transfers create a new linked record).
  * Blocks relabeling `is_simulated = true -> false`.
  * Prevents patients and doctors from reassigning `staff_id`; permits `hospital_admin` scoped
    to the same `hospital_id` to reassign `staff_id` ONLY to a clinician at that same hospital.
  * Locks `appointments.consultation_id` and `appointments.rescheduled_from_id` after creation.
"""

from __future__ import annotations

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.enforce_clinical_ownership_immutability()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        DECLARE
            v_role text := pulseroute.current_role_name();
            v_staff_hosp uuid;
            v_cons_patient uuid;
            v_cons_hosp uuid;
            v_prev_patient uuid;
        BEGIN
            -- Verify assigned clinician belongs to the same hospital (blocks cross-hospital staff mismatch)
            SELECT sp.hospital_id INTO v_staff_hosp
            FROM pulseroute.staff_profiles sp
            WHERE sp.id = NEW.staff_id;
            IF v_staff_hosp IS NULL OR v_staff_hosp IS DISTINCT FROM NEW.hospital_id THEN
                RAISE EXCEPTION
                    'Assigned staff_id does not belong to hospital_id on %.%.',
                    TG_TABLE_SCHEMA, TG_TABLE_NAME
                    USING ERRCODE = '23503';
            END IF;

            IF TG_OP = 'INSERT' THEN
                IF TG_TABLE_NAME = 'appointments' THEN
                    IF NEW.consultation_id IS NOT NULL THEN
                        SELECT c.patient_id, c.hospital_id INTO v_cons_patient, v_cons_hosp
                        FROM pulseroute.consultations c
                        WHERE c.id = NEW.consultation_id;
                        IF v_cons_patient IS DISTINCT FROM NEW.patient_id
                           OR v_cons_hosp IS DISTINCT FROM NEW.hospital_id THEN
                            RAISE EXCEPTION
                                'Appointment consultation_id must belong to the same patient and hospital.'
                                USING ERRCODE = '42501';
                        END IF;
                    END IF;
                    IF NEW.rescheduled_from_id IS NOT NULL THEN
                        SELECT a.patient_id INTO v_prev_patient
                        FROM pulseroute.appointments a
                        WHERE a.id = NEW.rescheduled_from_id;
                        IF v_prev_patient IS DISTINCT FROM NEW.patient_id THEN
                            RAISE EXCEPTION
                                'Appointment rescheduled_from_id must belong to the same patient.'
                                USING ERRCODE = '42501';
                        END IF;
                    END IF;
                END IF;
                RETURN NEW;
            END IF;

            -- TG_OP = 'UPDATE'
            IF NEW.patient_id IS DISTINCT FROM OLD.patient_id
               OR NEW.hospital_id IS DISTINCT FROM OLD.hospital_id THEN
                RAISE EXCEPTION
                    'Clinical ownership fields (patient_id, hospital_id) on %.% are immutable. '
                    'Create a new linked record for referrals or transfers.',
                    TG_TABLE_SCHEMA, TG_TABLE_NAME
                    USING ERRCODE = '42501';
            END IF;

            IF OLD.is_simulated = true AND NEW.is_simulated = false THEN
                RAISE EXCEPTION
                    'Simulated clinical records on %.% cannot be relabeled as verified live records.',
                    TG_TABLE_SCHEMA, TG_TABLE_NAME
                    USING ERRCODE = '42501';
            END IF;

            IF NEW.staff_id IS DISTINCT FROM OLD.staff_id THEN
                IF v_role <> 'hospital_admin' THEN
                    RAISE EXCEPTION
                        'Only an authorized hospital_admin may reassign staff_id on %.%.',
                        TG_TABLE_SCHEMA, TG_TABLE_NAME
                        USING ERRCODE = '42501';
                END IF;
            END IF;

            IF TG_TABLE_NAME = 'appointments' THEN
                IF NEW.consultation_id IS DISTINCT FROM OLD.consultation_id
                   OR NEW.rescheduled_from_id IS DISTINCT FROM OLD.rescheduled_from_id THEN
                    RAISE EXCEPTION
                        'Appointment lineage links (consultation_id, rescheduled_from_id) are immutable.'
                        USING ERRCODE = '42501';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_appointments_ownership_immutable
        BEFORE INSERT OR UPDATE ON pulseroute.appointments
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_clinical_ownership_immutability();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_consultations_ownership_immutable
        BEFORE INSERT OR UPDATE ON pulseroute.consultations
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_clinical_ownership_immutability();
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute("DROP TRIGGER IF EXISTS trg_consultations_ownership_immutable ON pulseroute.consultations;")
    op.execute("DROP TRIGGER IF EXISTS trg_appointments_ownership_immutable ON pulseroute.appointments;")
    op.execute("DROP FUNCTION IF EXISTS pulseroute.enforce_clinical_ownership_immutability() RESTRICT;")
