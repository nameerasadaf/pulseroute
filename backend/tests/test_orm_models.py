"""
Static ORM regression tests for PULSEROUTE's 55-table SQLAlchemy 2.x schema.

NOTE: These tests validate metadata registration, offline PostgreSQL DDL compilation,
foreign-key resolution, declared constraints, UUIDv7 generation, lazy imports, and
security-sensitive column definitions. They do NOT test live PostgreSQL runtime
enforcement (RLS, triggers, privileges, or constraint rejection on real rows), which
belongs to Phase 2.2D.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base, uuid7  # noqa: E402
from app.models import ACTIVE_CORE_MODELS, ALL_MODELS, EXTENDED_ACTIVE_MODELS, FUTURE_MODELS  # noqa: E402


EXPECTED_DEFERRED_FK_RESOLUTIONS = {
    ("user_role_assignments", "operator_id"): "pulseroute.ambulance_operators.id",
    ("user_role_assignments", "pharmacy_id"): "pulseroute.pharmacies.id",
    ("user_role_assignments", "laboratory_id"): "pulseroute.laboratories.id",
    ("appointments", "slot_id"): "pulseroute.appointment_slots.id",
    ("ambulance_units", "operator_id"): "pulseroute.ambulance_operators.id",
    ("ambulance_dispatches", "operator_id"): "pulseroute.ambulance_operators.id",
    ("ambulance_location_pings", "scheduled_booking_id"): "pulseroute.scheduled_ambulance_bookings.id",
}

FINANCIAL_COLUMNS = [
    ("staff_profiles", "consultation_fee_inr"),
    ("ambulance_tariff_rules", "base_fare_inr"),
    ("ambulance_tariff_rules", "per_km_inr"),
    ("ambulance_tariff_rules", "wait_per_15m_inr"),
    ("scheduled_ambulance_bookings", "estimated_fare_inr"),
    ("pharmacy_orders", "estimated_total_inr"),
    ("lab_orders", "estimated_total_inr"),
    ("scheme_packages", "indicative_limit_inr"),
    ("cost_estimates", "min_estimate_inr"),
    ("cost_estimates", "max_estimate_inr"),
    ("preauth_requests", "requested_amount_inr"),
]

# Tables where CASCADE deletion is explicitly permitted (non-clinical config/bookmark/session rows).
ALLOWED_CASCADE_FKS = {
    ("user_sessions", "user_id"),
    ("user_preferences", "user_id"),
    ("saved_hospitals", "user_id"),
    ("saved_hospitals", "hospital_id"),
    ("hospital_departments", "hospital_id"),
    ("hospital_resources", "hospital_id"),
    ("doctor_schedules", "staff_id"),
    ("ambulance_tariff_rules", "operator_id"),
}


def _parse_schema_reference_tables() -> tuple[set[str], set[str]]:
    doc_text = (REPO_ROOT / "PULSEROUTE_SCHEMA_REFERENCE.md").read_text(encoding="utf-8")
    core: set[str] = set()
    future: set[str] = set()
    for line in doc_text.splitlines():
        match = re.match(
            r"^### `pulseroute\.([a-z0-9_]+)` `\[(ACTIVE-CORE|FUTURE)[^\]]*\]`",
            line.strip(),
        )
        if match:
            table_name, kind = match.group(1), match.group(2)
            (core if kind == "ACTIVE-CORE" else future).add(table_name)
    return core, future


def test_exact_model_inventory_matches_schema_reference() -> None:
    doc_core, doc_future = _parse_schema_reference_tables()
    active_tables = {cls.__tablename__ for cls in ACTIVE_CORE_MODELS}
    future_tables = {cls.__tablename__ for cls in FUTURE_MODELS}
    all_tables = {cls.__tablename__ for cls in ALL_MODELS}

    assert len(ACTIVE_CORE_MODELS) == 28
    assert len(FUTURE_MODELS) == 27
    assert len(ALL_MODELS) == 55
    assert active_tables.isdisjoint(future_tables)
    assert active_tables == doc_core
    assert future_tables == doc_future
    assert all_tables == (doc_core | doc_future)


def test_metadata_registration_and_mappers() -> None:
    assert len(EXTENDED_ACTIVE_MODELS) == 5
    assert len(Base.metadata.tables) == 60  # 55 approved + 5 extended (Batch 04-07A)
    assert all(table.schema == "pulseroute" for table in Base.metadata.tables.values())
    configure_mappers()


def test_all_foreign_keys_resolve_and_deferred_fks_wired() -> None:
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert fk.target_fullname in Base.metadata.tables or fk.column.table.fullname in Base.metadata.tables
            assert fk.column is not None

    for (tbl, col), expected_target in EXPECTED_DEFERRED_FK_RESOLUTIONS.items():
        column = Base.metadata.tables[f"pulseroute.{tbl}"].c[col]
        assert column.nullable is True
        targets = {fk.target_fullname for fk in column.foreign_keys}
        assert targets == {expected_target}
        assert all((fk.ondelete or "").upper() == "RESTRICT" for fk in column.foreign_keys)


def test_no_unsafe_cascade_deletes() -> None:
    cascades = set()
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            if (fk.ondelete or "").upper() == "CASCADE":
                cascades.add((table.name, fk.parent.name))
    assert cascades.issubset(ALLOWED_CASCADE_FKS), f"Unexpected CASCADE FKs: {cascades - ALLOWED_CASCADE_FKS}"


def test_postgresql_ddl_compilation_for_all_55_tables() -> None:
    dialect = postgresql.dialect()
    compiled_tables = 0
    compiled_indexes = 0
    for table in Base.metadata.tables.values():
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert f"CREATE TABLE pulseroute.{table.name}" in ddl
        compiled_tables += 1
        for index in table.indexes:
            idx_ddl = str(CreateIndex(index).compile(dialect=dialect))
            assert "CREATE" in idx_ddl
            compiled_indexes += 1
    assert compiled_tables == 60  # 55 approved + 5 extended (Batch 04-07A)
    assert compiled_indexes > 100


def test_critical_constraints_declared() -> None:
    # hospital_capacity_snapshots: non-negative and available <= total
    snap = Base.metadata.tables["pulseroute.hospital_capacity_snapshots"]
    snap_checks = " ".join(
        str(c.sqltext) for c in snap.constraints if isinstance(c, CheckConstraint)
    )
    for token in (
        "total_beds >= 0",
        "available_beds <= total_beds",
        "icu_available <= icu_total",
        "er_available <= er_capacity",
        "ventilators_available >= 0",
        "doctors_on_duty >= 0",
    ):
        assert token in snap_checks

    # appointments: partial unique active slot & idempotency
    appts = Base.metadata.tables["pulseroute.appointments"]
    appt_idx_names = {i.name for i in appts.indexes}
    assert "uq_appointments_active_slot" in appt_idx_names
    assert "uq_appointments_patient_idempotency" in appt_idx_names

    # appointment_slots: unique staff/start/mode & valid period
    slots = Base.metadata.tables["pulseroute.appointment_slots"]
    assert any(isinstance(c, UniqueConstraint) and c.name == "uq_slot_staff_start_mode" for c in slots.constraints)
    assert any("slot_end_at > slot_start_at" in str(c.sqltext) for c in slots.constraints if isinstance(c, CheckConstraint))

    # offline_sync_events: unique (user_id, idempotency_key) & explicit sync_status
    sync = Base.metadata.tables["pulseroute.offline_sync_events"]
    assert any(isinstance(c, UniqueConstraint) and c.name == "uq_offline_sync_user_idem" for c in sync.constraints)
    sync_checks = " ".join(str(c.sqltext) for c in sync.constraints if isinstance(c, CheckConstraint))
    for status in ("queued", "sent", "confirmed", "conflict", "failed"):
        assert status in sync_checks

    # family_permissions: granular categories + expiration/revocation checks
    fperm = Base.metadata.tables["pulseroute.family_permissions"]
    assert "expires_at" in fperm.c
    assert "revoked_at" in fperm.c
    assert any(isinstance(c, UniqueConstraint) and c.name == "uq_family_perm_member_cat" for c in fperm.constraints)


def test_financial_columns_use_fixed_precision_numeric() -> None:
    for tbl, col in FINANCIAL_COLUMNS:
        column = Base.metadata.tables[f"pulseroute.{tbl}"].c[col]
        assert isinstance(column.type, Numeric), f"{tbl}.{col} is {column.type}, expected Numeric"
        assert column.type.precision == 12
        assert column.type.scale == 2


def test_security_sensitive_columns_hash_or_ref_only() -> None:
    qr = Base.metadata.tables["pulseroute.qr_tokens"]
    assert "token_hash" in qr.c
    assert "token" not in qr.c
    assert "expires_at" in qr.c
    assert "revoked_at" in qr.c

    sessions = Base.metadata.tables["pulseroute.user_sessions"]
    assert "jti_hash" in sessions.c
    assert "refresh_token_hash" in sessions.c
    assert "raw_token" not in sessions.c

    deliveries = Base.metadata.tables["pulseroute.notification_deliveries"]
    assert "action_token_hash" in deliveries.c
    assert "message" not in deliveries.c
    assert "body" not in deliveries.c

    integrations = Base.metadata.tables["pulseroute.integration_connections"]
    assert "secret_ref" in integrations.c
    assert "api_key" not in integrations.c
    assert "secret" not in integrations.c

    # Confirm no plaintext token/password column exists across all 55 tables
    forbidden_cols = {"password", "plaintext_password", "raw_token", "api_key", "private_key"}
    for table in Base.metadata.tables.values():
        assert forbidden_cols.isdisjoint(set(table.c.keys())), f"Forbidden column in {table.name}"


def test_uuid7_generation_and_ordering() -> None:
    generated = [uuid7() for _ in range(200)]
    assert len(set(generated)) == 200
    assert all(u.version == 7 for u in generated)
    ts_prefixes = [u.int >> 80 for u in generated]
    assert ts_prefixes == sorted(ts_prefixes)


def test_lazy_import_opens_no_engine() -> None:
    env = os.environ.copy()
    env.update(
        {
            "STORAGE_BACKEND": "json",
            "DATABASE_URL": "",
            "MIGRATION_DATABASE_URL": "",
            "READONLY_DATABASE_URL": "",
            "ADMIN_SETUP_DATABASE_URL": "",
            "PYTHONPATH": str(BACKEND_DIR),
        }
    )
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import app.db.session as s; "
                "import app.models as m; "
                "assert len(m.ALL_MODELS) == 55; "
                "assert s._RUNTIME_ENGINE is None; "
                "print('LAZY_OK')"
            ),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert "LAZY_OK" in proc.stdout


def test_revision_0005_chains_from_0004_and_protects_clinical_ownership() -> None:
    rev_path = BACKEND_DIR / "alembic" / "versions" / "0005_clinical_ownership_immutability.py"
    src = rev_path.read_text(encoding="utf-8")
    assert 'revision = "0005"' in src
    assert 'down_revision = "0004"' in src
    assert "trg_appointments_ownership_immutable" in src
    assert "trg_consultations_ownership_immutable" in src
    assert "NEW.patient_id IS DISTINCT FROM OLD.patient_id" in src
    assert "NEW.hospital_id IS DISTINCT FROM OLD.hospital_id" in src
    assert "NEW.staff_id IS DISTINCT FROM OLD.staff_id" in src
    assert "SECURITY DEFINER" not in src
    assert "CASCADE" not in src
