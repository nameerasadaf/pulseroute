"""Concurrency-safe patient appointment overlap index & scoped doctor notification RPC.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-28

Adds:
1. Partial unique index `uq_appointments_active_patient_time` on
   `pulseroute.appointments (patient_id, scheduled_at)` WHERE
   `scheduled_at IS NOT NULL AND status NOT IN ('cancelled', 'no_show', 'completed')`.
   Prevents the same patient from double-booking simultaneous requests targeting
   DIFFERENT doctors/slots under concurrent READ COMMITTED transactions.
2. Narrow `SECURITY DEFINER` RPC `pulseroute.notify_patient_for_assigned_appointment`
   allowing a `doctor` to send an `in_app` status notification STRICTLY to the patient
   of an appointment assigned to that exact doctor at `current_hospital_id()`.
   Matches revisions 0006 & 0013 FORCE RLS owner-policy pattern (`pr_app_rw` gains
   zero extra table visibility).

Does NOT modify applied revisions 0001-0013.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"
FN_SIG = "notify_patient_for_assigned_appointment(uuid, text, text, text)"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # 1. Database-enforced concurrency-safe patient overlap guard (across ALL slots/doctors)
    op.create_index(
        "uq_appointments_active_patient_time",
        "appointments",
        ["patient_id", "scheduled_at"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("scheduled_at IS NOT NULL AND status NOT IN ('cancelled', 'no_show', 'completed')"),
    )

    # 2. Narrow owner policies strictly for the doctor-to-patient status notification RPC
    op.execute(f"CREATE POLICY appointments_rpc_owner_select ON {SCHEMA}.appointments FOR SELECT TO pr_migrator USING (true);")
    op.execute(
        f"""
        CREATE POLICY notifications_rpc_owner_insert ON {SCHEMA}.notifications
        FOR INSERT TO pr_migrator
        WITH CHECK (recipient_role = 'patient' AND recipient_user_id IS NOT NULL AND channel = 'in_app');
        """
    )

    # 3. Scoped SECURITY DEFINER notification RPC (assigned doctor only, own hospital only)
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.notify_patient_for_assigned_appointment(
            p_appointment_id uuid,
            p_title text,
            p_message text,
            p_severity text DEFAULT 'info'
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, {SCHEMA}
        AS $$
        DECLARE
            v_patient_id uuid;
            v_hospital_id uuid;
            v_staff_id uuid;
            v_notif_id uuid;
        BEGIN
            IF {SCHEMA}.current_role_name() <> 'doctor'
               OR {SCHEMA}.current_user_id() IS NULL
               OR {SCHEMA}.current_hospital_id() IS NULL THEN
                RAISE EXCEPTION 'Only an authenticated assigned doctor may invoke this notification RPC.'
                    USING ERRCODE = '42501';
            END IF;

            IF p_severity NOT IN ('info', 'success', 'warning') THEN
                RAISE EXCEPTION 'Invalid notification severity %.', p_severity
                    USING ERRCODE = '22023';
            END IF;

            SELECT a.patient_id, a.hospital_id, a.staff_id
              INTO v_patient_id, v_hospital_id, v_staff_id
              FROM {SCHEMA}.appointments a
             WHERE a.id = p_appointment_id;

            IF v_patient_id IS NULL THEN
                RAISE EXCEPTION 'Appointment not found.' USING ERRCODE = 'P0002';
            END IF;

            IF v_hospital_id IS DISTINCT FROM {SCHEMA}.current_hospital_id()
               OR NOT {SCHEMA}.is_assigned_staff(v_staff_id) THEN
                RAISE EXCEPTION 'Doctor is not assigned to this appointment.'
                    USING ERRCODE = '42501';
            END IF;

            v_notif_id := extensions.gen_random_uuid();
            INSERT INTO {SCHEMA}.notifications (
                id, recipient_user_id, recipient_role, hospital_id,
                channel, title, message, severity, is_simulated
            ) VALUES (
                v_notif_id,
                v_patient_id,
                'patient',
                v_hospital_id,
                'in_app',
                left(COALESCE(btrim(p_title), 'Appointment Update'), 160),
                left(COALESCE(btrim(p_message), ''), 600),
                p_severity,
                false
            );
            RETURN v_notif_id;
        END;
        $$;
        """
    )

    op.execute(f"REVOKE ALL ON FUNCTION {SCHEMA}.{FN_SIG} FROM PUBLIC, pr_readonly;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.{FN_SIG} TO pr_app_rw;")
    op.execute(
        f"""
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format('REVOKE ALL ON FUNCTION {SCHEMA}.{FN_SIG} FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{FN_SIG} RESTRICT;")
    op.execute(f"DROP POLICY IF EXISTS notifications_rpc_owner_insert ON {SCHEMA}.notifications;")
    op.execute(f"DROP POLICY IF EXISTS appointments_rpc_owner_select ON {SCHEMA}.appointments;")
    op.drop_index("uq_appointments_active_patient_time", table_name="appointments", schema=SCHEMA)

