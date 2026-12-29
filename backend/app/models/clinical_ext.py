"""Future discharge recovery plans and patient/platform feedback entries."""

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
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now


class DischargePlan(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """[FUTURE] Post-hospital discharge checklist, milestones, transport, and follow-up links."""

    __tablename__ = "discharge_plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'completed')", name="valid_status"),
        Index("ix_discharge_plans_patient_status", "patient_id", "status"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    emergency_request_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.emergency_requests.id", ondelete="RESTRICT"),
        nullable=True,
    )
    scheduled_ambulance_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.scheduled_ambulance_bookings.id", ondelete="RESTRICT"),
        nullable=True,
    )
    followup_appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.appointments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    checklist_json: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    milestones_json: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft"
    )


class FeedbackEntry(UUIDv7PrimaryKeyMixin, Base):
    """[FUTURE] User ratings and safety flags linked to emergency, hospital, or booking entities."""

    __tablename__ = "feedback_entries"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('emergency_request', 'hospital', 'appointment', "
            "'ambulance_dispatch', 'scheduled_ambulance')",
            name="valid_target_type",
        ),
        CheckConstraint("rating BETWEEN 1 AND 5", name="valid_rating"),
        Index("ix_feedback_entries_target", "target_type", "target_id"),
        Index("ix_feedback_entries_safety_flag", "is_safety_flag", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_safety_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
