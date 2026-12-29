"""Allow pr_migrator SECURITY DEFINER RPCs to verify assigned doctor on staff_profiles.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-28

Root cause:
- `pulseroute.notify_patient_for_assigned_appointment` (0014) runs as SECURITY DEFINER
  (`current_user = pr_migrator`) and invokes `pulseroute.is_assigned_staff(v_staff_id)`
  (SECURITY INVOKER, also running as `pr_migrator`).
- `is_assigned_staff` queries `pulseroute.staff_profiles`, which has ENABLE + FORCE RLS
  and only granted SELECT to `pr_app_rw` (0004). With zero `TO pr_migrator` SELECT policy,
  `staff_profiles` returned 0 rows under `pr_migrator`, falsely denying even the assigned doctor.

Fix:
- Add read-only owner policy `staff_profiles_rpc_owner_select` (`FOR SELECT TO pr_migrator USING (true)`).
- `pr_app_rw` gains ZERO extra visibility; unassigned doctors and cross-hospital doctors
  remain strictly denied (`42501`) by `is_assigned_staff`'s `user_id` and `hospital_id` checks.

Does NOT modify applied revisions 0001-0014.
"""

from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

SCHEMA = "pulseroute"


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(
        f"CREATE POLICY staff_profiles_rpc_owner_select ON {SCHEMA}.staff_profiles "
        "FOR SELECT TO pr_migrator USING (true);"
    )


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(f"DROP POLICY IF EXISTS staff_profiles_rpc_owner_select ON {SCHEMA}.staff_profiles;")
