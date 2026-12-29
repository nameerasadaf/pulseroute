"""Consultations, appointments, prescriptions, and medical document metadata."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    IdempotencyMixin,
    LegacyIdMixin,
    TimestampMixin,
    UUIDv7PrimaryKeyMixin,
    utc_now,
)


class Consultation(UUIDv7PrimaryKeyMixin, LegacyIdMixin, IdempotencyMixin, TimestampMixin, Base):
    """Follow-up consultation request linked to patient, staff, and hospital."""

    __tablename__ = "consultations"
    __table_args__ = (
        Index(
            "uq_consultations_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.staff_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_time_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested", server_default="requested")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class Appointment(UUIDv7PrimaryKeyMixin, LegacyIdMixin, IdempotencyMixin, TimestampMixin, Base):
    """
    Doctor/hospital appointment lifecycle (NEVER auto-confirmed).
    `slot_id` FK resolved in Phase 2.2C; partial unique index `uq_appointments_active_slot`
    allows re-booking a cancelled or no-show slot without violating uniqueness.
    """

    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("mode IN ('in_person', 'video', 'legacy_follow_up')", name="valid_mode"),
        CheckConstraint(
            "status IN ('hold_pending', 'requested', 'confirmed', 'rescheduled', 'cancelled', 'no_show', 'completed', 'scheduled_demo')",
            name="valid_status",
        ),
        Index(
            "uq_appointments_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "uq_appointments_active_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("slot_id IS NOT NULL AND status NOT IN ('cancelled', 'no_show')"),
        ),
        Index(
            "uq_appointments_active_patient_time",
            "patient_id",
            "scheduled_at",
            unique=True,
            postgresql_where=text("scheduled_at IS NOT NULL AND status NOT IN ('cancelled', 'no_show', 'completed')"),
        ),
    )

    consultation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.consultations.id", ondelete="SET NULL"), nullable=True
    )
    slot_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.appointment_slots.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.staff_profiles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    display_time_legacy: Mapped[str | None] = mapped_column(Text, nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="in_person", server_default="in_person")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested", server_default="requested")
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.appointments.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class Prescription(UUIDv7PrimaryKeyMixin, LegacyIdMixin, Base):
    """E-Prescription header (simulated/demo until digitally signed by verified doctor)."""

    __tablename__ = "prescriptions"

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.staff_profiles.id", ondelete="RESTRICT"), nullable=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=True
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.appointments.id", ondelete="SET NULL"), nullable=True
    )
    doctor_name_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_name_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    issued_date: Mapped[date] = mapped_column(Date, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    digital_signature_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription", order_by="PrescriptionItem.sort_order"
    )


class PrescriptionItem(UUIDv7PrimaryKeyMixin, Base):
    """Normalized prescription line item (no cascade delete of clinical records)."""

    __tablename__ = "prescription_items"

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.prescriptions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    medicine_name: Mapped[str] = mapped_column(Text, nullable=False)
    dosage_instruction: Mapped[str] = mapped_column(Text, nullable=False)
    duration_text: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")

    prescription: Mapped["Prescription"] = relationship(back_populates="items")


class MedicalDocument(UUIDv7PrimaryKeyMixin, LegacyIdMixin, Base):
    """
    Document metadata ONLY — file bytes must live in private encrypted India-region object storage.
    Never stores raw PDF/image BLOBs in PostgreSQL.
    """

    __tablename__ = "medical_documents"
    __table_args__ = (
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="valid_size_bytes"),
        CheckConstraint(
            "malware_scan_status IN ('pending', 'clean', 'quarantined', 'simulated')",
            name="valid_scan_status",
        ),
        Index("ix_medical_documents_patient_archived", "patient_id", "archived_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    object_storage_key: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    size_label_legacy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    malware_scan_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="simulated", server_default="simulated"
    )
    shared_with_family: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="patient_uploaded", server_default="patient_uploaded"
    )
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="patient_entered", server_default="patient_entered"
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
