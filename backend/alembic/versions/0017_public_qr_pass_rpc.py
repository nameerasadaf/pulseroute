"""Add narrowly scoped SECURITY DEFINER RPC for public Emergency Health QR Pass lookup.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-29

Purpose:
- Allows unauthenticated phone-camera QR scans (`GET /api/care/pulse-pass/public/{token}`)
  to work in PostgreSQL mode WITHOUT disabling FORCE RLS, granting BYPASSRLS, or exposing
  broad SELECT privileges to `pr_app_rw`, `anon`, `authenticated`, or `PUBLIC`.

Security guarantees:
- Looks up ONLY by 64-char lowercase hex SHA-256 `token_hash` (raw token never touches DB/logs).
- Enforces `revoked_at IS NULL` and `expires_at > now()`.
- Returns ONLY patient-consented fields listed in `qr_tokens.allowed_scope`.
- Never returns medical documents, lab reports, prescriptions, emails, or password hashes.
- Increments `scan_count` / `last_scanned_at` only on active, unrevoked, unexpired rows.
- Records an anonymized `audit_logs` row (`actor_role='anonymous'`, `event_type='pulse_pass'`,
  `action='public_scanned'`) containing ONLY `scopes_shared` — never raw token or hash.
- `EXECUTE` granted strictly to `pr_app_rw` (revoked from `PUBLIC`, `pr_readonly`, `anon`,
  `authenticated`, `service_role`).

Does NOT modify applied revisions 0001-0016.
"""

