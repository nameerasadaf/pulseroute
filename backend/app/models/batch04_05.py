"""Batch 04 + 05 operational models where the original 55-table schema had no dedicated table."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now


class MedicationReminder(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """
    Patient-entered medication reminder schedule and self-reported adherence log.
    Explicitly separated from clinician-authored prescriptions (`provenance = 'patient_reported'`).
    """

    __tablename__ = "medication_reminders"
    __table_args__ = (
        CheckConstraint("schedule_time ~ '^\\d{2}:\\d{2}$'", name="valid_schedule_time"),
        Index("ix_med_reminders_patient", "patient_id", "is_active"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    prescription_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.prescriptions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    medication_name: Mapped[str] = mapped_column(Text, nullable=False)
    dosage_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    schedule_time: Mapped[str] = mapped_column(String(5), nullable=False)
    adherence_log_json: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    provenance: Mapped[str] = mapped_column(
        String(32), nullable=False, default="patient_reported", server_default="patient_reported"
    )


class RecoveryCheckin(UUIDv7PrimaryKeyMixin, Base):
    """
    Patient-reported recovery check-in (zero automated diagnosis or risk scoring).
    Shared with caregivers strictly when `shared_with_caregivers = true` AND active consent exists.
    """

    __tablename__ = "recovery_checkins"
    __table_args__ = (
        Index("ix_recovery_checkins_patient_created", "patient_id", "created_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    discharge_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.discharge_plans.id", ondelete="RESTRICT"),
        nullable=True,
    )
    symptoms_note: Mapped[str] = mapped_column(Text, nullable=False)
    completed_tasks: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    shared_with_caregivers: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    provenance: Mapped[str] = mapped_column(
        String(32), nullable=False, default="patient_reported", server_default="patient_reported"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class BloodRequest(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """
    Simulated blood bank requirement request (zero donor personal contact details exposed).
    Never guarantees blood availability or determines transfusion compatibility.
    """

    __tablename__ = "blood_requests"
    __table_args__ = (
        CheckConstraint(
            "blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')",
            name="valid_blood_group",
        ),
        CheckConstraint(
            "component_type IN ('PRBC', 'Platelets', 'Plasma', 'Whole Blood')",
            name="valid_component_type",
        ),
        CheckConstraint("units_needed BETWEEN 1 AND 20", name="valid_units_needed"),
        CheckConstraint(
            "status IN ('availability_unknown', 'simulated_availability', "
            "'provider_confirmation_pending', 'confirmed_demo', 'unavailable', 'cancelled')",
            name="valid_status",
        ),
        Index("ix_blood_requests_patient_status", "patient_id", "status"),
    )

    display_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    blood_bank_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    blood_bank_name: Mapped[str] = mapped_column(Text, nullable=False)
    blood_group: Mapped[str] = mapped_column(String(4), nullable=False)
    component_type: Mapped[str] = mapped_column(String(24), nullable=False)
    units_needed: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="provider_confirmation_pending",
        server_default="provider_confirmation_pending",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class DietPlan(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """Clinician-provided dietary plan & hydration target (Batch 07A / revision 0011)."""

    __tablename__ = "diet_plans"
    __table_args__ = (
        CheckConstraint(
            "hydration_target_glasses BETWEEN 1 AND 24",
            name="valid_hydration_target",
        ),
        Index("ix_diet_plans_patient", "patient_id", "created_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    authored_by_name: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    restrictions: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    guidelines: Mapped[str] = mapped_column(Text, nullable=False)
    hydration_target_glasses: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=8, server_default="8"
    )
    source_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="clinician_provided_simulated",
        server_default="clinician_provided_simulated",
    )


class DietLog(UUIDv7PrimaryKeyMixin, Base):
    """Patient-reported meal & hydration tracking log (zero automated diet prescriptions)."""

    __tablename__ = "diet_logs"
    __table_args__ = (
        CheckConstraint("water_glasses BETWEEN 0 AND 20", name="valid_water_glasses"),
        Index("ix_diet_logs_patient_created", "patient_id", "created_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    meal_note: Mapped[str] = mapped_column(Text, nullable=False)
    water_glasses: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    restrictions_followed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    provenance: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="patient_reported",
        server_default="patient_reported",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
