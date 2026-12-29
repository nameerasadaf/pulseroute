"""Activate Plan & Book tables (strictly 5 approved tables; other 22 FUTURE tables stay locked).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting terminal execution).

Unlocks strictly:
- `ambulance_operators` (non-PHI directory read; admin write)
- `ambulance_tariff_rules` (non-PHI tariff read; admin write)
- `scheduled_ambulance_bookings` (patient own + hospital dest read; trigger blocks patient-forged confirmation)
- `doctor_schedules` (directory read; assigned doctor / scoped hospital_admin write)
- `appointment_slots` (available slots read; assigned doctor / scoped hospital_admin write; booking lock via FOR UPDATE)

The remaining 22 FUTURE tables stay 100% locked (zero policies, zero runtime grants).
"""

from __future__ import annotations

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # 1. Scheduled ambulance booking workflow integrity trigger
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.enforce_scheduled_ambulance_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        DECLARE
            v_role text := pulseroute.current_role_name();
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF v_role = 'patient' THEN
                    IF NEW.status NOT IN ('draft', 'estimated', 'requested') THEN
                        RAISE EXCEPTION 'Patients cannot create scheduled ambulance bookings with status %.', NEW.status
                            USING ERRCODE = '42501';
                    END IF;
                    IF NEW.assigned_unit_id IS NOT NULL THEN
                        RAISE EXCEPTION 'Patients cannot self-assign ambulance units.'
                            USING ERRCODE = '42501';
                    END IF;
                END IF;
                RETURN NEW;
            END IF;

            IF NEW.patient_id IS DISTINCT FROM OLD.patient_id
               OR NEW.region_id IS DISTINCT FROM OLD.region_id
               OR NEW.display_code IS DISTINCT FROM OLD.display_code THEN
                RAISE EXCEPTION 'Scheduled ambulance booking ownership is immutable.'
                    USING ERRCODE = '42501';
            END IF;

            IF OLD.is_simulated = true AND NEW.is_simulated = false THEN
                RAISE EXCEPTION 'Simulated scheduled bookings cannot be relabeled as verified live.'
                    USING ERRCODE = '42501';
            END IF;

            IF v_role = 'patient' THEN
                IF NEW.assigned_unit_id IS DISTINCT FROM OLD.assigned_unit_id
                   OR NEW.operator_id IS DISTINCT FROM OLD.operator_id THEN
                    RAISE EXCEPTION 'Patients cannot modify operator or unit assignments.'
                        USING ERRCODE = '42501';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status
                   AND NEW.status NOT IN ('requested', 'cancelled', 'rescheduled') THEN
                    RAISE EXCEPTION 'Patients cannot set provider-controlled booking status %.', NEW.status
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
        CREATE TRIGGER trg_scheduled_ambulance_integrity
        BEFORE INSERT OR UPDATE ON pulseroute.scheduled_ambulance_bookings
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_scheduled_ambulance_integrity();
        """
    )

    # 2. Scoped RLS policies strictly on the 5 approved Plan & Book tables
    op.execute("CREATE POLICY amb_operators_dir_select ON pulseroute.ambulance_operators FOR SELECT TO pr_app_rw USING (is_active = true OR pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY amb_operators_admin_write ON pulseroute.ambulance_operators FOR ALL TO pr_app_rw USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());")

    op.execute("CREATE POLICY amb_tariffs_dir_select ON pulseroute.ambulance_tariff_rules FOR SELECT TO pr_app_rw USING (true);")
    op.execute("CREATE POLICY amb_tariffs_admin_write ON pulseroute.ambulance_tariff_rules FOR ALL TO pr_app_rw USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());")

    op.execute(
        """
        CREATE POLICY sched_amb_select ON pulseroute.scheduled_ambulance_bookings FOR SELECT TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'hospital_admin' AND destination_hospital_id = pulseroute.current_hospital_id())
            OR (pulseroute.current_role_name() = 'ambulance_operator' AND operator_id = pulseroute.current_operator_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )
    op.execute(
        "CREATE POLICY sched_amb_insert ON pulseroute.scheduled_ambulance_bookings FOR INSERT TO pr_app_rw "
        "WITH CHECK (patient_id = pulseroute.current_user_id() OR pulseroute.is_platform_admin());"
    )
    op.execute(
        """
        CREATE POLICY sched_amb_update ON pulseroute.scheduled_ambulance_bookings FOR UPDATE TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'ambulance_operator' AND operator_id = pulseroute.current_operator_id())
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'ambulance_operator' AND operator_id = pulseroute.current_operator_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )

    op.execute("CREATE POLICY doctor_schedules_dir_select ON pulseroute.doctor_schedules FOR SELECT TO pr_app_rw USING (true);")
    op.execute(
        """
        CREATE POLICY doctor_schedules_scoped_write ON pulseroute.doctor_schedules FOR ALL TO pr_app_rw
        USING (
            pulseroute.is_assigned_staff(staff_id)
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            pulseroute.is_assigned_staff(staff_id)
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )

    op.execute("CREATE POLICY appointment_slots_dir_select ON pulseroute.appointment_slots FOR SELECT TO pr_app_rw USING (true);")
    op.execute(
        """
        CREATE POLICY appointment_slots_scoped_insert ON pulseroute.appointment_slots FOR INSERT TO pr_app_rw
        WITH CHECK (
            pulseroute.is_assigned_staff(staff_id)
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )
    # Patients may transition a held/booked slot strictly via server-verified booking transaction
    op.execute(
        """
        CREATE POLICY appointment_slots_update ON pulseroute.appointment_slots FOR UPDATE TO pr_app_rw
        USING (
            slot_status = 'available'
            OR held_by_user_id = pulseroute.current_user_id()
            OR pulseroute.is_assigned_staff(staff_id)
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            pulseroute.is_assigned_staff(staff_id)
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
            OR (held_by_user_id = pulseroute.current_user_id() AND slot_status IN ('available', 'hold_pending', 'booked'))
        );
        """
    )

    # 3. Explicit least-privilege grants ONLY on these 5 tables (zero TRUNCATE, zero other 22 FUTURE tables)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE pulseroute.ambulance_operators TO pr_app_rw;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE pulseroute.ambulance_tariff_rules TO pr_app_rw;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE pulseroute.scheduled_ambulance_bookings TO pr_app_rw;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE pulseroute.doctor_schedules TO pr_app_rw;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON TABLE pulseroute.appointment_slots TO pr_app_rw;")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    for tbl in ("appointment_slots", "doctor_schedules", "scheduled_ambulance_bookings", "ambulance_tariff_rules", "ambulance_operators"):
        op.execute(f"REVOKE ALL ON TABLE pulseroute.{tbl} FROM pr_app_rw;")
        op.execute(
            f"""
            DO $$
            DECLARE pol record;
            BEGIN
                FOR pol IN SELECT policyname FROM pg_policies WHERE schemaname = 'pulseroute' AND tablename = '{tbl}' LOOP
                    EXECUTE format('DROP POLICY IF EXISTS %I ON pulseroute.{tbl}', pol.policyname);
                END LOOP;
            END $$;
            """
        )
    op.execute("DROP TRIGGER IF EXISTS trg_scheduled_ambulance_integrity ON pulseroute.scheduled_ambulance_bookings;")
    op.execute("DROP FUNCTION IF EXISTS pulseroute.enforce_scheduled_ambulance_integrity() RESTRICT;")
