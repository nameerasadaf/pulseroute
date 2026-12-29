"""RLS policies (55 tables), explicit column/table grants, workflow & append-only triggers, safe views.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23

PHASE 2.2D.2 HARDENED SECURITY DESIGN:
- Enables and FORCES Row Level Security on all 55 tables (deny-by-default).
- All 27 FUTURE-module tables have ZERO policies and ZERO runtime grants (locked out).
- `PUBLIC`, `anon`, `authenticated`, `service_role` revoked from `pulseroute`.
- `pulseroute.alembic_version` is NOT granted to runtime roles.
- Identity protection: `pr_app_rw` receives column-level UPDATE on `users` for safe
  profile fields ONLY (`full_name`, `phone_enc`, `phone_bidx`, `last_login_at`,
  `updated_at`) — cannot modify `password_hash`, `email`, `is_active`,
  `is_email_verified`, `is_phone_verified`, `mfa_enabled`, `is_simulated`, `deleted_at`.
- Clinical least privilege: doctors require an explicit care relationship
  (`staff_profiles.user_id = current_user_id()`) on `consultations`, `appointments`,
  `prescriptions`, `prescription_items`, and `patient_profiles` (no hospital-wide
  browsing). `platform_admin` has NO broad policy over clinical PHI tables.
- Emergency & ambulance workflow integrity: PostgreSQL BEFORE INSERT/UPDATE triggers
  prevent patients from forging provider-controlled fields, hospital acceptance,
  ambulance assignments, simulated-to-verified relabeling, or invalid transitions.
- Fail-closed audit & rate limiting: `audit_logs` forbids arbitrary `actor_user_id IS NULL`
  inserts (pre-auth events require a dedicated scoped RPC in Phase 2.4).
  `rate_limit_buckets` requires explicit transaction-local `app.rate_limit_op = 'server'`.
- Append-only enforcement: `audit_logs`, `consent_records`, `emergency_status_events`,
  `hospital_capacity_snapshots` block UPDATE/DELETE/TRUNCATE via revoked grants,
  zero permissive policies, AND triggers raising SQLSTATE 42501.
- Downgrade safety: transactionally verifies ALL 55 tables are genuinely empty
  (temporarily suspending FORCE RLS inside the same atomic transaction so zero rows
  can hide behind RLS). Refuses downgrade if ANY row exists; zero bypass flag.
- Custom `app.current_*` GUCs are NOT independent cryptographic proof of identity;
  FastAPI remains the sole trusted authentication and authorization boundary.
"""

from __future__ import annotations

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

ACTIVE_CORE_TABLES = (
    "regions",
    "users",
    "user_role_assignments",
    "user_sessions",
    "rate_limit_buckets",
    "patient_profiles",
    "emergency_contacts",
    "hospitals",
    "hospital_departments",
    "hospital_resources",
    "hospital_capacity_snapshots",
    "saved_hospitals",
    "staff_profiles",
    "consultations",
    "appointments",
    "emergency_requests",
    "emergency_status_events",
    "emergency_route_estimates",
    "ambulance_units",
    "ambulance_dispatches",
    "ambulance_location_pings",
    "prescriptions",
    "prescription_items",
    "medical_documents",
    "consent_records",
    "notifications",
    "audit_logs",
    "integration_connections",
)

FUTURE_LOCKED_TABLES = (
    "user_preferences",
    "external_identity_links",
    "doctor_schedules",
    "appointment_slots",
    "video_sessions",
    "ambulance_operators",
    "ambulance_tariff_rules",
    "scheduled_ambulance_bookings",
    "discharge_plans",
    "feedback_entries",
    "family_circles",
    "family_memberships",
    "family_permissions",
    "whatsapp_bindings",
    "notification_deliveries",
    "pharmacies",
    "pharmacy_orders",
    "laboratories",
    "lab_orders",
    "lab_reports",
    "scheme_packages",
    "insurance_policies",
    "cost_estimates",
    "preauth_requests",
    "qr_tokens",
    "er_handover_packets",
    "offline_sync_events",
)

ALL_TABLES = ACTIVE_CORE_TABLES + FUTURE_LOCKED_TABLES

APPEND_ONLY_TABLES = (
    "audit_logs",
    "consent_records",
    "emergency_status_events",
    "hospital_capacity_snapshots",
)

