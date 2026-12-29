"""Persist Batch 07A medical document sources and Diet & Nutrition tables.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-27

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting manual terminal execution).

Adds:
- `pulseroute.medical_documents.source_type` (`'patient_uploaded' | 'hospital_published'`)
- `pulseroute.medical_documents.verification_status` (default `'patient_entered'`)
- `pulseroute.diet_plans` (ENABLE + FORCE RLS; patient read, clinician/admin write)
- `pulseroute.diet_logs` (ENABLE + FORCE RLS; owner-only read/write, patient_reported)
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    op.add_column(
        "medical_documents",
        sa.Column("source_type", sa.String(32), nullable=False, server_default=sa.text("'patient_uploaded'")),
        schema=SCHEMA,
    )
    op.add_column(
        "medical_documents",
        sa.Column("verification_status", sa.String(40), nullable=False, server_default=sa.text("'patient_entered'")),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "valid_source_type",
        "medical_documents",
        "source_type IN ('patient_uploaded', 'hospital_published')",
        schema=SCHEMA,
    )

    # Guard source_type so patients cannot spoof hospital-published reports
    # and authorized clinicians/hospital admins can publish simulated reports.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.enforce_medical_document_source_role()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, {SCHEMA}
        AS $$
        BEGIN
            IF NEW.source_type = 'hospital_published'
               AND NOT ({SCHEMA}.is_platform_admin() OR {SCHEMA}.current_role_name() IN ('doctor', 'hospital_admin')) THEN
                RAISE EXCEPTION 'Only authorized clinicians or hospital admins may publish hospital reports.'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_medical_documents_source_guard
        BEFORE INSERT ON {SCHEMA}.medical_documents
        FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.enforce_medical_document_source_role();
        """
    )
    op.execute(
        f"""
        CREATE POLICY medical_documents_hospital_publish_insert ON {SCHEMA}.medical_documents
        FOR INSERT TO pr_app_rw
        WITH CHECK (
            source_type = 'hospital_published'
            AND is_simulated = true
            AND (
                {SCHEMA}.is_platform_admin()
                OR ({SCHEMA}.current_role_name() IN ('doctor', 'hospital_admin') AND {SCHEMA}.current_hospital_id() IS NOT NULL)
            )
        );
        """
    )

    op.create_table(
        "diet_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("authored_by_name", sa.Text(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("restrictions", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")),
        sa.Column("guidelines", sa.Text(), nullable=False),
        sa.Column("hydration_target_glasses", sa.SmallInteger(), nullable=False, server_default=sa.text("8")),
        sa.Column(
            "source_type",
            sa.String(40),
            nullable=False,
            server_default=sa.text("'clinician_provided_simulated'"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("hydration_target_glasses BETWEEN 1 AND 24", name="valid_hydration_target"),
        schema=SCHEMA,
    )
    op.create_index("ix_diet_plans_patient", "diet_plans", ["patient_id", "created_at"], schema=SCHEMA)

    op.create_table(
        "diet_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("meal_note", sa.Text(), nullable=False),
        sa.Column("water_glasses", sa.SmallInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("restrictions_followed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("provenance", sa.String(32), nullable=False, server_default=sa.text("'patient_reported'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("water_glasses BETWEEN 0 AND 20", name="valid_water_glasses"),
        schema=SCHEMA,
    )
    op.create_index("ix_diet_logs_patient_created", "diet_logs", ["patient_id", "created_at"], schema=SCHEMA)

    for tbl in ("diet_plans", "diet_logs"):
        op.execute(f"ALTER TABLE {SCHEMA}.{tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {SCHEMA}.{tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE ALL ON TABLE {SCHEMA}.{tbl} FROM PUBLIC;")

    op.execute(
        f"""
        CREATE POLICY diet_plans_select ON {SCHEMA}.diet_plans FOR SELECT TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.is_platform_admin()
            OR (
                {SCHEMA}.current_role_name() IN ('doctor', 'hospital_admin')
                AND {SCHEMA}.current_hospital_id() IS NOT NULL
                AND (
                    EXISTS (
                        SELECT 1 FROM {SCHEMA}.appointments a
                        WHERE a.patient_id = diet_plans.patient_id
                          AND a.hospital_id = {SCHEMA}.current_hospital_id()
                    )
                    OR EXISTS (
                        SELECT 1 FROM {SCHEMA}.consultations c
                        WHERE c.patient_id = diet_plans.patient_id
                          AND c.hospital_id = {SCHEMA}.current_hospital_id()
                    )
                )
            )
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY diet_plans_clinician_write ON {SCHEMA}.diet_plans FOR INSERT TO pr_app_rw
        WITH CHECK (
            {SCHEMA}.is_platform_admin()
            OR (
                {SCHEMA}.current_role_name() IN ('doctor', 'hospital_admin')
                AND {SCHEMA}.current_hospital_id() IS NOT NULL
            )
        );
        """
    )
    op.execute(
        f"""
        CREATE POLICY diet_logs_owner_all ON {SCHEMA}.diet_logs FOR ALL TO pr_app_rw
        USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin())
        WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
        """
    )

    op.execute(f"GRANT SELECT, INSERT ON TABLE {SCHEMA}.diet_plans TO pr_app_rw;")
    op.execute(f"GRANT SELECT, INSERT ON TABLE {SCHEMA}.diet_logs TO pr_app_rw;")

    # Guard caregiver consent revocation: revoked members cannot self-reactivate
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.enforce_family_membership_no_self_reactivate()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, {SCHEMA}
        AS $$
        BEGIN
            IF OLD.status = 'revoked' AND NEW.status IS DISTINCT FROM 'revoked' THEN
                IF NOT (
                    {SCHEMA}.is_platform_admin()
                    OR EXISTS (
                        SELECT 1 FROM {SCHEMA}.family_circles c
                        WHERE c.id = OLD.circle_id
                          AND c.owner_patient_id = {SCHEMA}.current_user_id()
                    )
                ) THEN
                    RAISE EXCEPTION 'Only the circle owner may reactivate a revoked family membership.'
                        USING ERRCODE = '42501';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_family_memberships_no_self_reactivate
        BEFORE UPDATE ON {SCHEMA}.family_memberships
        FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.enforce_family_membership_no_self_reactivate();
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(f"DROP TRIGGER IF EXISTS trg_family_memberships_no_self_reactivate ON {SCHEMA}.family_memberships;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.enforce_family_membership_no_self_reactivate() RESTRICT;")
    for tbl in ("diet_logs", "diet_plans"):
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
        op.execute(f"REVOKE ALL ON TABLE {SCHEMA}.{tbl} FROM pr_app_rw;")
        op.drop_table(tbl, schema=SCHEMA)
    op.execute(f"DROP POLICY IF EXISTS medical_documents_hospital_publish_insert ON {SCHEMA}.medical_documents;")
    op.execute(f"DROP TRIGGER IF EXISTS trg_medical_documents_source_guard ON {SCHEMA}.medical_documents;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.enforce_medical_document_source_role() RESTRICT;")
    op.drop_constraint("valid_source_type", "medical_documents", schema=SCHEMA, type_="check")
    op.drop_column("medical_documents", "verification_status", schema=SCHEMA)
    op.drop_column("medical_documents", "source_type", schema=SCHEMA)
