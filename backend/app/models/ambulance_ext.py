"""Future ambulance operators, tariff rules, and scheduled ambulance bookings (Plan & Book B1)."""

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
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdempotencyMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import VEHICLE_TIERS, sql_in


class AmbulanceOperator(UUIDv7PrimaryKeyMixin, Base):
    """[FUTURE] Ambulance operator entity (govt 108, hospital-owned, private partner, or simulated)."""

    __tablename__ = "ambulance_operators"
    __table_args__ = (
        CheckConstraint(
            "operator_type IN ('govt_108', 'hospital_owned', 'private_partner', 'simulated')",
            name="valid_operator_type",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified', 'suspended')",
            name="valid_verification_status",
        ),
        Index("ix_ambulance_operators_region_active", "region_id", "is_active"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    operator_type: Mapped[str] = mapped_column(String(32), nullable=False)
    license_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unverified", server_default="unverified"
    )
    support_phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class AmbulanceTariffRule(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Transparent tariff rules for scheduled ambulance fare estimates.
    Financial amounts use fixed-precision `NUMERIC(12, 2)` (reported deviation from 2.1A spec).
    """

    __tablename__ = "ambulance_tariff_rules"
    __table_args__ = (
        CheckConstraint(f"vehicle_tier IN {sql_in(VEHICLE_TIERS)}", name="valid_vehicle_tier"),
        CheckConstraint("base_fare_inr >= 0", name="non_negative_base_fare"),
        CheckConstraint("per_km_inr >= 0", name="non_negative_per_km"),
        CheckConstraint("wait_per_15m_inr >= 0", name="non_negative_wait_fare"),
        CheckConstraint("night_surcharge_pct >= 0 AND night_surcharge_pct <= 200", name="valid_night_surcharge"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="valid_effective_period",
        ),
        Index("ix_ambulance_tariff_lookup", "operator_id", "region_id", "vehicle_tier"),
    )

    operator_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_operators.id", ondelete="CASCADE"),
        nullable=False,
    )
    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    vehicle_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    base_fare_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    per_km_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    wait_per_15m_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    equipment_addon_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    night_surcharge_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ScheduledAmbulanceBooking(UUIDv7PrimaryKeyMixin, IdempotencyMixin, TimestampMixin, Base):
    """
    [FUTURE] Plan & Book B1 scheduled ambulance transport — strictly decoupled from
    emergency assistance (`emergency_requests` / `ambulance_dispatches`).
    Financial estimate uses fixed-precision `NUMERIC(12, 2)` marked Estimate Only.
    """

    __tablename__ = "scheduled_ambulance_bookings"
    __table_args__ = (
        CheckConstraint(f"vehicle_tier IN {sql_in(VEHICLE_TIERS)}", name="valid_vehicle_tier"),
        CheckConstraint(
            "estimated_fare_inr IS NULL OR estimated_fare_inr >= 0",
            name="non_negative_estimated_fare",
        ),
        CheckConstraint(
            "window_end_at IS NULL OR window_end_at > scheduled_pickup_at",
            name="valid_pickup_window",
        ),
        CheckConstraint(
            "status IN ('draft', 'estimated', 'requested', 'provider_confirmed', 'rejected', "
            "'rescheduled', 'cancelled', 'en_route_pickup', 'arrived_pickup', 'in_transit', 'completed')",
            name="valid_status",
        ),
        Index(
            "uq_scheduled_ambulance_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_scheduled_ambulance_pickup_status", "scheduled_pickup_at", "status"),
    )

    display_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_operators.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    assigned_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    pickup_label: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    destination_label: Mapped[str] = mapped_column(Text, nullable=False)
    destination_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    destination_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    scheduled_pickup_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recurrence_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    vehicle_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    required_equipment: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    attendant_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    estimated_fare_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    fare_breakdown_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft"
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.scheduled_ambulance_bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
