-- =============================================================================
-- PULSEROUTE — Phase 2.2A Hardened Database Provisioning SQL
-- Target: Supabase PostgreSQL 17.12 (Mumbai ap-south-1 — synthetic dev project)
-- =============================================================================
-- Security invariants:
--   1. NO hardcoded or plaintext passwords anywhere in this script.
--      SCRAM-SHA-256 verifiers are generated locally by provision_local.py
--      and applied inside the same transaction so plaintext passwords NEVER
--      appear in terminal output, exceptions, or PostgreSQL statement logs.
--   2. Strict pre-flight guard refuses execution if unexpected roles,
--      schemas, or tables already exist (protects against wrong target / data).
--   3. Dedicated private schema `pulseroute` owned by `pr_migrator`:
--      - Completely revoked from PUBLIC, anon, authenticated, and service_role.
--      - Zero blanket table grants to `pr_app_rw` or `pr_readonly`!
--        Explicit table-level grants (and zero UPDATE/DELETE/TRUNCATE on
--        append-only tables) are issued ONLY in reviewed Alembic migrations.
--      - Default EXECUTE on future functions created by `pr_migrator` is
--        revoked from PUBLIC, anon, authenticated, and service_role.
--   4. Does NOT modify unrelated Supabase-managed schemas, extensions, or
--      grants on `public` (only ensures our 3 custom roles cannot create in
--      `public` or assume any privileged role).
--   5. Least-privilege roles: LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
--      NOINHERIT NOREPLICATION NOBYPASSRLS, bounded connection limits.
-- =============================================================================

SET lock_timeout = '5s';
SET statement_timeout = '30s';

-- 0. Pre-flight safety guard: refuse unexpected roles, schemas, or existing app data
DO $$
DECLARE
  v_existing_roles  INTEGER;
  v_pulseroute_objs INTEGER;
  v_public_tables   INTEGER;
  v_cur_db          TEXT := current_database();
BEGIN
  IF v_cur_db <> 'postgres' THEN
    RAISE EXCEPTION 'PREFLIGHT_ABORT: Expected database postgres, got %', v_cur_db;
  END IF;

  SELECT COUNT(*) INTO v_existing_roles
  FROM pg_roles
  WHERE rolname IN ('pr_migrator', 'pr_app_rw', 'pr_readonly');
  IF v_existing_roles > 0 THEN
    RAISE EXCEPTION 'PREFLIGHT_ABORT: Found % unexpected existing pr_* role(s). Refusing to overwrite credentials or roles.', v_existing_roles;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'pulseroute') THEN
    SELECT COUNT(*) INTO v_pulseroute_objs
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'pulseroute';
    RAISE EXCEPTION 'PREFLIGHT_ABORT: Schema pulseroute already exists (objects=%). Refusing blind overwrite.', v_pulseroute_objs;
  END IF;

  SELECT COUNT(*) INTO v_public_tables
  FROM pg_tables
  WHERE schemaname = 'public';
  IF v_public_tables > 0 THEN
    RAISE EXCEPTION 'PREFLIGHT_ABORT: Expected empty dev public schema, found % table(s). Confirm target project.', v_public_tables;
  END IF;
END
$$;

-- 1. Preserve existing `pgcrypto` (1.3); enable required `citext` (1.6) & `postgis` (3.3.7)
--    in Supabase's dedicated `extensions` schema.
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS citext   WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS postgis  WITH SCHEMA extensions;

-- 2. Create least-privilege PULSEROUTE roles (SCRAM-SHA-256 verifiers applied next in Python)
CREATE ROLE pr_migrator
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 5;

CREATE ROLE pr_app_rw
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 15;

CREATE ROLE pr_readonly
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 5;

-- Safe per-role defaults (search_path, timeouts, read-only guard on pr_readonly)
ALTER ROLE pr_migrator SET search_path = pulseroute, extensions;
ALTER ROLE pr_migrator SET lock_timeout = '5s';
ALTER ROLE pr_migrator SET statement_timeout = '60s';

ALTER ROLE pr_app_rw   SET search_path = pulseroute, extensions;
ALTER ROLE pr_app_rw   SET statement_timeout = '15s';
ALTER ROLE pr_app_rw   SET idle_in_transaction_session_timeout = '30s';

ALTER ROLE pr_readonly SET search_path = pulseroute, extensions;
ALTER ROLE pr_readonly SET statement_timeout = '10s';
ALTER ROLE pr_readonly SET default_transaction_read_only = on;

-- 3. PostgreSQL 17 non-superuser ownership handoff (one-way: pr_migrator gets NO admin rights)
GRANT pr_migrator TO postgres WITH SET TRUE, INHERIT FALSE;

-- 4. Create dedicated private schema owned by `pr_migrator`
CREATE SCHEMA pulseroute AUTHORIZATION pr_migrator;

-- 5. Deny ALL access on `pulseroute` to PUBLIC, anon, authenticated, and service_role
REVOKE ALL ON SCHEMA pulseroute FROM PUBLIC;
REVOKE ALL ON SCHEMA pulseroute FROM anon;
REVOKE ALL ON SCHEMA pulseroute FROM authenticated;
REVOKE ALL ON SCHEMA pulseroute FROM service_role;

-- 6. Grant minimal schema privileges (extensions USAGE required for PostGIS/citext/pgcrypto)
GRANT USAGE ON SCHEMA extensions TO pr_migrator, pr_app_rw, pr_readonly;

-- pr_migrator: DDL owner inside `pulseroute` only
GRANT USAGE, CREATE ON SCHEMA pulseroute TO pr_migrator;

-- pr_app_rw & pr_readonly: USAGE ONLY on `pulseroute` (ZERO CREATE / ZERO DDL!)
GRANT USAGE ON SCHEMA pulseroute TO pr_app_rw;
GRANT USAGE ON SCHEMA pulseroute TO pr_readonly;

-- Ensure our custom roles cannot create objects in `public` (without altering Supabase's own defaults)
REVOKE CREATE ON SCHEMA public FROM pr_migrator, pr_app_rw, pr_readonly;

-- 7. Least-privilege default privileges for future objects created by `pr_migrator` in `pulseroute`:
--    Execute as `pr_migrator` via `SET LOCAL ROLE` (PG 17 non-superuser requirement when INHERIT=FALSE).
--    - Revoke EVERYTHING from PUBLIC, anon, authenticated, service_role (including function EXECUTE!).
--    - NO blanket SELECT/INSERT/UPDATE/DELETE grants to pr_app_rw or pr_readonly!
--      Reviewed Alembic migrations (Phase 2.2D) will issue explicit table-level grants,
--      and append-only tables will NEVER receive UPDATE/DELETE/TRUNCATE for runtime roles.
SET LOCAL ROLE pr_migrator;

ALTER DEFAULT PRIVILEGES IN SCHEMA pulseroute
  REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA pulseroute
  REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA pulseroute
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA pulseroute
  REVOKE ALL ON TYPES FROM PUBLIC, anon, authenticated, service_role;

-- Revoke global default function EXECUTE for `pr_migrator` in any schema as defense-in-depth
ALTER DEFAULT PRIVILEGES
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

RESET ROLE;