# Explicit least-privilege DML grants for `pr_app_rw`.
# NOTE: `users` UPDATE is granted at column level in `_apply_least_privilege_grants()`.
# ZERO TRUNCATE grants anywhere. ZERO grants on FUTURE tables or `alembic_version`.
APP_RW_GRANTS: dict[str, str] = {
    # Intentionally public non-PHI directory tables (still blocked from anon/authenticated/PUBLIC)
    "regions": "SELECT, INSERT, UPDATE, DELETE",
    "hospitals": "SELECT, INSERT, UPDATE, DELETE",
    "hospital_departments": "SELECT, INSERT, UPDATE, DELETE",
    "hospital_resources": "SELECT, INSERT, UPDATE, DELETE",
    "staff_profiles": "SELECT, INSERT, UPDATE, DELETE",
    "ambulance_units": "SELECT, INSERT, UPDATE, DELETE",
    # Identity, sessions, rate limiting (`users` UPDATE granted per-column below!)
    "users": "SELECT, INSERT",
    "user_role_assignments": "SELECT, INSERT, UPDATE, DELETE",
    "user_sessions": "SELECT, INSERT, UPDATE, DELETE",
    "rate_limit_buckets": "SELECT, INSERT, UPDATE, DELETE",
    "patient_profiles": "SELECT, INSERT, UPDATE",
    "emergency_contacts": "SELECT, INSERT, UPDATE, DELETE",
    "saved_hospitals": "SELECT, INSERT, DELETE",
    # Clinical, emergency, ambulance operations (no hard DELETE on clinical/emergency records)
    "consultations": "SELECT, INSERT, UPDATE",
    "appointments": "SELECT, INSERT, UPDATE",
    "prescriptions": "SELECT, INSERT, UPDATE",
    "prescription_items": "SELECT, INSERT, UPDATE",
    "medical_documents": "SELECT, INSERT, UPDATE",
    "emergency_requests": "SELECT, INSERT, UPDATE",
    "emergency_route_estimates": "SELECT, INSERT, UPDATE, DELETE",
    "ambulance_dispatches": "SELECT, INSERT, UPDATE",
    "ambulance_location_pings": "SELECT, INSERT",
    # Notifications & integration registry
    "notifications": "SELECT, INSERT, UPDATE",
    "integration_connections": "SELECT, INSERT, UPDATE, DELETE",
    # Append-only tables: strictly SELECT, INSERT ONLY
    "audit_logs": "SELECT, INSERT",
    "consent_records": "SELECT, INSERT",
    "emergency_status_events": "SELECT, INSERT",
    "hospital_capacity_snapshots": "SELECT, INSERT",
}

# Safe self-service columns on `pulseroute.users` updatable by `pr_app_rw`.
USERS_SAFE_UPDATE_COLUMNS = "full_name, phone_enc, phone_bidx, last_login_at, updated_at"

CONTEXT_FUNCTIONS = (
    "try_parse_uuid(text)",
    "current_user_id()",
    "current_role_name()",
    "current_hospital_id()",
    "current_operator_id()",
    "current_pharmacy_id()",
    "current_laboratory_id()",
    "current_payer_code()",
    "is_platform_admin()",
    "is_assigned_staff(uuid)",
    "is_rate_limit_op()",
)

WORKFLOW_TRIGGER_FUNCTIONS = (
    "prevent_append_only_mutation()",
    "enforce_emergency_request_integrity()",
    "enforce_emergency_status_event_integrity()",
    "enforce_ambulance_dispatch_integrity()",
)


def _create_helper_functions() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.try_parse_uuid(raw_value text)
        RETURNS uuid
        LANGUAGE plpgsql
        IMMUTABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
        BEGIN
            IF raw_value IS NULL OR btrim(raw_value) = '' THEN
                RETURN NULL;
            END IF;
            RETURN btrim(raw_value)::uuid;
        EXCEPTION WHEN invalid_text_representation THEN
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT pulseroute.try_parse_uuid(current_setting('app.current_user_id', true));
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.current_role_name()
        RETURNS text
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT COALESCE(NULLIF(btrim(current_setting('app.current_role', true)), ''), '');
        $$;
        """
    )
    for fn_name, guc in (
        ("current_hospital_id", "app.current_hospital_id"),
        ("current_operator_id", "app.current_operator_id"),
        ("current_pharmacy_id", "app.current_pharmacy_id"),
        ("current_laboratory_id", "app.current_laboratory_id"),
    ):
        op.execute(
            f"""
            CREATE OR REPLACE FUNCTION pulseroute.{fn_name}()
            RETURNS uuid
            LANGUAGE sql
            STABLE
            SET search_path = pg_catalog, pulseroute
            AS $$
                SELECT pulseroute.try_parse_uuid(current_setting('{guc}', true));
            $$;
            """
        )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.current_payer_code()
        RETURNS text
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT COALESCE(NULLIF(btrim(current_setting('app.current_payer_code', true)), ''), '');
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.is_platform_admin()
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT pulseroute.current_role_name() = 'platform_admin'
               AND pulseroute.current_user_id() IS NOT NULL;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.is_assigned_staff(target_staff_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT pulseroute.current_role_name() = 'doctor'
               AND pulseroute.current_user_id() IS NOT NULL
               AND pulseroute.current_hospital_id() IS NOT NULL
               AND target_staff_id IS NOT NULL
               AND EXISTS (
                   SELECT 1 FROM pulseroute.staff_profiles sp
                   WHERE sp.id = target_staff_id
                     AND sp.user_id = pulseroute.current_user_id()
                     AND sp.hospital_id = pulseroute.current_hospital_id()
               );
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.is_rate_limit_op()
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT COALESCE(current_setting('app.rate_limit_op', true), '') = 'server';
        $$;
        """
    )


