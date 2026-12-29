"""Fix caregiver RLS lookup on medical_documents without recursion or weakening consent.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-27

Root cause:
- `medical_documents_caregiver_select` (0010) evaluated a subquery against
  `pulseroute.family_circles` as the caregiver. Because `family_circles_owner_all`
  (0008) only permits the circle owner or `platform_admin` to SELECT `family_circles`,
  the EXISTS check always returned 0 rows under FORCE RLS.
- Adding a cross-table policy directly on `family_circles` referencing
  `family_memberships` would trigger infinite RLS recursion (42P17) with
  `family_memberships_scoped_select`.

Fix (matches revision 0006 SECURITY DEFINER pattern under FORCE RLS):
- Read-only `TO pr_migrator` SELECT policies strictly on `family_circles`,
  `family_memberships`, and `family_permissions` (`pr_app_rw` gains ZERO new
  table visibility).
- Narrow `SECURITY DEFINER` predicate `pulseroute.has_active_family_record_consent`
  that returns FALSE unless `p_viewer_id = current_user_id()`, membership is
  `'active'`, `permission_category = 'records_read'`, `granted = true`,
  `revoked_at IS NULL`, and unexpired.
- Rebinds `medical_documents_caregiver_select` to require
  `shared_with_family = true AND archived_at IS NULL AND has_active_family_record_consent(...)`.

Does NOT modify applied revisions 0001-0012.
"""

from __future__ import annotations

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"
FN_SIG = "has_active_family_record_consent(uuid, uuid)"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # Minimal owner-only SELECT policies strictly for SECURITY DEFINER execution under FORCE RLS
    op.execute(f"CREATE POLICY family_circles_rpc_owner_select ON {SCHEMA}.family_circles FOR SELECT TO pr_migrator USING (true);")
    op.execute(f"CREATE POLICY family_memberships_rpc_owner_select ON {SCHEMA}.family_memberships FOR SELECT TO pr_migrator USING (true);")
    op.execute(f"CREATE POLICY family_permissions_rpc_owner_select ON {SCHEMA}.family_permissions FOR SELECT TO pr_migrator USING (true);")

    # Narrow boolean consent predicate (never returns circle/member metadata, cannot probe other users)
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.has_active_family_record_consent(
            p_patient_id uuid,
            p_viewer_id uuid
        )
        RETURNS boolean
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog, {SCHEMA}
        AS $$
            SELECT
                p_patient_id IS NOT NULL
                AND p_viewer_id IS NOT NULL
                AND p_viewer_id = {SCHEMA}.current_user_id()
                AND EXISTS (
                    SELECT 1
                    FROM {SCHEMA}.family_circles c
                    JOIN {SCHEMA}.family_memberships m ON m.circle_id = c.id
                    JOIN {SCHEMA}.family_permissions p ON p.membership_id = m.id
                    WHERE c.owner_patient_id = p_patient_id
                      AND m.member_user_id = p_viewer_id
                      AND m.status = 'active'
                      AND p.permission_category = 'records_read'
                      AND p.granted = true
                      AND p.revoked_at IS NULL
                      AND (p.expires_at IS NULL OR p.expires_at > now())
                );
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

    op.execute(f"DROP POLICY IF EXISTS medical_documents_caregiver_select ON {SCHEMA}.medical_documents;")
    op.execute(
        f"""
        CREATE POLICY medical_documents_caregiver_select ON {SCHEMA}.medical_documents
        FOR SELECT TO pr_app_rw
        USING (
            shared_with_family = true
            AND archived_at IS NULL
            AND {SCHEMA}.has_active_family_record_consent(
                medical_documents.patient_id,
                {SCHEMA}.current_user_id()
            )
        );
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    op.execute(f"DROP POLICY IF EXISTS medical_documents_caregiver_select ON {SCHEMA}.medical_documents;")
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
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{FN_SIG} RESTRICT;")
    op.execute(f"DROP POLICY IF EXISTS family_permissions_rpc_owner_select ON {SCHEMA}.family_permissions;")
    op.execute(f"DROP POLICY IF EXISTS family_memberships_rpc_owner_select ON {SCHEMA}.family_memberships;")
    op.execute(f"DROP POLICY IF EXISTS family_circles_rpc_owner_select ON {SCHEMA}.family_circles;")
