"""Persist medical_documents sharing, archival, immutable ownership, and caregiver consent RLS.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-27

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting manual terminal execution).

Adds:
- `pulseroute.medical_documents.shared_with_family` (BOOLEAN NOT NULL DEFAULT false)
- `pulseroute.medical_documents.archived_at` (TIMESTAMPTZ NULL)
- Index `ix_medical_documents_patient_archived` on `(patient_id, archived_at)`
- Trigger `trg_medical_documents_owner_immutable` blocking `patient_id` reassignment
- Scoped RLS policies enforcing:
  - Owner full read/insert/update on own records
  - Active consented family caregiver READ ONLY where `shared_with_family = true`
    AND `archived_at IS NULL` AND unexpired `records_read` permission exists
  - Immediate revocation when `family_permissions.revoked_at` or `family_memberships.status != 'active'`
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    op.add_column(
        "medical_documents",
        sa.Column("shared_with_family", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        schema=SCHEMA,
    )
    op.add_column(
        "medical_documents",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_medical_documents_patient_archived",
        "medical_documents",
        ["patient_id", "archived_at"],
        schema=SCHEMA,
    )

    # Immutable ownership trigger (blocks reassigning patient_id on UPDATE)
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.enforce_medical_document_owner_immutable()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, {SCHEMA}
        AS $$
        BEGIN
            IF NEW.patient_id IS DISTINCT FROM OLD.patient_id THEN
                RAISE EXCEPTION 'Medical document ownership (patient_id) is immutable.'
                    USING ERRCODE = '42501';
            END IF;
            IF OLD.is_simulated = true AND NEW.is_simulated = false THEN
                RAISE EXCEPTION 'Simulated medical documents cannot be relabeled as verified live.'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_medical_documents_owner_immutable
        BEFORE UPDATE ON {SCHEMA}.medical_documents
        FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.enforce_medical_document_owner_immutable();
        """
    )

    # Consented caregiver READ policy (strictly shared, non-archived, active non-expired records_read)
    op.execute(
        f"""
        CREATE POLICY medical_documents_caregiver_select ON {SCHEMA}.medical_documents
        FOR SELECT TO pr_app_rw
        USING (
            shared_with_family = true
            AND archived_at IS NULL
            AND EXISTS (
                SELECT 1
                FROM {SCHEMA}.family_circles c
                JOIN {SCHEMA}.family_memberships m ON m.circle_id = c.id
                JOIN {SCHEMA}.family_permissions p ON p.membership_id = m.id
                WHERE c.owner_patient_id = medical_documents.patient_id
                  AND m.member_user_id = {SCHEMA}.current_user_id()
                  AND m.status = 'active'
                  AND p.permission_category = 'records_read'
                  AND p.granted = true
                  AND p.revoked_at IS NULL
                  AND (p.expires_at IS NULL OR p.expires_at > now())
            )
        );
        """
    )

    # Ensure owner-only UPDATE policy exists explicitly (grant UPDATE without DELETE/TRUNCATE)
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = '{SCHEMA}' AND tablename = 'medical_documents'
                  AND policyname = 'medical_documents_owner_update'
            ) THEN
                CREATE POLICY medical_documents_owner_update ON {SCHEMA}.medical_documents
                FOR UPDATE TO pr_app_rw
                USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin())
                WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
            END IF;
        END $$;
        """
    )
    op.execute(f"GRANT UPDATE (shared_with_family, archived_at) ON TABLE {SCHEMA}.medical_documents TO pr_app_rw;")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(
        f"""
        DO $$
        DECLARE cnt bigint;
        BEGIN
            SELECT count(*) INTO cnt FROM {SCHEMA}.medical_documents
            WHERE shared_with_family = true OR archived_at IS NOT NULL;
            IF cnt > 0 THEN
                RAISE EXCEPTION 'Refusing downgrade: % medical_documents have sharing or archival state.', cnt;
            END IF;
        END $$;
        """
    )
    op.execute(f"DROP POLICY IF EXISTS medical_documents_owner_update ON {SCHEMA}.medical_documents;")
    op.execute(f"DROP POLICY IF EXISTS medical_documents_caregiver_select ON {SCHEMA}.medical_documents;")
    op.execute(f"DROP TRIGGER IF EXISTS trg_medical_documents_owner_immutable ON {SCHEMA}.medical_documents;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.enforce_medical_document_owner_immutable() RESTRICT;")
    op.execute(f"REVOKE UPDATE (shared_with_family, archived_at) ON TABLE {SCHEMA}.medical_documents FROM pr_app_rw;")
    op.drop_index("ix_medical_documents_patient_archived", table_name="medical_documents", schema=SCHEMA)
    op.drop_column("medical_documents", "archived_at", schema=SCHEMA)
    op.drop_column("medical_documents", "shared_with_family", schema=SCHEMA)
