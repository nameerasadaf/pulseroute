"""Tighten cross-provider RLS scoping on pharmacy, lab, blood, and preauth tables.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting manual terminal execution).

Replaces role-only policies from revision 0008 with entity-scoped policies:
- `pharmacy_orders`: `pharmacy_staff` scoped strictly to `pharmacy_id = current_pharmacy_id()`.
- `lab_orders`: `lab_staff` scoped strictly to `laboratory_id = current_laboratory_id()`.
- `lab_reports`:
  - SELECT: patient own, `platform_admin`, `lab_staff` scoped to the linked order's
    `laboratory_id = current_laboratory_id()`, or `doctor` scoped to `is_assigned_staff(lo.ordered_by_staff_id)`
    or same-hospital treatment relationship (`appointments` / `consultations`).
  - INSERT: `platform_admin` or `lab_staff` scoped to the linked order's
    `laboratory_id = current_laboratory_id()`.
- `preauth_requests`: `insurance_support` scoped strictly to
  `current_payer_code() <> '' AND payer_ref = current_payer_code()`;
  `hospital_admin` stays scoped to `hospital_id = current_hospital_id()`.
- `blood_requests`: `hospital_admin` scoped strictly to `current_hospital_id()`
  matching `blood_bank_ref` directly or via `pulseroute.hospitals.legacy_id`.

Does NOT modify applied revisions 0001-0011 and preserves all indexes/data.
"""

