"""Allow active caregivers to SELECT only their own active, unrevoked, unexpired permissions.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29

Root cause:
- `family_permissions_scoped_select` (0008) joins `pulseroute.family_circles c`.
  Under FORCE RLS, `family_circles_owner_all` only permits the circle owner or
  `platform_admin` to SELECT `family_circles`, so caregivers received 0 rows when
  reading their own `family_permissions` (`dash_scopes == []`).

Fix:
- Add narrow policy `family_permissions_caregiver_own_select` (FOR SELECT TO pr_app_rw)
  checking `family_memberships` directly without touching `family_circles` (zero
  recursion, zero extra circle visibility).
- Restricts strictly to `granted = true`, `revoked_at IS NULL`, unexpired, active
  membership, and `m.member_user_id = current_user_id()`.
- Existing owner/admin policy `family_permissions_scoped_select` and all unrelated
  access restrictions remain untouched.

Does NOT modify applied revisions 0001-0015.
"""

from __future__ import annotations

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(
        f"""
        CREATE POLICY family_permissions_caregiver_own_select
        ON {SCHEMA}.family_permissions
        FOR SELECT TO pr_app_rw
        USING (
            granted = true
            AND revoked_at IS NULL
            AND (expires_at IS NULL OR expires_at > now())
            AND EXISTS (
                SELECT 1 FROM {SCHEMA}.family_memberships m
                WHERE m.id = family_permissions.membership_id
                  AND m.member_user_id = {SCHEMA}.current_user_id()
                  AND m.status = 'active'
            )
        );
        """
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(f"DROP POLICY IF EXISTS family_permissions_caregiver_own_select ON {SCHEMA}.family_permissions;")
