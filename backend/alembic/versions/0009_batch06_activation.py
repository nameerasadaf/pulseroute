"""Activate Batch 06 tables (user_preferences, feedback_entries, whatsapp_bindings, notification_deliveries, offline_sync_events).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27

PREPARED ONLY — NOT APPLIED REMOTELY (awaiting manual terminal execution).

Activates strictly 5 existing FUTURE tables:
- `user_preferences` (owner-only language & accessibility prefs)
- `feedback_entries` (owner create/read; platform_admin read for safety flags)
- `whatsapp_bindings` (owner-only consent binding; zero unverified external send)
- `notification_deliveries` (zero-PHI outbox metadata)
- `offline_sync_events` (owner idempotent offline replay ledger)

Keeps strictly 2 external-integration-only FUTURE tables locked:
- `external_identity_links` (ABHA/ABDM)
- `video_sessions` (WebRTC provider)
"""

from __future__ import annotations

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"
ACTIVATED_TABLES = (
    "user_preferences",
    "feedback_entries",
    "whatsapp_bindings",
    "notification_deliveries",
    "offline_sync_events",
)


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")

    for tbl in ("user_preferences", "whatsapp_bindings", "offline_sync_events"):
        op.execute(
            f"""
            CREATE POLICY {tbl}_owner_all ON {SCHEMA}.{tbl} FOR ALL TO pr_app_rw
            USING (user_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin())
            WITH CHECK (user_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
            """
        )

    op.execute(
        f"""
        CREATE POLICY feedback_entries_scoped_select ON {SCHEMA}.feedback_entries FOR SELECT TO pr_app_rw
        USING (user_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
        """
    )
    op.execute(
        f"""
        CREATE POLICY feedback_entries_owner_insert ON {SCHEMA}.feedback_entries FOR INSERT TO pr_app_rw
        WITH CHECK (user_id = {SCHEMA}.current_user_id() OR {SCHEMA}.is_platform_admin());
        """
    )

    op.execute(
        f"""
        CREATE POLICY notification_deliveries_scoped ON {SCHEMA}.notification_deliveries FOR ALL TO pr_app_rw
        USING (
            EXISTS (
                SELECT 1 FROM {SCHEMA}.notifications n
                WHERE n.id = notification_id AND n.recipient_user_id = {SCHEMA}.current_user_id()
            )
            OR {SCHEMA}.is_platform_admin()
        )
        WITH CHECK ({SCHEMA}.is_platform_admin());
        """
    )

    for tbl in ACTIVATED_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE {SCHEMA}.{tbl} TO pr_app_rw;")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    for tbl in ACTIVATED_TABLES:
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
