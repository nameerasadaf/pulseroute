"""Activate Batch 04 + 05 tables (15 existing FUTURE tables + 3 new operational tables).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting manual terminal execution).

Creates 3 new operational tables (with ENABLE + FORCE RLS):
- `medication_reminders` (patient-entered schedules + adherence log)
- `recovery_checkins` (patient-reported check-ins, zero auto-diagnosis)
- `blood_requests` (blood group/component requests, zero donor PII)

Activates 15 existing FUTURE tables with scoped RLS & least-privilege `pr_app_rw` grants:
- `family_circles`, `family_memberships`, `family_permissions`
- `discharge_plans`, `qr_tokens`, `er_handover_packets`
- `pharmacies`, `pharmacy_orders`, `laboratories`, `lab_orders`, `lab_reports`
- `scheme_packages`, `insurance_policies`, `cost_estimates`, `preauth_requests`

Keeps the remaining 7 unrelated FUTURE tables 100% locked (zero policies, zero runtime grants):
- `user_preferences`, `external_identity_links`, `video_sessions`, `feedback_entries`,
  `whatsapp_bindings`, `notification_deliveries`, `offline_sync_events`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"

ACTIVATED_FUTURE_TABLES = (
    "family_circles",
    "family_memberships",
    "family_permissions",
    "discharge_plans",
    "qr_tokens",
    "er_handover_packets",
    "pharmacies",
    "pharmacy_orders",
    "laboratories",
    "lab_orders",
    "lab_reports",
    "scheme_packages",
    "insurance_policies",
    "cost_estimates",
    "preauth_requests",
)

NEW_TABLES = ("medication_reminders", "recovery_checkins", "blood_requests")


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # 1. Create the 3 genuinely new operational tables
    op.create_table(
        "medication_reminders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "prescription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.prescriptions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("medication_name", sa.Text(), nullable=False),
        sa.Column("dosage_label", sa.String(80), nullable=True),
        sa.Column("schedule_time", sa.String(5), nullable=False),
        sa.Column(
            "adherence_log_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "provenance",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'patient_reported'"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("schedule_time ~ '^\\d{2}:\\d{2}$'", name="valid_schedule_time"),
        schema=SCHEMA,
    )
    op.create_index("ix_med_reminders_patient", "medication_reminders", ["patient_id", "is_active"], schema=SCHEMA)

    op.create_table(
        "recovery_checkins",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "discharge_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.discharge_plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("symptoms_note", sa.Text(), nullable=False),
        sa.Column(
            "completed_tasks",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("shared_with_caregivers", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "provenance",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'patient_reported'"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        schema=SCHEMA,
    )
    op.create_index("ix_recovery_checkins_patient_created", "recovery_checkins", ["patient_id", "created_at"], schema=SCHEMA)

    op.create_table(
        "blood_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("display_code", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("blood_bank_ref", sa.String(64), nullable=False),
        sa.Column("blood_bank_name", sa.Text(), nullable=False),
        sa.Column("blood_group", sa.String(4), nullable=False),
        sa.Column("component_type", sa.String(24), nullable=False),
        sa.Column("units_needed", sa.SmallInteger(), nullable=False),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'provider_confirmation_pending'"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("response_note", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')",
            name="valid_blood_group",
        ),
        sa.CheckConstraint(
            "component_type IN ('PRBC', 'Platelets', 'Plasma', 'Whole Blood')",
            name="valid_component_type",
        ),
        sa.CheckConstraint("units_needed BETWEEN 1 AND 20", name="valid_units_needed"),
        sa.CheckConstraint(
            "status IN ('availability_unknown', 'simulated_availability', "
            "'provider_confirmation_pending', 'confirmed_demo', 'unavailable', 'cancelled')",
            name="valid_status",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_blood_requests_patient_status", "blood_requests", ["patient_id", "status"], schema=SCHEMA)

    # 2. Enforce ENABLE + FORCE RLS on the 3 new tables
    for tbl in NEW_TABLES:
        op.execute(f"ALTER TABLE {SCHEMA}.{tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {SCHEMA}.{tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE ALL ON TABLE {SCHEMA}.{tbl} FROM PUBLIC;")

    # 3. Scoped RLS policies
    # Family Circle (owner controls circle/members/permissions; active member sees own membership only)
    op.execute(
        f"""
        CREATE POLICY family_circles_owner_all ON {SCHEMA}.family_circles FOR ALL TO pr_app_rw
        USING (owner_patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin())
        WITH CHECK (owner_patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(
        f"""
        CREATE POLICY family_memberships_scoped_select ON {SCHEMA}.family_memberships FOR SELECT TO pr_app_rw
        USING (
            member_user_id = {SCHEMA}.current_user_id()
            OR EXISTS (SELECT 1 FROM {SCHEMA}.family_circles c WHERE c.id = circle_id AND c.owner_patient_id = {SCHEMA}.current_user_id())
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY family_memberships_owner_write ON {SCHEMA}.family_memberships FOR INSERT TO pr_app_rw
        WITH CHECK (
            EXISTS (SELECT 1 FROM {SCHEMA}.family_circles c WHERE c.id = circle_id AND c.owner_patient_id = {SCHEMA}.current_user_id())
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY family_memberships_scoped_update ON {SCHEMA}.family_memberships FOR UPDATE TO pr_app_rw
        USING (
            member_user_id = {SCHEMA}.current_user_id()
            OR EXISTS (SELECT 1 FROM {SCHEMA}.family_circles c WHERE c.id = circle_id AND c.owner_patient_id = {SCHEMA}.current_user_id())
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            member_user_id = {SCHEMA}.current_user_id()
            OR EXISTS (SELECT 1 FROM {SCHEMA}.family_circles c WHERE c.id = circle_id AND c.owner_patient_id = {SCHEMA}.current_user_id())
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY family_permissions_scoped_select ON {SCHEMA}.family_permissions FOR SELECT TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.family_memberships m
                JOIN {SCHEMA}.family_circles c ON c.id = m.circle_id
                WHERE m.id = membership_id
                  AND (c.owner_patient_id = {SCHEMA}.current_user_id() OR m.member_user_id = {SCHEMA}.current_user_id())
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY family_permissions_owner_write ON {SCHEMA}.family_permissions FOR ALL TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.family_memberships m
                JOIN {SCHEMA}.family_circles c ON c.id = m.circle_id
                WHERE m.id = membership_id AND c.owner_patient_id = {SCHEMA}.current_user_id()
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.family_memberships m
                JOIN {SCHEMA}.family_circles c ON c.id = m.circle_id
                WHERE m.id = membership_id AND c.owner_patient_id = {SCHEMA}.current_user_id()
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # Patient-owned records: medication_reminders, recovery_checkins, qr_tokens, insurance_policies
    for tbl in ("medication_reminders", "recovery_checkins", "qr_tokens", "insurance_policies"):
        op.execute(
            f"""
            CREATE POLICY {tbl}_owner_all ON {SCHEMA}.{tbl} FOR ALL TO pr_app_rw
            USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin())
            WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
            """
        )

    # Discharge plans (patient read, hospital/doctor scoped write)
    op.execute(
        f"""
        CREATE POLICY discharge_plans_select ON {SCHEMA}.discharge_plans FOR SELECT TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR ({SCHEMA}.current_role_name() IN ('hospital_admin', 'doctor') AND hospital_id = {SCHEMA}.current_hospital_id())
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY discharge_plans_provider_write ON {SCHEMA}.discharge_plans FOR ALL TO pr_app_rw
        USING (
            ({SCHEMA}.current_role_name() IN ('hospital_admin', 'doctor') AND hospital_id = {SCHEMA}.current_hospital_id())
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            ({SCHEMA}.current_role_name() IN ('hospital_admin', 'doctor') AND hospital_id = {SCHEMA}.current_hospital_id())
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # ER handover packets (PULSE BRIDGE)
    op.execute(
        f"""
        CREATE POLICY er_handover_scoped_all ON {SCHEMA}.er_handover_packets FOR ALL TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.emergency_requests r
                WHERE r.id = emergency_request_id
                  AND (
                      r.patient_id = {SCHEMA}.current_user_id()
                      OR ({SCHEMA}.current_role_name() IN ('hospital_admin', 'doctor') AND r.selected_hospital_id = {SCHEMA}.current_hospital_id())
                  )
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.emergency_requests r
                WHERE r.id = emergency_request_id
                  AND (
                      r.patient_id = {SCHEMA}.current_user_id()
                      OR ({SCHEMA}.current_role_name() IN ('hospital_admin', 'doctor') AND r.selected_hospital_id = {SCHEMA}.current_hospital_id())
                  )
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # Non-PHI directory tables (read for all runtime, write platform_admin only)
    for tbl in ("pharmacies", "laboratories", "scheme_packages", "cost_estimates"):
        op.execute(f"CREATE POLICY {tbl}_dir_select ON {SCHEMA}.{tbl} FOR SELECT TO pr_app_rw USING (true);")
        op.execute(
            f"CREATE POLICY {tbl}_admin_write ON {SCHEMA}.{tbl} FOR ALL TO pr_app_rw "
            f"USING ({SCHEMA}.is_platform_admin()) WITH CHECK ({SCHEMA}.is_platform_admin());"
        )

    # Pharmacy / Lab / Blood / Preauth scoped operational tables
    op.execute(
        f"""
        CREATE POLICY pharmacy_orders_scoped ON {SCHEMA}.pharmacy_orders FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'pharmacy_staff'
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'pharmacy_staff'
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY lab_orders_scoped ON {SCHEMA}.lab_orders FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'lab_staff'
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'lab_staff'
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY lab_reports_scoped_select ON {SCHEMA}.lab_reports FOR SELECT TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() IN ('lab_staff', 'doctor')
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY lab_reports_provider_write ON {SCHEMA}.lab_reports FOR INSERT TO pr_app_rw
        WITH CHECK ({SCHEMA}.current_role_name() = 'lab_staff' OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(
        f"""
        CREATE POLICY blood_requests_scoped ON {SCHEMA}.blood_requests FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'hospital_admin'
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.current_role_name() = 'hospital_admin'
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY preauth_requests_scoped ON {SCHEMA}.preauth_requests FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR ({SCHEMA}.current_role_name() = 'hospital_admin' AND hospital_id = {SCHEMA}.current_hospital_id())
            OR {SCHEMA}.current_role_name() = 'insurance_support'
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR ({SCHEMA}.current_role_name() = 'hospital_admin' AND hospital_id = {SCHEMA}.current_hospital_id())
            OR {SCHEMA}.current_role_name() = 'insurance_support'
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # 4. Explicit least-privilege grants ONLY on these 18 activated tables (zero TRUNCATE!)
    for tbl in ACTIVATED_FUTURE_TABLES + NEW_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE {SCHEMA}.{tbl} TO pr_app_rw;")
    op.execute(f"GRANT DELETE ON TABLE {SCHEMA}.family_permissions TO pr_app_rw;")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    # Refuse destructive downgrade if any new table contains data
    for tbl in NEW_TABLES:
        op.execute(
            f"""
            DO $$
            DECLARE cnt bigint;
            BEGIN
                SELECT count(*) INTO cnt FROM {SCHEMA}.{tbl};
                IF cnt > 0 THEN
                    RAISE EXCEPTION 'Refusing downgrade: {SCHEMA}.{tbl} contains % rows.', cnt;
                END IF;
            END $$;
            """
        )
    for tbl in ACTIVATED_FUTURE_TABLES + NEW_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {SCHEMA}.{tbl} FROM pr_app_rw;")
        op.execute(
            f"""
            DO $$
            DECLARE pol record;
            BEGIN
                FOR pol IN SELECT policyname FROM pg_policies WHERE schemaname = '{SCHEMA}' AND tablename = '{tbl}' LOOP
                    EXECUTE format('DROP POLICY IF EXISTS %I ON {SCHEMA}.{tbl}', pol.policyname);
                END LOOP;
            END $$;
            """
        )
    for tbl in reversed(NEW_TABLES):
        op.drop_table(tbl, schema=SCHEMA)