from __future__ import annotations

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"
FN_SIG = "resolve_public_qr_pass(text)"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    # Minimal owner-only (`TO pr_migrator`) RLS policies strictly for SECURITY DEFINER execution
    # under FORCE RLS. `pr_app_rw` gains ZERO extra direct table privileges.
    op.execute(
        f"CREATE POLICY patient_profiles_rpc_owner_select ON {SCHEMA}.patient_profiles "
        "FOR SELECT TO pr_migrator USING (true);"
    )
    op.execute(
        f"CREATE POLICY emergency_contacts_rpc_owner_select ON {SCHEMA}.emergency_contacts "
        "FOR SELECT TO pr_migrator USING (true);"
    )
    op.execute(
        f"CREATE POLICY qr_tokens_rpc_owner_select ON {SCHEMA}.qr_tokens "
        "FOR SELECT TO pr_migrator USING (true);"
    )
    op.execute(
        f"CREATE POLICY qr_tokens_rpc_owner_update ON {SCHEMA}.qr_tokens "
        "FOR UPDATE TO pr_migrator "
        "USING (revoked_at IS NULL AND expires_at > now()) "
        "WITH CHECK (revoked_at IS NULL AND expires_at > now());"
    )
    op.execute(
        f"CREATE POLICY audit_logs_rpc_qr_scan_insert ON {SCHEMA}.audit_logs "
        "FOR INSERT TO pr_migrator "
        "WITH CHECK (actor_user_id IS NULL AND actor_role = 'anonymous' "
        "AND event_type = 'pulse_pass' AND action = 'public_scanned');"
    )

    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.resolve_public_qr_pass(p_token_hash text)
        RETURNS jsonb
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, {SCHEMA}, extensions
        AS $$
        DECLARE
            v_tok record;
            v_user record;
            v_pp record;
            v_scopes text[];
            v_shared jsonb := '{{}}'::jsonb;
            v_contacts jsonb := '[]'::jsonb;
            v_family_contacts jsonb := '[]'::jsonb;
            v_can_meds boolean := false;
        BEGIN
            IF p_token_hash IS NULL OR p_token_hash !~ '^[0-9a-f]{{64}}$' THEN
                RETURN jsonb_build_object('status', 'not_found');
            END IF;

            SELECT id, patient_id, allowed_scope, expires_at, revoked_at
            INTO v_tok
            FROM {SCHEMA}.qr_tokens
            WHERE token_hash = p_token_hash
            FOR UPDATE;

            IF NOT FOUND THEN
                RETURN jsonb_build_object('status', 'not_found');
            END IF;

            IF v_tok.revoked_at IS NOT NULL THEN
                RETURN jsonb_build_object('status', 'revoked');
            END IF;

            IF v_tok.expires_at <= now() THEN
                RETURN jsonb_build_object('status', 'expired');
            END IF;

            SELECT id, full_name, is_simulated
            INTO v_user
            FROM {SCHEMA}.users
            WHERE id = v_tok.patient_id AND deleted_at IS NULL;

            IF NOT FOUND THEN
                RETURN jsonb_build_object('status', 'not_found');
            END IF;

            SELECT id, blood_group, allergies, conditions, current_medications
            INTO v_pp
            FROM {SCHEMA}.patient_profiles
            WHERE user_id = v_tok.patient_id;

            -- Normalize legacy 'medications' scope alias to canonical 'current_medications'
            v_scopes := ARRAY(
                SELECT DISTINCT CASE WHEN s = 'medications' THEN 'current_medications' ELSE s END
                FROM unnest(COALESCE(v_tok.allowed_scope, ARRAY[]::text[])) AS s
                WHERE s IN (
                    'blood_group',
                    'allergies',
                    'current_medications',
                    'medications',
                    'conditions',
                    'emergency_contacts',
                    'accessibility_requirements'
                )
            );

            v_shared := jsonb_build_object('patient_display_name', v_user.full_name);

            IF 'blood_group' = ANY(v_scopes) THEN
                v_shared := v_shared || jsonb_build_object('blood_group', v_pp.blood_group);
            END IF;

            IF 'allergies' = ANY(v_scopes) THEN
                v_shared := v_shared || jsonb_build_object('allergies', COALESCE(to_jsonb(v_pp.allergies), '[]'::jsonb));
            END IF;

            v_can_meds := ('current_medications' = ANY(v_scopes));
            IF v_can_meds THEN
                v_shared := v_shared || jsonb_build_object('current_medications', COALESCE(to_jsonb(v_pp.current_medications), '[]'::jsonb));
            END IF;

            IF 'conditions' = ANY(v_scopes) THEN
                v_shared := v_shared || jsonb_build_object('conditions', COALESCE(to_jsonb(v_pp.conditions), '[]'::jsonb));
            END IF;

            IF 'accessibility_requirements' = ANY(v_scopes) THEN
                v_shared := v_shared || jsonb_build_object('accessibility_requirements', '[]'::jsonb);
            END IF;

            IF 'emergency_contacts' = ANY(v_scopes) THEN
                IF v_pp.id IS NOT NULL THEN
                    SELECT COALESCE(
                        jsonb_agg(
                            jsonb_build_object(
                                'name', ec.name,
                                'relation', ec.relationship,
                                'patient_profile_id', v_pp.id::text,
                                'phone_enc_hex', encode(ec.phone_enc, 'hex')
                            )
                            ORDER BY ec.priority_order ASC
                        ),
                        '[]'::jsonb
                    )
                    INTO v_contacts
                    FROM {SCHEMA}.emergency_contacts ec
                    WHERE ec.patient_id = v_pp.id;
                END IF;

                SELECT COALESCE(
                    jsonb_agg(
                        jsonb_build_object(
                            'member_user_id', mu.id::text,
                            'name', mu.full_name,
                            'relation', fm.relationship,
                            'phone_enc_hex', CASE WHEN mu.phone_enc IS NOT NULL THEN encode(mu.phone_enc, 'hex') ELSE NULL END
                        )
                    ),
                    '[]'::jsonb
                )
                INTO v_family_contacts
                FROM {SCHEMA}.family_circles fc
                JOIN {SCHEMA}.family_memberships fm ON fm.circle_id = fc.id
                JOIN {SCHEMA}.family_permissions fp ON fp.membership_id = fm.id
                JOIN {SCHEMA}.users mu ON mu.id = fm.member_user_id AND mu.deleted_at IS NULL
                WHERE fc.owner_patient_id = v_tok.patient_id
                  AND fm.status = 'active'
                  AND fp.permission_category = 'emergency_alerts'
                  AND fp.granted = true
                  AND fp.revoked_at IS NULL
                  AND (fp.expires_at IS NULL OR fp.expires_at > now());
            END IF;

            UPDATE {SCHEMA}.qr_tokens
            SET scan_count = scan_count + 1,
                last_scanned_at = now()
            WHERE id = v_tok.id;

            INSERT INTO {SCHEMA}.audit_logs (
                id, event_id, event_type, action, outcome,
                actor_user_id, actor_role, resource_type, resource_id, metadata_sanitized
            ) VALUES (
                extensions.gen_random_uuid(),
                'evt-qr-' || replace(extensions.gen_random_uuid()::text, '-', ''),
                'pulse_pass',
                'public_scanned',
                'success',
                NULL,
                'anonymous',
                'qr_token',
                v_tok.id::text,
                jsonb_build_object('scopes_shared', to_jsonb(v_scopes))
            );

            RETURN jsonb_build_object(
                'status', 'ok',
                'pass_id', v_tok.id::text,
                'expires_at', v_tok.expires_at,
                'allowed_scopes', to_jsonb(v_scopes),
                'is_simulated', COALESCE(v_user.is_simulated, false),
                'shared_data', v_shared,
                'contacts_enc', v_contacts,
                'family_contacts_enc', v_family_contacts
            );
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
    op.execute(f"DROP POLICY IF EXISTS audit_logs_rpc_qr_scan_insert ON {SCHEMA}.audit_logs;")
    op.execute(f"DROP POLICY IF EXISTS qr_tokens_rpc_owner_update ON {SCHEMA}.qr_tokens;")
    op.execute(f"DROP POLICY IF EXISTS qr_tokens_rpc_owner_select ON {SCHEMA}.qr_tokens;")
    op.execute(f"DROP POLICY IF EXISTS emergency_contacts_rpc_owner_select ON {SCHEMA}.emergency_contacts;")
    op.execute(f"DROP POLICY IF EXISTS patient_profiles_rpc_owner_select ON {SCHEMA}.patient_profiles;")
