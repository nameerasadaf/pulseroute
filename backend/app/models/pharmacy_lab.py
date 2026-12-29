"""Future pharmacy, laboratory, order, and lab report metadata models."""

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
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdempotencyMixin, TimestampMixin, UUIDv7PrimaryKeyMixin
from app.models.constants import VERIFICATION_STATUSES, sql_in


class Pharmacy(UUIDv7PrimaryKeyMixin, Base):
    """[FUTURE] Regional pharmacy facility with PostGIS point and verification status."""

    __tablename__ = "pharmacies"
    __table_args__ = (
        CheckConstraint(
            f"verification_status IN {sql_in(VERIFICATION_STATUSES)}",
            name="valid_verification_status",
        ),
        Index("ix_pharmacies_region_active", "region_id", "is_active"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    drug_license_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified", server_default="unverified"
    )
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    supports_delivery: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_24x7: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class PharmacyOrder(UUIDv7PrimaryKeyMixin, IdempotencyMixin, TimestampMixin, Base):
    """
    [FUTURE] Consented prescription fulfillment order linked to a scoped pharmacy.
    `estimated_total_inr` uses fixed-precision `NUMERIC(12, 2)`.
    """

    __tablename__ = "pharmacy_orders"
    __table_args__ = (
        CheckConstraint("fulfillment_mode IN ('pickup', 'delivery')", name="valid_fulfillment_mode"),
        CheckConstraint(
            "estimated_total_inr IS NULL OR estimated_total_inr >= 0",
            name="non_negative_estimated_total",
        ),
        CheckConstraint(
            "status IN ('requested', 'quoted', 'confirmed', 'ready', 'dispatched', 'completed', 'cancelled')",
            name="valid_status",
        ),
        Index(
            "uq_pharmacy_orders_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_pharmacy_orders_pharmacy_status", "pharmacy_id", "status"),
    )

    display_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.pharmacies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    prescription_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.prescriptions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    consent_record_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.consent_records.id", ondelete="RESTRICT"),
        nullable=True,
    )
    fulfillment_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    estimated_total_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="requested", server_default="requested"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class Laboratory(UUIDv7PrimaryKeyMixin, Base):
    """[FUTURE] Regional diagnostic laboratory facility with PostGIS point and accreditation."""

    __tablename__ = "laboratories"
    __table_args__ = (
        CheckConstraint(
            f"verification_status IN {sql_in(VERIFICATION_STATUSES)}",
            name="valid_verification_status",
        ),
        Index("ix_laboratories_region_active", "region_id", "is_active"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    accreditation_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified", server_default="unverified"
    )
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    supports_home_collection: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class LabOrder(UUIDv7PrimaryKeyMixin, IdempotencyMixin, TimestampMixin, Base):
    """
    [FUTURE] Diagnostic lab test order with idempotent submission.
    `estimated_total_inr` uses fixed-precision `NUMERIC(12, 2)`.
    """

    __tablename__ = "lab_orders"
    __table_args__ = (
        CheckConstraint(
            "collection_mode IN ('walk_in', 'home_collection')",
            name="valid_collection_mode",
        ),
        CheckConstraint(
            "estimated_total_inr IS NULL OR estimated_total_inr >= 0",
            name="non_negative_estimated_total",
        ),
        CheckConstraint(
            "status IN ('requested', 'confirmed', 'sample_collected', 'processing', 'report_ready', 'cancelled')",
            name="valid_status",
        ),
        CheckConstraint("cardinality(test_codes) >= 1", name="non_empty_test_codes"),
        Index(
            "uq_lab_orders_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_lab_orders_laboratory_status", "laboratory_id", "status"),
    )

    display_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    laboratory_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.laboratories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ordered_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.staff_profiles.id", ondelete="RESTRICT"),
        nullable=True,
    )
    test_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    collection_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_total_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="requested", server_default="requested"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class LabReport(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Diagnostic lab report metadata ONLY — encrypted PDF files reside in
    private India-region object storage, never in PostgreSQL BYTEA columns.
    """

    __tablename__ = "lab_reports"
    __table_args__ = (
        Index("ix_lab_reports_patient_issued", "patient_id", "issued_at"),
    )

    lab_order_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.lab_orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    object_storage_key: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_abnormal_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    verified_by_lab: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
