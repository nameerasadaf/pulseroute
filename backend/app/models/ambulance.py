"""Ambulance fleet units, emergency dispatch trips, and GPS location pings."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, LegacyIdMixin, SimulationMetaMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import AMBULANCE_DISPATCH_STATUSES, DATA_SOURCES, VEHICLE_TIERS, sql_in


class AmbulanceUnit(UUIDv7PrimaryKeyMixin, SimulationMetaMixin, Base):
    """Fleet vehicle separated cleanly from dispatch trips (`operator_id` FK resolved in Phase 2.2C)."""

    __tablename__ = "ambulance_units"
    __table_args__ = (
        CheckConstraint(f"vehicle_tier IN {sql_in(VEHICLE_TIERS)}", name="valid_vehicle_tier"),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        CheckConstraint(
            "operational_status IN ('available', 'assigned', 'maintenance', 'offline')",
            name="valid_operational_status",
        ),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_operators.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    unit_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    vehicle_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="als", server_default="als")
    vehicle_type_label: Mapped[str] = mapped_column(Text, nullable=False)
    equipment_flags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    last_known_location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    last_ping_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    operational_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="available", server_default="available"
    )
    assigned_crew_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )


class AmbulanceDispatch(UUIDv7PrimaryKeyMixin, LegacyIdMixin, TimestampMixin, Base):
    """
    Emergency ambulance dispatch trip (`NOT DISPATCHED` until real integration confirms).
    `operator_id` FK resolved in Phase 2.2C.
    """

    __tablename__ = "ambulance_dispatches"
    __table_args__ = (
        CheckConstraint(f"status IN {sql_in(AMBULANCE_DISPATCH_STATUSES)}", name="valid_dispatch_status"),
        CheckConstraint("eta_mins IS NULL OR eta_mins >= 0", name="valid_eta_mins"),
    )

    # Nullable to preserve legacy AMB-SIM-11 (unlinked dispatch in store.json)
    emergency_request_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.emergency_requests.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    ambulance_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.ambulance_units.id", ondelete="RESTRICT"), nullable=True
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_operators.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    destination_hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    pickup_label: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    destination_location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="request_submitted", server_default="request_submitted"
    )
    eta_mins: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    driver_name_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    # BYTEA placeholder for future application-level envelope encryption
    driver_phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    paramedic_name_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class AmbulanceLocationPing(UUIDv7PrimaryKeyMixin, Base):
    """
    Time-series GPS telemetry breadcrumb trail (`scheduled_booking_id` FK resolved in Phase 2.2C).
    """

    __tablename__ = "ambulance_location_pings"
    __table_args__ = (
        CheckConstraint(
            "(dispatch_id IS NOT NULL) <> (scheduled_booking_id IS NOT NULL)",
            name="exactly_one_trip_ref",
        ),
        CheckConstraint("heading_deg IS NULL OR (heading_deg BETWEEN 0 AND 360)", name="valid_heading_deg"),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        Index("ix_amb_pings_dispatch_time", "dispatch_id", "recorded_at"),
    )

    dispatch_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.ambulance_dispatches.id", ondelete="RESTRICT"), nullable=True
    )
    scheduled_booking_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.scheduled_ambulance_bookings.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    speed_kmh: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    heading_deg: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    data_source: Mapped[str] = mapped_column(Text, nullable=False, default="simulated", server_default="simulated")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
