"""Patient clinical profile and emergency contact models (`pulseroute`)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    LargeBinary,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import BLOOD_GROUPS, sql_in

if TYPE_CHECKING:
    from app.models.auth import User


class PatientProfile(UUIDv7PrimaryKeyMixin, Base):
    """
    Separates clinical summary data from auth identity.
    `emergency_notes_enc` is a BYTEA schema placeholder for future envelope encryption.
    """

    __tablename__ = "patient_profiles"
    __table_args__ = (
        CheckConstraint("age_reported IS NULL OR (age_reported BETWEEN 0 AND 120)", name="valid_age_reported"),
        CheckConstraint(f"blood_group IS NULL OR blood_group IN {sql_in(BLOOD_GROUPS)}", name="valid_blood_group"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    age_reported: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    blood_group: Mapped[str | None] = mapped_column(Text, nullable=True)
    allergies: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    current_medications: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    emergency_notes_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="patient_profile")
    emergency_contacts: Mapped[list["EmergencyContact"]] = relationship(
        back_populates="patient", order_by="EmergencyContact.priority_order"
    )


class EmergencyContact(UUIDv7PrimaryKeyMixin, Base):
    """Normalized patient emergency contacts (replaces embedded JSON array)."""

    __tablename__ = "emergency_contacts"
    __table_args__ = (
        CheckConstraint("priority_order >= 1", name="priority_order_positive"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.patient_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    relationship_label: Mapped[str] = mapped_column("relationship", Text, nullable=False)
    # BYTEA placeholder for future application-level envelope encryption
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    notify_sms: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    priority_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    patient: Mapped["PatientProfile"] = relationship(back_populates="emergency_contacts")
