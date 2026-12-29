"""Doctors, nurses, EMTs, and coordinators (`pulseroute.staff_profiles`)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, LegacyIdMixin, UUIDv7PrimaryKeyMixin, utc_now


class StaffProfile(UUIDv7PrimaryKeyMixin, LegacyIdMixin, Base):
    """Unified professional directory model (maps `doctors[]` from store.json)."""

    __tablename__ = "staff_profiles"
    __table_args__ = (
        CheckConstraint("staff_type IN ('doctor', 'nurse', 'emt', 'coordinator')", name="valid_staff_type"),
        CheckConstraint("verification_status IN ('unverified', 'verified')", name="valid_verification_status"),
        CheckConstraint("experience_years IS NULL OR experience_years >= 0", name="valid_experience_years"),
        CheckConstraint("consultation_fee_inr IS NULL OR consultation_fee_inr >= 0", name="valid_fee_inr"),
        CheckConstraint("rating IS NULL OR (rating BETWEEN 0 AND 5)", name="valid_rating"),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_type: Mapped[str] = mapped_column(String(24), nullable=False, default="doctor", server_default="doctor")
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    speciality: Mapped[str | None] = mapped_column(Text, nullable=True)
    qualification: Mapped[str | None] = mapped_column(Text, nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unverified", server_default="unverified"
    )
    experience_years: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    availability_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="Simulated On-Call", server_default="Simulated On-Call"
    )
    consultation_fee_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )
