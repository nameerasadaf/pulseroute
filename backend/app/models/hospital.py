"""Hospitals, departments, operational resources, capacity history, and bookmarks."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, LegacyIdMixin, SimulationMetaMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import DATA_SOURCES, VERIFICATION_STATUSES, sql_in


class Hospital(UUIDv7PrimaryKeyMixin, LegacyIdMixin, SimulationMetaMixin, TimestampMixin, Base):
    """Hospital facility metadata, PostGIS pins, capacity mirrors, and data freshness."""

    __tablename__ = "hospitals"
    __table_args__ = (
        CheckConstraint(f"verification_status IN {sql_in(VERIFICATION_STATUSES)}", name="valid_verification_status"),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        CheckConstraint(
            "total_beds >= 0 AND available_beds >= 0 AND available_beds <= total_beds",
            name="valid_general_beds",
        ),
        CheckConstraint(
            "icu_total >= 0 AND icu_available >= 0 AND icu_available <= icu_total",
            name="valid_icu_beds",
        ),
        CheckConstraint(
            "er_capacity >= 0 AND er_available >= 0 AND er_available <= er_capacity",
            name="valid_er_bays",
        ),
        CheckConstraint("ventilators_available >= 0", name="valid_ventilators"),
        CheckConstraint("doctors_on_duty >= 0", name="valid_doctors_on_duty"),
        CheckConstraint("nurses_on_duty IS NULL OR nurses_on_duty >= 0", name="valid_nurses_on_duty"),
        CheckConstraint("specialists_on_duty IS NULL OR specialists_on_duty >= 0", name="valid_specialists_on_duty"),
        CheckConstraint("avg_response_mins IS NULL OR avg_response_mins >= 0", name="valid_avg_response_mins"),
        Index("ix_hospitals_region_active_verif", "region_id", "is_active", "verification_status"),
        Index("ix_hospitals_last_capacity_updated", "last_capacity_updated_at"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    district: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[str] = mapped_column(Text, nullable=False)
    accreditation: Mapped[str | None] = mapped_column(Text, nullable=True)
    hfr_facility_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified", server_default="unverified"
    )
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    ambulance_bay_location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    total_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    available_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    icu_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    icu_available: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    er_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    er_available: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    ventilators_available: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    doctors_on_duty: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    nurses_on_duty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    specialists_on_duty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    doctor_availability: Mapped[str | None] = mapped_column(Text, nullable=True)
    acceptance_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="Pending Confirmation", server_default="Pending Confirmation"
    )
    avg_response_mins: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    operational_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_capacity_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    departments: Mapped[list["HospitalDepartment"]] = relationship(
        back_populates="hospital", cascade="all, delete-orphan"
    )
    resources: Mapped[list["HospitalResource"]] = relationship(
        back_populates="hospital", cascade="all, delete-orphan"
    )


class HospitalDepartment(UUIDv7PrimaryKeyMixin, Base):
    """Per-hospital 24x7 clinical departments and operational status."""

    __tablename__ = "hospital_departments"
    __table_args__ = (
        UniqueConstraint("hospital_id", "department_code", name="uq_hospital_dept_code"),
        CheckConstraint("operational_status IN ('active', 'limited', 'unavailable')", name="valid_op_status"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_code: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_24x7: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    operational_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="active", server_default="active"
    )
    head_contact_phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    hospital: Mapped["Hospital"] = relationship(back_populates="departments")


class HospitalResource(UUIDv7PrimaryKeyMixin, Base):
    """Normalized specialities, facilities, equipment, and specialist roles with operational status."""

    __tablename__ = "hospital_resources"
    __table_args__ = (
        UniqueConstraint("hospital_id", "resource_type", "code", name="uq_hospital_resource"),
        CheckConstraint(
            "resource_type IN ('speciality', 'facility', 'equipment', 'specialist_role')",
            name="valid_resource_type",
        ),
        CheckConstraint("status IN ('available', 'busy', 'maintenance', 'unavailable')", name="valid_resource_status"),
        CheckConstraint("quantity_available IS NULL OR quantity_available >= 0", name="valid_quantity"),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="available", server_default="available")
    quantity_available: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_source: Mapped[str] = mapped_column(Text, nullable=False, default="simulated", server_default="simulated")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    hospital: Mapped["Hospital"] = relationship(back_populates="resources")


class HospitalCapacitySnapshot(UUIDv7PrimaryKeyMixin, Base):
    """
    Append-only historical capacity snapshots.
    Phase 2.2D grants INSERT + SELECT ONLY (no UPDATE/DELETE/TRUNCATE) to `pr_app_rw`.
    """

    __tablename__ = "hospital_capacity_snapshots"
    __table_args__ = (
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        CheckConstraint(
            "total_beds >= 0 AND available_beds >= 0 AND available_beds <= total_beds",
            name="valid_general_beds",
        ),
        CheckConstraint(
            "icu_total >= 0 AND icu_available >= 0 AND icu_available <= icu_total",
            name="valid_icu_beds",
        ),
        CheckConstraint(
            "er_capacity >= 0 AND er_available >= 0 AND er_available <= er_capacity",
            name="valid_er_bays",
        ),
        CheckConstraint("ventilators_available >= 0", name="valid_ventilators"),
        CheckConstraint("doctors_on_duty >= 0", name="valid_doctors_on_duty"),
        CheckConstraint("nurses_on_duty IS NULL OR nurses_on_duty >= 0", name="valid_nurses_on_duty"),
        Index("ix_capacity_snapshots_hospital_time", "hospital_id", "recorded_at"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    available_beds: Mapped[int] = mapped_column(Integer, nullable=False)
    total_beds: Mapped[int] = mapped_column(Integer, nullable=False)
    icu_available: Mapped[int] = mapped_column(Integer, nullable=False)
    icu_total: Mapped[int] = mapped_column(Integer, nullable=False)
    er_available: Mapped[int] = mapped_column(Integer, nullable=False)
    er_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    ventilators_available: Mapped[int] = mapped_column(Integer, nullable=False)
    doctors_on_duty: Mapped[int] = mapped_column(Integer, nullable=False)
    nurses_on_duty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_source: Mapped[str] = mapped_column(Text, nullable=False, default="simulated", server_default="simulated")
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class SavedHospital(Base):
    """User-scoped hospital bookmarks (composite PK)."""

    __tablename__ = "saved_hospitals"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="CASCADE"), primary_key=True
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
