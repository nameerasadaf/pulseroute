"""Future user preferences and external identity links (ABDM/ABHA readiness)."""

from __future__ import annotations

import uuid
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    Numeric,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now


class UserPreference(Base):
    """
    [FUTURE] Multilingual and accessibility preferences per user.
    Must never block or delay emergency care flows.
    """

    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint(
            "preferred_language IN ('en', 'te', 'hi', 'ur')",
            name="valid_preferred_language",
        ),
        CheckConstraint(
            "font_scale BETWEEN 0.90 AND 1.50",
            name="valid_font_scale",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    preferred_language: Mapped[str] = mapped_column(
        String(16), nullable=False, default="en", server_default="en"
    )
    font_scale: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("1.00"), server_default="1.00"
    )
    high_contrast: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    reduced_motion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    voice_input_opt_in: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    quiet_hours_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    quiet_hours_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    bypass_quiet_hours_emergency: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class ExternalIdentityLink(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] External health identity link (ABHA/ABDM Health Locker readiness).
    `external_id_enc` / `external_id_bidx` are schema placeholders for future
    application-level envelope encryption — encryption is NOT active yet.
    """

    __tablename__ = "external_identity_links"
    __table_args__ = (
        CheckConstraint("provider IN ('abdm_abha')", name="valid_provider"),
        CheckConstraint(
            "verification_status IN ('unverified', 'sandbox', 'verified')",
            name="valid_verification_status",
        ),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.patient_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    external_id_bidx: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unverified", server_default="unverified"
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
