"""
SQLAlchemy 2.x DeclarativeBase and shared schema mixins for PULSEROUTE.

All future ORM models target the private `pulseroute` schema (excluded from
Supabase Data API / PostgREST). No models are registered or migrated yet in Phase 2.1C.
"""

from __future__ import annotations

import os
import secrets
import time
import uuid
from datetime import datetime, timezone

from geoalchemy2 import Geography
from sqlalchemy import Boolean, DateTime, MetaData, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.config import get_database_settings

# Deterministic constraint naming convention for clean Alembic migrations & downgrades
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

DEFAULT_SCHEMA = get_database_settings().db_schema


def uuid7() -> uuid.UUID:
    """
    Generate an RFC 9562 time-ordered UUIDv7 using Python stdlib only.
    Gives sortable B-tree index locality without extra dependencies.
    """
    ts_ms = time.time_ns() // 1_000_000
    rand_a = int.from_bytes(secrets.token_bytes(2), "big") & 0x0FFF
    rand_b = int.from_bytes(secrets.token_bytes(8), "big") & 0x3FFFFFFFFFFFFFFF

    val = (ts_ms & 0xFFFFFFFFFFFF) << 80
    val |= 0x7 << 76
    val |= rand_a << 64
    val |= 0b10 << 62
    val |= rand_b
    return uuid.UUID(int=val)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def geography_point(nullable: bool = False) -> Geography:
    """PostGIS WGS 84 great-circle point (always store as ST_MakePoint(lng, lat))."""
    return Geography(geometry_type="POINT", srid=4326, spatial_index=True, nullable=nullable)


def geography_linestring(nullable: bool = True) -> Geography:
    """PostGIS WGS 84 great-circle route corridor."""
    return Geography(geometry_type="LINESTRING", srid=4326, spatial_index=True, nullable=nullable)


class Base(DeclarativeBase):
    """Shared base class targeting the private `pulseroute` PostgreSQL schema."""

    metadata = MetaData(schema=DEFAULT_SCHEMA, naming_convention=NAMING_CONVENTION)


class UUIDv7PrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid7,
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class LegacyIdMixin:
    """Preserves existing store.json slug/display IDs for zero-breakage transition."""

    legacy_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)


class SimulationMetaMixin:
    """Honest provenance columns required across every operational entity."""

    data_source: Mapped[str] = mapped_column(Text, nullable=False, default="simulated", server_default="simulated")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class IdempotencyMixin:
    """Supports PULSE LITE offline retry deduplication and duplicate-booking prevention."""

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)


# Silence unused import warning if tooling checks env override documentation
_ = os.getenv
