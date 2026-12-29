-- =============================================================================
-- PULSEROUTE — Phase 2.2A Hardened Provisioning Rollback SQL
-- STATUS: REVIEW ONLY — NEVER USE CASCADE
-- =============================================================================
-- Guarantees:
--   - Uses `DROP SCHEMA ... RESTRICT` so it REFUSES to execute if any table
--     or object exists inside `pulseroute`.
--   - Never removes pre-existing extensions (`pgcrypto`, `uuid-ossp`, or
--     Supabase-managed objects/grants).
-- =============================================================================

SET lock_timeout = '5s';
SET statement_timeout = '30s';

-- 1. Safety check: abort if `pulseroute` contains any objects
DO $$
DECLARE
  v_cnt INTEGER;
BEGIN
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'pulseroute') THEN
    SELECT COUNT(*) INTO v_cnt
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'pulseroute';
    IF v_cnt > 0 THEN
      RAISE EXCEPTION 'ROLLBACK_ABORT: Schema pulseroute is not empty (% object(s)). Refusing destructive rollback.', v_cnt;
    END IF;
  END IF;
END
$$;

-- 2. Reverse default privileges owned by `pr_migrator`
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pr_migrator') THEN
    ALTER DEFAULT PRIVILEGES FOR ROLE pr_migrator IN SCHEMA pulseroute
      REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;
    ALTER DEFAULT PRIVILEGES FOR ROLE pr_migrator IN SCHEMA pulseroute
      REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;
    ALTER DEFAULT PRIVILEGES FOR ROLE pr_migrator IN SCHEMA pulseroute
      REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC, anon, authenticated, service_role, pr_app_rw, pr_readonly;
    ALTER DEFAULT PRIVILEGES FOR ROLE pr_migrator IN SCHEMA pulseroute
      REVOKE ALL ON TYPES FROM PUBLIC, anon, authenticated, service_role;
  END IF;
END
$$;

-- 3. Drop private schema ONLY when empty (RESTRICT prevents data loss)
DROP SCHEMA IF EXISTS pulseroute RESTRICT;

-- 4. Revoke extension grants and drop only our 3 custom roles
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pr_readonly') THEN
    REVOKE USAGE ON SCHEMA extensions FROM pr_readonly;
    DROP ROLE pr_readonly;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pr_app_rw') THEN
    REVOKE USAGE ON SCHEMA extensions FROM pr_app_rw;
    DROP ROLE pr_app_rw;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pr_migrator') THEN
    REVOKE USAGE ON SCHEMA extensions FROM pr_migrator;
    REVOKE pr_migrator FROM postgres;
    DROP ROLE pr_migrator;
  END IF;
END
$$;

-- Pre-existing extensions (pgcrypto, uuid-ossp) and newly enabled PostGIS/citext
-- are intentionally preserved and never dropped during role/schema rollback.