def _create_triggers() -> None:
    # 1. Append-only immutability trigger
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.prevent_append_only_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        BEGIN
            RAISE EXCEPTION
                'Append-only table %.% forbids % operations. Record corrective events instead.',
                TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP
                USING ERRCODE = '42501';
        END;
        $$;
        """
    )
    for tbl in APPEND_ONLY_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_no_update_delete
            BEFORE UPDATE OR DELETE ON pulseroute.{tbl}
            FOR EACH ROW EXECUTE FUNCTION pulseroute.prevent_append_only_mutation();
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_no_truncate
            BEFORE TRUNCATE ON pulseroute.{tbl}
            FOR EACH STATEMENT EXECUTE FUNCTION pulseroute.prevent_append_only_mutation();
            """
        )

    # 2. Emergency request workflow integrity trigger (blocks forged acceptance/ownership/status)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.enforce_emergency_request_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        DECLARE
            v_role text := pulseroute.current_role_name();
            v_uid  uuid := pulseroute.current_user_id();
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF v_role = 'patient' THEN
                    IF NEW.status NOT IN ('draft_local', 'submitted', 'pending_hospital') THEN
                        RAISE EXCEPTION 'Patients cannot create emergency requests with status %.', NEW.status
                            USING ERRCODE = '42501';
                    END IF;
                    IF NEW.hospital_responded_by IS NOT NULL
                       OR NEW.hospital_responded_at IS NOT NULL
                       OR NEW.hospital_response_reason IS NOT NULL THEN
                        RAISE EXCEPTION 'Patients cannot populate hospital response fields on INSERT.'
                            USING ERRCODE = '42501';
                    END IF;
                END IF;
                RETURN NEW;
            END IF;

            -- TG_OP = 'UPDATE': protect immutable ownership & provenance columns
            IF NEW.patient_id IS DISTINCT FROM OLD.patient_id
               OR NEW.patient_profile_id IS DISTINCT FROM OLD.patient_profile_id
               OR NEW.region_id IS DISTINCT FROM OLD.region_id
               OR NEW.display_code IS DISTINCT FROM OLD.display_code THEN
                RAISE EXCEPTION 'Emergency request ownership and region fields are immutable.'
                    USING ERRCODE = '42501';
            END IF;

            IF OLD.is_simulated = true AND NEW.is_simulated = false THEN
                RAISE EXCEPTION 'Simulated emergency requests cannot be relabeled as verified live records.'
                    USING ERRCODE = '42501';
            END IF;

            -- Enforce allowed state machine transitions
            IF NEW.status IS DISTINCT FROM OLD.status THEN
                IF OLD.status IN ('rejected', 'cancelled', 'completed') THEN
                    RAISE EXCEPTION 'Terminal emergency request status % cannot transition to %.', OLD.status, NEW.status
                        USING ERRCODE = '22023';
                ELSIF OLD.status = 'draft_local' AND NEW.status NOT IN ('submitted', 'cancelled') THEN
                    RAISE EXCEPTION 'Invalid emergency transition: % -> %.', OLD.status, NEW.status
                        USING ERRCODE = '22023';
                ELSIF OLD.status = 'submitted' AND NEW.status NOT IN ('pending_hospital', 'cancelled') THEN
                    RAISE EXCEPTION 'Invalid emergency transition: % -> %.', OLD.status, NEW.status
                        USING ERRCODE = '22023';
                ELSIF OLD.status = 'pending_hospital' AND NEW.status NOT IN ('accepted', 'rejected', 'cancelled') THEN
                    RAISE EXCEPTION 'Invalid emergency transition: % -> %.', OLD.status, NEW.status
                        USING ERRCODE = '22023';
                ELSIF OLD.status = 'accepted' AND NEW.status NOT IN ('completed', 'cancelled') THEN
                    RAISE EXCEPTION 'Invalid emergency transition: % -> %.', OLD.status, NEW.status
                        USING ERRCODE = '22023';
                END IF;
            END IF;

            -- Role-specific write restrictions
            IF v_role = 'patient' THEN
                IF NEW.selected_hospital_id IS DISTINCT FROM OLD.selected_hospital_id
                   OR NEW.match_score IS DISTINCT FROM OLD.match_score
                   OR NEW.hospital_responded_by IS DISTINCT FROM OLD.hospital_responded_by
                   OR NEW.hospital_responded_at IS DISTINCT FROM OLD.hospital_responded_at
                   OR NEW.hospital_response_reason IS DISTINCT FROM OLD.hospital_response_reason THEN
                    RAISE EXCEPTION 'Patients cannot modify hospital selection, score, or response fields.'
                        USING ERRCODE = '42501';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status
                   AND NEW.status IN ('accepted', 'rejected', 'completed') THEN
                    RAISE EXCEPTION 'Patients cannot set provider-controlled emergency status %.', NEW.status
                        USING ERRCODE = '42501';
                END IF;
            ELSIF v_role IN ('hospital_admin', 'doctor') THEN
                IF NEW.selected_hospital_id IS DISTINCT FROM OLD.selected_hospital_id THEN
                    RAISE EXCEPTION 'Hospital staff cannot reassign selected_hospital_id.'
                        USING ERRCODE = '42501';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status
                   AND NEW.status IN ('accepted', 'rejected')
                   AND (NEW.hospital_responded_by IS DISTINCT FROM v_uid) THEN
                    RAISE EXCEPTION 'Hospital decision must record authenticated responder as hospital_responded_by.'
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
        CREATE TRIGGER trg_emergency_requests_integrity
        BEFORE INSERT OR UPDATE ON pulseroute.emergency_requests
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_emergency_request_integrity();
        """
    )

    # 3. Emergency status event integrity (prevents spoofed actor or forged provider events)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.enforce_emergency_status_event_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        DECLARE
            v_role text := pulseroute.current_role_name();
            v_uid  uuid := pulseroute.current_user_id();
        BEGIN
            IF NEW.actor_id IS DISTINCT FROM v_uid THEN
                RAISE EXCEPTION 'Status event actor_id must match authenticated current_user_id.'
                    USING ERRCODE = '42501';
            END IF;
            IF v_role = 'patient' AND NEW.to_status IN ('accepted', 'rejected', 'completed') THEN
                RAISE EXCEPTION 'Patients cannot record provider-controlled status event %.', NEW.to_status
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_emergency_status_events_integrity
        BEFORE INSERT ON pulseroute.emergency_status_events
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_emergency_status_event_integrity();
        """
    )

    # 4. Ambulance dispatch integrity trigger (blocks patient-forged dispatch/assignment)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.enforce_ambulance_dispatch_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pulseroute
        AS $$
        DECLARE
            v_role text := pulseroute.current_role_name();
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF v_role = 'patient' THEN
                    IF NEW.status NOT IN ('request_submitted', 'awaiting_confirmation') THEN
                        RAISE EXCEPTION 'Patients cannot create ambulance dispatch with status %.', NEW.status
                            USING ERRCODE = '42501';
                    END IF;
                    IF NEW.ambulance_unit_id IS NOT NULL OR NEW.operator_id IS NOT NULL THEN
                        RAISE EXCEPTION 'Patients cannot assign ambulance units or operators.'
                            USING ERRCODE = '42501';
                    END IF;
                END IF;
                RETURN NEW;
            END IF;

            IF NEW.patient_id IS DISTINCT FROM OLD.patient_id
               OR NEW.emergency_request_id IS DISTINCT FROM OLD.emergency_request_id
               OR NEW.destination_hospital_id IS DISTINCT FROM OLD.destination_hospital_id THEN
                RAISE EXCEPTION 'Dispatch ownership, request link, and destination hospital are immutable.'
                    USING ERRCODE = '42501';
            END IF;

            IF OLD.is_simulated = true AND NEW.is_simulated = false THEN
                RAISE EXCEPTION 'Simulated dispatches cannot be relabeled as verified live records.'
                    USING ERRCODE = '42501';
            END IF;

            IF v_role = 'patient' THEN
                IF NEW.ambulance_unit_id IS DISTINCT FROM OLD.ambulance_unit_id
                   OR NEW.operator_id IS DISTINCT FROM OLD.operator_id
                   OR NEW.eta_mins IS DISTINCT FROM OLD.eta_mins
                   OR NEW.driver_name_snapshot IS DISTINCT FROM OLD.driver_name_snapshot
                   OR NEW.driver_phone_enc IS DISTINCT FROM OLD.driver_phone_enc
                   OR NEW.paramedic_name_snapshot IS DISTINCT FROM OLD.paramedic_name_snapshot THEN
                    RAISE EXCEPTION 'Patients cannot modify ambulance assignment, ETA, or crew fields.'
                        USING ERRCODE = '42501';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status <> 'cancelled' THEN
                    RAISE EXCEPTION 'Patients can only cancel an ambulance dispatch (denied status %).', NEW.status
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
        CREATE TRIGGER trg_ambulance_dispatches_integrity
        BEFORE INSERT OR UPDATE ON pulseroute.ambulance_dispatches
        FOR EACH ROW EXECUTE FUNCTION pulseroute.enforce_ambulance_dispatch_integrity();
        """
    )


def _create_safe_readonly_views() -> None:
    # Intentionally non-PHI aggregate/readiness views ONLY (no phone, address, notes, updated_by, legacy_id).
    op.execute(
        """
        CREATE OR REPLACE VIEW pulseroute.v_public_region_summary AS
        SELECT
            code,
            name,
            state_code,
            country_code,
            emergency_number,
            ambulance_reference,
            supported_languages,
            default_schemes,
            is_active
        FROM pulseroute.regions
        WHERE is_active = true;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW pulseroute.v_public_hospital_readiness AS
        SELECT
            id,
            region_id,
            name,
            district,
            tier,
            accreditation,
            verification_status,
            data_source,
            is_simulated,
            total_beds,
            available_beds,
            icu_total,
            icu_available,
            er_capacity,
            er_available,
            ventilators_available,
            doctors_on_duty,
            acceptance_status,
            avg_response_mins,
            last_capacity_updated_at,
            is_active
        FROM pulseroute.hospitals
        WHERE is_active = true;
        """
    )


def _create_rls_policies() -> None:
    # Enable and FORCE RLS on all 55 tables (deny-by-default).
    for tbl in ALL_TABLES:
        op.execute(f"ALTER TABLE pulseroute.{tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE pulseroute.{tbl} FORCE ROW LEVEL SECURITY;")

    # --- 1. Intentionally public non-PHI directory tables (pr_app_rw only; NEVER anon/PUBLIC) ---
    op.execute("CREATE POLICY regions_directory_select ON pulseroute.regions FOR SELECT TO pr_app_rw USING (is_active = true OR pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY regions_view_owner_select ON pulseroute.regions FOR SELECT TO pr_migrator USING (true);")
    op.execute("CREATE POLICY regions_admin_write ON pulseroute.regions FOR ALL TO pr_app_rw USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());")

    op.execute(
        "CREATE POLICY hospitals_directory_select ON pulseroute.hospitals FOR SELECT TO pr_app_rw "
        "USING (is_active = true OR pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND id = pulseroute.current_hospital_id()));"
    )
    op.execute("CREATE POLICY hospitals_view_owner_select ON pulseroute.hospitals FOR SELECT TO pr_migrator USING (true);")
    op.execute("CREATE POLICY hospitals_admin_insert ON pulseroute.hospitals FOR INSERT TO pr_app_rw WITH CHECK (pulseroute.is_platform_admin());")
    op.execute(
        "CREATE POLICY hospitals_scoped_update ON pulseroute.hospitals FOR UPDATE TO pr_app_rw "
        "USING (pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND id = pulseroute.current_hospital_id())) "
        "WITH CHECK (pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND id = pulseroute.current_hospital_id()));"
    )
    op.execute("CREATE POLICY hospitals_admin_delete ON pulseroute.hospitals FOR DELETE TO pr_app_rw USING (pulseroute.is_platform_admin());")

    for tbl in ("hospital_departments", "hospital_resources", "staff_profiles"):
        op.execute(f"CREATE POLICY {tbl}_directory_select ON pulseroute.{tbl} FOR SELECT TO pr_app_rw USING (true);")
        op.execute(
            f"CREATE POLICY {tbl}_scoped_write ON pulseroute.{tbl} FOR ALL TO pr_app_rw "
            "USING (pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())) "
            "WITH CHECK (pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id()));"
        )

    op.execute("CREATE POLICY capacity_snapshots_directory_select ON pulseroute.hospital_capacity_snapshots FOR SELECT TO pr_app_rw USING (true);")
    op.execute(
        "CREATE POLICY capacity_snapshots_insert ON pulseroute.hospital_capacity_snapshots FOR INSERT TO pr_app_rw "
        "WITH CHECK (pulseroute.is_platform_admin() OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id()));"
    )

    op.execute("CREATE POLICY ambulance_units_directory_select ON pulseroute.ambulance_units FOR SELECT TO pr_app_rw USING (true);")
    op.execute("CREATE POLICY ambulance_units_admin_write ON pulseroute.ambulance_units FOR ALL TO pr_app_rw USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());")

    # --- 2. Identity, RBAC, sessions, rate limiting (strict fail-closed) ---
    op.execute(
        "CREATE POLICY rate_limit_buckets_server ON pulseroute.rate_limit_buckets FOR ALL TO pr_app_rw "
        "USING (pulseroute.is_rate_limit_op()) "
        "WITH CHECK (pulseroute.is_rate_limit_op() AND hit_count >= 0);"
    )

    # Users: own row only; column-level UPDATE prevents mutating password_hash/is_active/email/etc.
    op.execute("CREATE POLICY users_select_own ON pulseroute.users FOR SELECT TO pr_app_rw USING (id = pulseroute.current_user_id() OR pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY users_insert_admin ON pulseroute.users FOR INSERT TO pr_app_rw WITH CHECK (pulseroute.is_platform_admin());")
    op.execute(
        "CREATE POLICY users_update_own ON pulseroute.users FOR UPDATE TO pr_app_rw "
        "USING (id = pulseroute.current_user_id()) "
        "WITH CHECK (id = pulseroute.current_user_id());"
    )

    # Zero self-role escalation: only platform_admin may mutate role assignments
    op.execute("CREATE POLICY user_roles_select_own ON pulseroute.user_role_assignments FOR SELECT TO pr_app_rw USING (user_id = pulseroute.current_user_id() OR pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY user_roles_admin_insert ON pulseroute.user_role_assignments FOR INSERT TO pr_app_rw WITH CHECK (pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY user_roles_admin_update ON pulseroute.user_role_assignments FOR UPDATE TO pr_app_rw USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());")
    op.execute("CREATE POLICY user_roles_admin_delete ON pulseroute.user_role_assignments FOR DELETE TO pr_app_rw USING (pulseroute.is_platform_admin());")

    op.execute(
        "CREATE POLICY user_sessions_own ON pulseroute.user_sessions FOR ALL TO pr_app_rw "
        "USING (user_id = pulseroute.current_user_id()) "
        "WITH CHECK (user_id = pulseroute.current_user_id());"
    )

    # --- 3. Patient profile, contacts, saved hospitals (NO broad platform_admin PHI policy) ---
    # Care-relationship check is a strict DAG: patient_profiles -> emergency_requests / appointments / consultations
    op.execute(
        """
        CREATE POLICY patient_profiles_select ON pulseroute.patient_profiles FOR SELECT TO pr_app_rw
        USING (
            user_id = pulseroute.current_user_id()
            OR (
                pulseroute.current_role_name() = 'doctor'
                AND (
                    EXISTS (
                        SELECT 1 FROM pulseroute.appointments a
                        WHERE a.patient_id = patient_profiles.user_id
                          AND pulseroute.is_assigned_staff(a.staff_id)
                          AND a.status NOT IN ('cancelled', 'no_show')
                    )
                    OR EXISTS (
                        SELECT 1 FROM pulseroute.consultations c
                        WHERE c.patient_id = patient_profiles.user_id
                          AND pulseroute.is_assigned_staff(c.staff_id)
                    )
                    OR EXISTS (
                        SELECT 1 FROM pulseroute.emergency_requests er
                        WHERE er.patient_profile_id = patient_profiles.id
                          AND er.selected_hospital_id = pulseroute.current_hospital_id()
                          AND er.status IN ('submitted', 'pending_hospital', 'accepted')
                    )
                )
            )
            OR (
                pulseroute.current_role_name() = 'hospital_admin'
                AND EXISTS (
                    SELECT 1 FROM pulseroute.emergency_requests er
                    WHERE er.patient_profile_id = patient_profiles.id
                      AND er.selected_hospital_id = pulseroute.current_hospital_id()
                      AND er.status IN ('pending_hospital', 'accepted')
                )
            )
        );
        """
    )
    op.execute(
        "CREATE POLICY patient_profiles_insert ON pulseroute.patient_profiles FOR INSERT TO pr_app_rw "
        "WITH CHECK (user_id = pulseroute.current_user_id());"
    )
    op.execute(
        "CREATE POLICY patient_profiles_update ON pulseroute.patient_profiles FOR UPDATE TO pr_app_rw "
        "USING (user_id = pulseroute.current_user_id()) "
        "WITH CHECK (user_id = pulseroute.current_user_id());"
    )

    op.execute(
        """
        CREATE POLICY emergency_contacts_own ON pulseroute.emergency_contacts FOR ALL TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM pulseroute.patient_profiles pp
                WHERE pp.id = emergency_contacts.patient_id
                  AND pp.user_id = pulseroute.current_user_id()
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM pulseroute.patient_profiles pp
                WHERE pp.id = emergency_contacts.patient_id
                  AND pp.user_id = pulseroute.current_user_id()
            )
        );
        """
    )

    op.execute(
        "CREATE POLICY saved_hospitals_own ON pulseroute.saved_hospitals FOR ALL TO pr_app_rw "
        "USING (user_id = pulseroute.current_user_id()) "
        "WITH CHECK (user_id = pulseroute.current_user_id());"
    )

    # --- 4. Clinical care (strict treatment relationship — NO hospital-wide doctor access, NO broad admin PHI) ---
    for tbl in ("consultations", "appointments"):
        op.execute(
            f"""
            CREATE POLICY {tbl}_select ON pulseroute.{tbl} FOR SELECT TO pr_app_rw
            USING (
                patient_id = pulseroute.current_user_id()
                OR pulseroute.is_assigned_staff(staff_id)
                OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            );
            """
        )
        op.execute(
            f"CREATE POLICY {tbl}_insert ON pulseroute.{tbl} FOR INSERT TO pr_app_rw "
            "WITH CHECK (patient_id = pulseroute.current_user_id());"
        )
        op.execute(
            f"""
            CREATE POLICY {tbl}_update ON pulseroute.{tbl} FOR UPDATE TO pr_app_rw
            USING (
                patient_id = pulseroute.current_user_id()
                OR pulseroute.is_assigned_staff(staff_id)
                OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            )
            WITH CHECK (
                patient_id = pulseroute.current_user_id()
                OR pulseroute.is_assigned_staff(staff_id)
                OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
            );
            """
        )

    op.execute(
        """
        CREATE POLICY prescriptions_select ON pulseroute.prescriptions FOR SELECT TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR pulseroute.is_assigned_staff(staff_id)
        );
        """
    )
    op.execute(
        "CREATE POLICY prescriptions_insert ON pulseroute.prescriptions FOR INSERT TO pr_app_rw "
        "WITH CHECK (pulseroute.is_assigned_staff(staff_id));"
    )
    op.execute(
        "CREATE POLICY prescriptions_update ON pulseroute.prescriptions FOR UPDATE TO pr_app_rw "
        "USING (pulseroute.is_assigned_staff(staff_id)) "
        "WITH CHECK (pulseroute.is_assigned_staff(staff_id));"
    )

    op.execute(
        """
        CREATE POLICY prescription_items_select ON pulseroute.prescription_items FOR SELECT TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM pulseroute.prescriptions rx
                WHERE rx.id = prescription_items.prescription_id
                  AND (rx.patient_id = pulseroute.current_user_id() OR pulseroute.is_assigned_staff(rx.staff_id))
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY prescription_items_insert ON pulseroute.prescription_items FOR INSERT TO pr_app_rw
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM pulseroute.prescriptions rx
                WHERE rx.id = prescription_items.prescription_id
                  AND pulseroute.is_assigned_staff(rx.staff_id)
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY prescription_items_update ON pulseroute.prescription_items FOR UPDATE TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM pulseroute.prescriptions rx
                WHERE rx.id = prescription_items.prescription_id
                  AND pulseroute.is_assigned_staff(rx.staff_id)
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM pulseroute.prescriptions rx
                WHERE rx.id = prescription_items.prescription_id
                  AND pulseroute.is_assigned_staff(rx.staff_id)
            )
        );
        """
    )

    op.execute(
        "CREATE POLICY medical_documents_select ON pulseroute.medical_documents FOR SELECT TO pr_app_rw "
        "USING (patient_id = pulseroute.current_user_id());"
    )
    op.execute(
        "CREATE POLICY medical_documents_insert ON pulseroute.medical_documents FOR INSERT TO pr_app_rw "
        "WITH CHECK (patient_id = pulseroute.current_user_id());"
    )
    op.execute(
        "CREATE POLICY medical_documents_update ON pulseroute.medical_documents FOR UPDATE TO pr_app_rw "
        "USING (patient_id = pulseroute.current_user_id()) "
        "WITH CHECK (patient_id = pulseroute.current_user_id());"
    )

    # --- 5. Emergency requests & ambulance operations (enforced jointly by RLS + workflow triggers) ---
    op.execute(
        """
        CREATE POLICY emergency_requests_select ON pulseroute.emergency_requests FOR SELECT TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND selected_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )
    op.execute(
        "CREATE POLICY emergency_requests_insert ON pulseroute.emergency_requests FOR INSERT TO pr_app_rw "
        "WITH CHECK (patient_id = pulseroute.current_user_id() OR pulseroute.is_platform_admin());"
    )
    op.execute(
        """
        CREATE POLICY emergency_requests_update ON pulseroute.emergency_requests FOR UPDATE TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND selected_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND selected_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )

    for tbl in ("emergency_status_events", "emergency_route_estimates"):
        op.execute(
            f"""
            CREATE POLICY {tbl}_select ON pulseroute.{tbl} FOR SELECT TO pr_app_rw
            USING (
                pulseroute.is_platform_admin()
                OR EXISTS (
                    SELECT 1 FROM pulseroute.emergency_requests er
                    WHERE er.id = {tbl}.emergency_request_id
                      AND (
                          er.patient_id = pulseroute.current_user_id()
                          OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND er.selected_hospital_id = pulseroute.current_hospital_id())
                      )
                )
            );
            """
        )
    op.execute(
        """
        CREATE POLICY emergency_status_events_insert ON pulseroute.emergency_status_events FOR INSERT TO pr_app_rw
        WITH CHECK (
            pulseroute.is_platform_admin()
            OR EXISTS (
                SELECT 1 FROM pulseroute.emergency_requests er
                WHERE er.id = emergency_status_events.emergency_request_id
                  AND (
                      er.patient_id = pulseroute.current_user_id()
                      OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND er.selected_hospital_id = pulseroute.current_hospital_id())
                  )
            )
        );
        """
    )
    op.execute(
        "CREATE POLICY emergency_route_estimates_admin_write ON pulseroute.emergency_route_estimates FOR ALL TO pr_app_rw "
        "USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());"
    )

    op.execute(
        """
        CREATE POLICY ambulance_dispatches_select ON pulseroute.ambulance_dispatches FOR SELECT TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND destination_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY ambulance_dispatches_insert ON pulseroute.ambulance_dispatches FOR INSERT TO pr_app_rw
        WITH CHECK (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'hospital_admin' AND destination_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY ambulance_dispatches_update ON pulseroute.ambulance_dispatches FOR UPDATE TO pr_app_rw
        USING (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'hospital_admin' AND destination_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            patient_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'hospital_admin' AND destination_hospital_id = pulseroute.current_hospital_id())
            OR pulseroute.is_platform_admin()
        );
        """
    )

    op.execute(
        """
        CREATE POLICY ambulance_location_pings_select ON pulseroute.ambulance_location_pings FOR SELECT TO pr_app_rw
        USING (
            pulseroute.is_platform_admin()
            OR EXISTS (
                SELECT 1 FROM pulseroute.ambulance_dispatches ad
                WHERE ad.id = ambulance_location_pings.dispatch_id
                  AND (
                      ad.patient_id = pulseroute.current_user_id()
                      OR (pulseroute.current_role_name() IN ('hospital_admin', 'doctor') AND ad.destination_hospital_id = pulseroute.current_hospital_id())
                  )
            )
        );
        """
    )
    op.execute(
        "CREATE POLICY ambulance_location_pings_insert ON pulseroute.ambulance_location_pings FOR INSERT TO pr_app_rw "
        "WITH CHECK (pulseroute.is_platform_admin());"
    )

    # --- 6. Consent, notifications (nullable recipient NEVER public!), audit (NO null actor!), integrations ---
    op.execute(
        "CREATE POLICY consent_records_select ON pulseroute.consent_records FOR SELECT TO pr_app_rw "
        "USING (user_id = pulseroute.current_user_id());"
    )
    op.execute(
        "CREATE POLICY consent_records_insert ON pulseroute.consent_records FOR INSERT TO pr_app_rw "
        "WITH CHECK (user_id = pulseroute.current_user_id());"
    )

    op.execute(
        """
        CREATE POLICY notifications_select ON pulseroute.notifications FOR SELECT TO pr_app_rw
        USING (
            recipient_user_id = pulseroute.current_user_id()
            OR (
                recipient_user_id IS NULL
                AND pulseroute.current_role_name() = 'hospital_admin'
                AND recipient_role = 'hospital_admin'
                AND hospital_id IS NOT NULL
                AND hospital_id = pulseroute.current_hospital_id()
            )
            OR pulseroute.is_platform_admin()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY notifications_insert ON pulseroute.notifications FOR INSERT TO pr_app_rw
        WITH CHECK (
            pulseroute.is_platform_admin()
            OR recipient_user_id = pulseroute.current_user_id()
            OR (pulseroute.current_role_name() = 'hospital_admin' AND hospital_id = pulseroute.current_hospital_id())
        );
        """
    )
    op.execute(
        """
        CREATE POLICY notifications_update ON pulseroute.notifications FOR UPDATE TO pr_app_rw
        USING (
            recipient_user_id = pulseroute.current_user_id()
            OR (
                recipient_user_id IS NULL
                AND pulseroute.current_role_name() = 'hospital_admin'
                AND recipient_role = 'hospital_admin'
                AND hospital_id IS NOT NULL
                AND hospital_id = pulseroute.current_hospital_id()
            )
            OR pulseroute.is_platform_admin()
        )
        WITH CHECK (
            recipient_user_id = pulseroute.current_user_id()
            OR (
                recipient_user_id IS NULL
                AND pulseroute.current_role_name() = 'hospital_admin'
                AND recipient_role = 'hospital_admin'
                AND hospital_id IS NOT NULL
                AND hospital_id = pulseroute.current_hospital_id()
            )
            OR pulseroute.is_platform_admin()
        );
        """
    )

    # Audit logs: forbid arbitrary actor_user_id IS NULL inserts from runtime
    op.execute(
        "CREATE POLICY audit_logs_select ON pulseroute.audit_logs FOR SELECT TO pr_app_rw "
        "USING (subject_user_id = pulseroute.current_user_id() OR pulseroute.is_platform_admin());"
    )
    op.execute(
        """
        CREATE POLICY audit_logs_insert ON pulseroute.audit_logs FOR INSERT TO pr_app_rw
        WITH CHECK (
            pulseroute.is_platform_admin()
            OR (
                pulseroute.current_user_id() IS NOT NULL
                AND actor_user_id = pulseroute.current_user_id()
                AND actor_role = pulseroute.current_role_name()
            )
        );
        """
    )

    op.execute(
        "CREATE POLICY integration_connections_admin ON pulseroute.integration_connections FOR ALL TO pr_app_rw "
        "USING (pulseroute.is_platform_admin()) WITH CHECK (pulseroute.is_platform_admin());"
    )


def _apply_least_privilege_grants() -> None:
    # Defense-in-depth revocation from PUBLIC and Supabase client roles
    op.execute(
        """
        DO $$
        DECLARE
            r text;
        BEGIN
            REVOKE ALL ON SCHEMA pulseroute FROM PUBLIC;
            REVOKE ALL ON ALL TABLES IN SCHEMA pulseroute FROM PUBLIC;
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA pulseroute FROM PUBLIC;
            REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pulseroute FROM PUBLIC;
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format('REVOKE ALL ON SCHEMA pulseroute FROM %I', r);
                    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA pulseroute FROM %I', r);
                    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA pulseroute FROM %I', r);
                    EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pulseroute FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """
    )

    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA pulseroute FROM pr_app_rw, pr_readonly;")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA pulseroute FROM pr_app_rw, pr_readonly;")
    op.execute("REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pulseroute FROM pr_app_rw, pr_readonly;")

    op.execute("GRANT USAGE ON SCHEMA pulseroute TO pr_app_rw, pr_readonly;")
    for fn_sig in CONTEXT_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION pulseroute.{fn_sig} TO pr_app_rw;")

    # Active-core tables ONLY (zero access to the 27 FUTURE tables or alembic_version)
    for tbl, privileges in APP_RW_GRANTS.items():
        op.execute(f"GRANT {privileges} ON TABLE pulseroute.{tbl} TO pr_app_rw;")

    # Column-level UPDATE grant on `users` — protects password_hash, email, is_active, etc.
    op.execute(f"GRANT UPDATE ({USERS_SAFE_UPDATE_COLUMNS}) ON TABLE pulseroute.users TO pr_app_rw;")

    # Read-only role: strictly 2 sanitized non-PHI views (zero direct table access)
    op.execute("GRANT SELECT ON pulseroute.v_public_region_summary TO pr_readonly;")
    op.execute("GRANT SELECT ON pulseroute.v_public_hospital_readiness TO pr_readonly;")


def _assert_all_tables_empty_ignoring_rls() -> None:
    """
    Transactional empty-table check for `downgrade()`.
    Temporarily disables FORCE RLS inside the current transaction on each table before
    probing `EXISTS (... LIMIT 1)` so populated rows cannot hide behind FORCE RLS.
    If ANY row exists, raising an exception atomically rolls back NO FORCE RLS.
    There is NO bypass flag.
    """
    for tbl in ALL_TABLES:
        op.execute(f"ALTER TABLE pulseroute.{tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pulseroute.{tbl} LIMIT 1) THEN
                    RAISE EXCEPTION
                        'Refusing downgrade of revision 0004: table pulseroute.{tbl} is non-empty. '
                        'Security protections cannot be removed from a populated database.';
                END IF;
            END $$;
            """
        )


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    _create_helper_functions()
    _create_triggers()
    _create_safe_readonly_views()
    _create_rls_policies()
    _apply_least_privilege_grants()


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # Must prove every single table is truly empty (never fooled by FORCE RLS; no bypass flag).
    _assert_all_tables_empty_ignoring_rls()

    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA pulseroute FROM pr_app_rw, pr_readonly;")
    op.execute("REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pulseroute FROM pr_app_rw, pr_readonly;")

    op.execute("DROP VIEW IF EXISTS pulseroute.v_public_hospital_readiness RESTRICT;")
    op.execute("DROP VIEW IF EXISTS pulseroute.v_public_region_summary RESTRICT;")

    op.execute("DROP TRIGGER IF EXISTS trg_ambulance_dispatches_integrity ON pulseroute.ambulance_dispatches;")
    op.execute("DROP TRIGGER IF EXISTS trg_emergency_status_events_integrity ON pulseroute.emergency_status_events;")
    op.execute("DROP TRIGGER IF EXISTS trg_emergency_requests_integrity ON pulseroute.emergency_requests;")

    for tbl in APPEND_ONLY_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_no_truncate ON pulseroute.{tbl};")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_no_update_delete ON pulseroute.{tbl};")

    for tbl in ALL_TABLES:
        op.execute(
            f"""
            DO $$
            DECLARE pol record;
            BEGIN
                FOR pol IN
                    SELECT policyname FROM pg_policies
                    WHERE schemaname = 'pulseroute' AND tablename = '{tbl}'
                LOOP
                    EXECUTE format('DROP POLICY IF EXISTS %I ON pulseroute.{tbl}', pol.policyname);
                END LOOP;
            END $$;
            """
        )
        op.execute(f"ALTER TABLE pulseroute.{tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE pulseroute.{tbl} DISABLE ROW LEVEL SECURITY;")

    for fn_sig in WORKFLOW_TRIGGER_FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS pulseroute.{fn_sig} RESTRICT;")
    for fn_sig in reversed(CONTEXT_FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS pulseroute.{fn_sig} RESTRICT;")
