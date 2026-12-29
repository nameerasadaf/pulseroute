"""Future doctor schedules, transaction-safe appointment slots, and video sessions."""

from __future__ import annotations

import uuid
from datetime import datetime, time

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
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin


class DoctorSchedule(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Recurring weekly availability template for Plan & Book B2 scheduling.
    Timezone defaults to explicit IANA `'Asia/Kolkata'` while slots persist UTC TIMESTAMPTZ.
    """

    __tablename__ = "doctor_schedules"
    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="valid_day_of_week"),
        CheckConstraint("end_time > start_time", name="valid_time_window"),
        CheckConstraint("slot_duration_mins BETWEEN 10 AND 120", name="valid_slot_duration"),
        CheckConstraint(
            "consultation_mode IN ('in_person', 'video', 'both')",
            name="valid_consultation_mode",
        ),
        Index("ix_doctor_schedules_staff_hospital", "staff_id", "hospital_id"),
    )

    staff_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.staff_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    slot_duration_mins: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=20, server_default="20"
    )
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Asia/Kolkata", server_default="Asia/Kolkata"
    )
    consultation_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class AppointmentSlot(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Concrete bookable slot locked via `SELECT ... FOR UPDATE` inside a transaction.
    Combined with `uq_appointments_active_slot` to prevent double-booking races.
    """

    __tablename__ = "appointment_slots"
    __table_args__ = (
        UniqueConstraint("staff_id", "slot_start_at", "consultation_mode", name="uq_slot_staff_start_mode"),
        CheckConstraint("slot_end_at > slot_start_at", name="valid_slot_period"),
        CheckConstraint("consultation_mode IN ('in_person', 'video')", name="valid_consultation_mode"),
        CheckConstraint(
            "slot_status IN ('available', 'hold_pending', 'booked', 'blocked')",
            name="valid_slot_status",
        ),
        CheckConstraint("version >= 1", name="valid_version"),
        Index("ix_appointment_slots_hospital_start", "hospital_id", "slot_start_at"),
        Index("ix_appointment_slots_status_start", "slot_status", "slot_start_at"),
    )

    schedule_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.doctor_schedules.id", ondelete="SET NULL"),
        nullable=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.staff_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slot_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consultation_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    slot_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="available", server_default="available"
    )
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    held_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )


class VideoSession(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Teleconsultation WebRTC metadata only.
    Requires external WebRTC SDK + Telemedicine Practice Guidelines (2020) consent.
    """

    __tablename__ = "video_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'ready', 'active', 'ended', 'failed')",
            name="valid_status",
        ),
        CheckConstraint(
            "ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at",
            name="valid_session_period",
        ),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.appointments.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    room_ref: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    telemedicine_consent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.consent_records.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="planned", server_default="planned"
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
