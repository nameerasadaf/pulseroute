"""Narrowly scoped SECURITY DEFINER auth & pre-auth audit RPCs for FastAPI runtime.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting approval).

Security design:
- Five tightly scoped SECURITY DEFINER functions owned by `pr_migrator` with
  `SET search_path = pg_catalog, pulseroute` and zero dynamic SQL.
- Explicit EXECUTE revoked from PUBLIC/anon/authenticated/service_role and granted
  strictly to `pr_app_rw`.
- Adds minimal owner (`TO pr_migrator`) RLS policies strictly on the 5 tables touched
  by these RPCs (`users`, `user_role_assignments`, `patient_profiles`, `user_sessions`,
  `audit_logs`) because FORCE ROW LEVEL SECURITY applies even to function owners
  without BYPASSRLS. `pr_app_rw` gains ZERO additional table privileges.
- `auth_register_patient` hardcodes role = 'patient' and validates Argon2id hash prefix.
- `auth_change_password` enforces `p_user_id = current_user_id()` and Argon2id prefix.
- `record_preauth_audit_event` restricts `event_type IN ('auth', 'rate_limit')` and forces
  `actor_user_id = NULL, actor_role = 'anonymous'`.
"""

from __future__ import annotations

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

RPC_SIGNATURES = (
    "auth_lookup_user_for_login(extensions.citext)",
    "auth_register_patient(uuid, extensions.citext, text, text, bytea, text, smallint)",
    "auth_lookup_session_by_jti_hash(text)",
    "auth_change_password(uuid, text)",
    "record_preauth_audit_event(text, text, text, text, inet, jsonb)",
)


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # Minimal owner policies strictly for SECURITY DEFINER RPC execution under FORCE RLS
    op.execute("CREATE POLICY users_rpc_owner_select ON pulseroute.users FOR SELECT TO pr_migrator USING (true);")
    op.execute("CREATE POLICY users_rpc_owner_insert ON pulseroute.users FOR INSERT TO pr_migrator WITH CHECK (true);")
    op.execute("CREATE POLICY users_rpc_owner_update ON pulseroute.users FOR UPDATE TO pr_migrator USING (true) WITH CHECK (true);")
    op.execute("CREATE POLICY user_roles_rpc_owner_select ON pulseroute.user_role_assignments FOR SELECT TO pr_migrator USING (true);")
    op.execute("CREATE POLICY user_roles_rpc_owner_insert ON pulseroute.user_role_assignments FOR INSERT TO pr_migrator WITH CHECK (role = 'patient');")
    op.execute("CREATE POLICY patient_profiles_rpc_owner_insert ON pulseroute.patient_profiles FOR INSERT TO pr_migrator WITH CHECK (true);")
    op.execute("CREATE POLICY user_sessions_rpc_owner_select ON pulseroute.user_sessions FOR SELECT TO pr_migrator USING (true);")
    op.execute("CREATE POLICY audit_logs_rpc_owner_insert ON pulseroute.audit_logs FOR INSERT TO pr_migrator WITH CHECK (actor_user_id IS NULL AND actor_role = 'anonymous' AND event_type IN ('auth', 'rate_limit'));")

    # 1. Pre-auth login lookup by email (minimal auth fields only; zero PHI)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.auth_lookup_user_for_login(p_email extensions.citext)
        RETURNS TABLE (
            id uuid,
            legacy_id text,
            email text,
            password_hash text,
            full_name text,
            is_active boolean,
            is_simulated boolean,
            primary_role text,
            hospital_id uuid
        )
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog, pulseroute, extensions
        AS $$
            SELECT
                u.id,
                u.legacy_id::text,
                u.email::text,
                u.password_hash,
                u.full_name,
                u.is_active,
                u.is_simulated,
                COALESCE(ra.role, 'patient')::text AS primary_role,
                ra.hospital_id
            FROM pulseroute.users u
            LEFT JOIN LATERAL (
                SELECT r.role, r.hospital_id
                FROM pulseroute.user_role_assignments r
                WHERE r.user_id = u.id AND r.revoked_at IS NULL
                ORDER BY r.granted_at ASC
                LIMIT 1
            ) ra ON true
            WHERE u.email = p_email
              AND u.deleted_at IS NULL
            LIMIT 1;
        $$;
        """
    )

    # 2. Least-privilege patient self-registration (strictly role='patient', Argon2id required)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.auth_register_patient(
            p_id uuid,
            p_email extensions.citext,
            p_password_hash text,
            p_full_name text,
            p_phone_enc bytea,
            p_phone_bidx text,
            p_age smallint
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pulseroute, extensions
        AS $$
        BEGIN
            IF p_password_hash IS NULL OR p_password_hash NOT LIKE '$argon2%' THEN
                RAISE EXCEPTION 'Password hash must use Argon2id format.' USING ERRCODE = '22023';
            END IF;
            IF p_full_name IS NULL OR length(btrim(p_full_name)) < 2 THEN
                RAISE EXCEPTION 'Full name is required.' USING ERRCODE = '22023';
            END IF;

            INSERT INTO pulseroute.users (
                id, email, password_hash, full_name, phone_enc, phone_bidx, is_active, is_simulated
            ) VALUES (
                p_id, p_email, p_password_hash, btrim(p_full_name), p_phone_enc, p_phone_bidx, true, false
            );

            INSERT INTO pulseroute.user_role_assignments (
                id, user_id, role
            ) VALUES (
                extensions.gen_random_uuid(), p_id, 'patient'
            );

            INSERT INTO pulseroute.patient_profiles (
                id, user_id, age_reported
            ) VALUES (
                extensions.gen_random_uuid(), p_id, p_age
            );

            RETURN p_id;
        END;
        $$;
        """
    )

    # 3. Pre-auth session lookup by SHA-256 jti_hash (never raw JWT)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.auth_lookup_session_by_jti_hash(p_jti_hash text)
        RETURNS TABLE (
            session_id uuid,
            user_id uuid,
            expires_at timestamptz,
            revoked_at timestamptz,
            user_is_active boolean,
            primary_role text,
            hospital_id uuid
        )
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        SET search_path = pg_catalog, pulseroute
        AS $$
            SELECT
                s.id,
                s.user_id,
                s.expires_at,
                s.revoked_at,
                u.is_active,
                COALESCE(ra.role, 'patient')::text AS primary_role,
                ra.hospital_id
            FROM pulseroute.user_sessions s
            JOIN pulseroute.users u ON u.id = s.user_id
            LEFT JOIN LATERAL (
                SELECT r.role, r.hospital_id
                FROM pulseroute.user_role_assignments r
                WHERE r.user_id = u.id AND r.revoked_at IS NULL
                ORDER BY r.granted_at ASC
                LIMIT 1
            ) ra ON true
            WHERE s.jti_hash = p_jti_hash
              AND u.deleted_at IS NULL
            LIMIT 1;
        $$;
        """
    )

    # 4. Controlled self-service password change (Argon2id required; strict own-user check)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.auth_change_password(
            p_user_id uuid,
            p_new_password_hash text
        )
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pulseroute
        AS $$
        BEGIN
            IF p_user_id IS NULL OR p_user_id IS DISTINCT FROM pulseroute.current_user_id() THEN
                RAISE EXCEPTION 'Users may only change their own password.' USING ERRCODE = '42501';
            END IF;
            IF p_new_password_hash IS NULL OR p_new_password_hash NOT LIKE '$argon2%' THEN
                RAISE EXCEPTION 'Password hash must use Argon2id format.' USING ERRCODE = '22023';
            END IF;
            UPDATE pulseroute.users
            SET password_hash = p_new_password_hash,
                updated_at = now()
            WHERE id = p_user_id AND is_active = true AND deleted_at IS NULL;
            RETURN FOUND;
        END;
        $$;
        """
    )

    # 5. Narrow pre-auth/rate-limit audit writer (forces actor_user_id = NULL, actor_role = 'anonymous')
    op.execute(
        """
        CREATE OR REPLACE FUNCTION pulseroute.record_preauth_audit_event(
            p_event_id text,
            p_event_type text,
            p_action text,
            p_outcome text,
            p_ip inet,
            p_metadata jsonb
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pulseroute, extensions
        AS $$
        BEGIN
            IF p_event_type NOT IN ('auth', 'rate_limit') THEN
                RAISE EXCEPTION 'Pre-auth audit event_type % is forbidden.', p_event_type
                    USING ERRCODE = '42501';
            END IF;
            INSERT INTO pulseroute.audit_logs (
                id, event_id, event_type, action, outcome,
                actor_user_id, actor_role, ip_address, metadata_sanitized
            ) VALUES (
                extensions.gen_random_uuid(),
                p_event_id,
                p_event_type,
                left(COALESCE(p_action, ''), 64),
                left(COALESCE(p_outcome, ''), 32),
                NULL,
                'anonymous',
                p_ip,
                COALESCE(p_metadata, '{}'::jsonb)
            );
        END;
        $$;
        """
    )

    # Strict EXECUTE grants: ONLY pr_app_rw (never PUBLIC/anon/authenticated/service_role/pr_readonly)
    for sig in RPC_SIGNATURES:
        op.execute(f"REVOKE ALL ON FUNCTION pulseroute.{sig} FROM PUBLIC, pr_readonly;")
        op.execute(f"GRANT EXECUTE ON FUNCTION pulseroute.{sig} TO pr_app_rw;")
    op.execute(
        """
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA pulseroute FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    for sig in reversed(RPC_SIGNATURES):
        op.execute(f"DROP FUNCTION IF EXISTS pulseroute.{sig} RESTRICT;")
    op.execute("DROP POLICY IF EXISTS audit_logs_rpc_owner_insert ON pulseroute.audit_logs;")
    op.execute("DROP POLICY IF EXISTS user_sessions_rpc_owner_select ON pulseroute.user_sessions;")
    op.execute("DROP POLICY IF EXISTS patient_profiles_rpc_owner_insert ON pulseroute.patient_profiles;")
    op.execute("DROP POLICY IF EXISTS user_roles_rpc_owner_insert ON pulseroute.user_role_assignments;")
    op.execute("DROP POLICY IF EXISTS user_roles_rpc_owner_select ON pulseroute.user_role_assignments;")
    op.execute("DROP POLICY IF EXISTS users_rpc_owner_update ON pulseroute.users;")
    op.execute("DROP POLICY IF EXISTS users_rpc_owner_insert ON pulseroute.users;")
    op.execute("DROP POLICY IF EXISTS users_rpc_owner_select ON pulseroute.users;")