from __future__ import annotations

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # 1. pharmacy_orders: scope pharmacy_staff strictly to assigned pharmacy_id
    op.execute(f"DROP POLICY IF EXISTS pharmacy_orders_scoped ON {SCHEMA}.pharmacy_orders;")
    op.execute(
        f"""
        CREATE POLICY pharmacy_orders_scoped ON {SCHEMA}.pharmacy_orders FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'pharmacy_staff'
                AND {SCHEMA}.current_pharmacy_id() IS NOT NULL
                AND pharmacy_id = {SCHEMA}.current_pharmacy_id()
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'pharmacy_staff'
                AND {SCHEMA}.current_pharmacy_id() IS NOT NULL
                AND pharmacy_id = {SCHEMA}.current_pharmacy_id()
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # 2. lab_orders: scope lab_staff strictly to assigned laboratory_id
    op.execute(f"DROP POLICY IF EXISTS lab_orders_scoped ON {SCHEMA}.lab_orders;")
    op.execute(
        f"""
        CREATE POLICY lab_orders_scoped ON {SCHEMA}.lab_orders FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'lab_staff'
                AND {SCHEMA}.current_laboratory_id() IS NOT NULL
                AND laboratory_id = {SCHEMA}.current_laboratory_id()
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'lab_staff'
                AND {SCHEMA}.current_laboratory_id() IS NOT NULL
                AND laboratory_id = {SCHEMA}.current_laboratory_id()
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # 3. lab_reports: scope lab_staff via lab_orders.laboratory_id and doctor via care relationship
    op.execute(f"DROP POLICY IF EXISTS lab_reports_scoped_select ON {SCHEMA}.lab_reports;")
    op.execute(
        f"""
        CREATE POLICY lab_reports_scoped_select ON {SCHEMA}.lab_reports FOR SELECT TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR {SCHEMA}.is_platform_admin()
            OR (
                {SCHEMA}.current_role_name() = 'lab_staff'
                AND {SCHEMA}.current_laboratory_id() IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM {SCHEMA}.lab_orders lo
                    WHERE lo.id = lab_reports.lab_order_id
                      AND lo.laboratory_id = {SCHEMA}.current_laboratory_id()
                )
            )
            OR (
                {SCHEMA}.current_role_name() = 'doctor'
                AND (
                    EXISTS (
                        SELECT 1 FROM {SCHEMA}.lab_orders lo
                        WHERE lo.id = lab_reports.lab_order_id
                          AND lo.ordered_by_staff_id IS NOT NULL
                          AND {SCHEMA}.is_assigned_staff(lo.ordered_by_staff_id)
                    )
                    OR (
                        {SCHEMA}.current_hospital_id() IS NOT NULL
                        AND (
                            EXISTS (
                                SELECT 1 FROM {SCHEMA}.appointments a
                                WHERE a.patient_id = lab_reports.patient_id
                                  AND a.hospital_id = {SCHEMA}.current_hospital_id()
                            )
                            OR EXISTS (
                                SELECT 1 FROM {SCHEMA}.consultations c
                                WHERE c.patient_id = lab_reports.patient_id
                                  AND c.hospital_id = {SCHEMA}.current_hospital_id()
                            )
                        )
                    )
                )
            )
        );
        """
    )
    op.execute(f"DROP POLICY IF EXISTS lab_reports_provider_write ON {SCHEMA}.lab_reports;")
    op.execute(
        f"""
        CREATE POLICY lab_reports_provider_write ON {SCHEMA}.lab_reports FOR INSERT TO pr_app_rw
        WITH CHECK (
            {SCHEMA}.is_platform_admin()
            OR (
                {SCHEMA}.current_role_name() = 'lab_staff'
                AND {SCHEMA}.current_laboratory_id() IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM {SCHEMA}.lab_orders lo
                    WHERE lo.id = lab_reports.lab_order_id
                      AND lo.laboratory_id = {SCHEMA}.current_laboratory_id()
                      AND lo.patient_id = lab_reports.patient_id
                )
            )
        );
        """
    )

    # 4. blood_requests: scope hospital_admin strictly to own hospital blood_bank_ref / legacy_id
    op.execute(f"DROP POLICY IF EXISTS blood_requests_scoped ON {SCHEMA}.blood_requests;")
    op.execute(
        f"""
        CREATE POLICY blood_requests_scoped ON {SCHEMA}.blood_requests FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'hospital_admin'
                AND {SCHEMA}.current_hospital_id() IS NOT NULL
                AND (
                    blood_bank_ref = {SCHEMA}.current_hospital_id()::text
                    OR EXISTS (
                        SELECT 1 FROM {SCHEMA}.hospitals h
                        WHERE h.id = {SCHEMA}.current_hospital_id()
                          AND h.legacy_id = blood_requests.blood_bank_ref
                    )
                )
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR (
                {SCHEMA}.current_role_name() = 'hospital_admin'
                AND {SCHEMA}.current_hospital_id() IS NOT NULL
                AND (
                    blood_bank_ref = {SCHEMA}.current_hospital_id()::text
                    OR EXISTS (
                        SELECT 1 FROM {SCHEMA}.hospitals h
                        WHERE h.id = {SCHEMA}.current_hospital_id()
                          AND h.legacy_id = blood_requests.blood_bank_ref
                    )
                )
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )

    # 5. preauth_requests: scope insurance_support strictly to current_payer_code()
    op.execute(f"DROP POLICY IF EXISTS preauth_requests_scoped ON {SCHEMA}.preauth_requests;")
    op.execute(
        f"""
        CREATE POLICY preauth_requests_scoped ON {SCHEMA}.preauth_requests FOR ALL TO pr_app_rw
        USING (
            patient_id = {SCHEMA}.current_user_id()
            OR ({SCHEMA}.current_role_name() = 'hospital_admin' AND hospital_id = {SCHEMA}.current_hospital_id())
            OR (
                {SCHEMA}.current_role_name() = 'insurance_support'
                AND {SCHEMA}.current_payer_code() <> ''
                AND payer_ref = {SCHEMA}.current_payer_code()
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK (
            patient_id = {SCHEMA}.current_user_id()
            OR ({SCHEMA}.current_role_name() = 'hospital_admin' AND hospital_id = {SCHEMA}.current_hospital_id())
            OR (
                {SCHEMA}.current_role_name() = 'insurance_support'
                AND {SCHEMA}.current_payer_code() <> ''
                AND payer_ref = {SCHEMA}.current_payer_code()
            )
            OR {SCHEMA}.is_platform_admin()
        );
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    op.execute(f"DROP POLICY IF EXISTS pharmacy_orders_scoped ON {SCHEMA}.pharmacy_orders;")
    op.execute(
        f"""
        CREATE POLICY pharmacy_orders_scoped ON {SCHEMA}.pharmacy_orders FOR ALL TO pr_app_rw
        USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'pharmacy_staff' OR {SCHEMA}.is_platform_admin())
        WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'pharmacy_staff' OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(f"DROP POLICY IF EXISTS lab_orders_scoped ON {SCHEMA}.lab_orders;")
    op.execute(
        f"""
        CREATE POLICY lab_orders_scoped ON {SCHEMA}.lab_orders FOR ALL TO pr_app_rw
        USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'lab_staff' OR {SCHEMA}.is_platform_admin())
        WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'lab_staff' OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(f"DROP POLICY IF EXISTS lab_reports_scoped_select ON {SCHEMA}.lab_reports;")
    op.execute(
        f"""
        CREATE POLICY lab_reports_scoped_select ON {SCHEMA}.lab_reports FOR SELECT TO pr_app_rw
        USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() IN ('lab_staff', 'doctor') OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(f"DROP POLICY IF EXISTS lab_reports_provider_write ON {SCHEMA}.lab_reports;")
    op.execute(
        f"""
        CREATE POLICY lab_reports_provider_write ON {SCHEMA}.lab_reports FOR INSERT TO pr_app_rw
        WITH CHECK ({SCHEMA}.current_role_name() = 'lab_staff' OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(f"DROP POLICY IF EXISTS blood_requests_scoped ON {SCHEMA}.blood_requests;")
    op.execute(
        f"""
        CREATE POLICY blood_requests_scoped ON {SCHEMA}.blood_requests FOR ALL TO pr_app_rw
        USING (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'hospital_admin' OR {SCHEMA}.is_platform_admin())
        WITH CHECK (patient_id = {SCHEMA}.current_user_id() OR {SCHEMA}.current_role_name() = 'hospital_admin' OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(f"DROP POLICY IF EXISTS preauth_requests_scoped ON {SCHEMA}.preauth_requests;")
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
