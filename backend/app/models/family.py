"""Future family circles, independent caregiver memberships, and granular permissions."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now


class FamilyCircle(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Patient-owned family circle.
    Membership NEVER grants unrestricted medical record access — permissions are
    explicitly scoped per category in `family_permissions`.
    """

    __tablename__ = "family_circles"

    owner_patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class FamilyMembership(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Independent caregiver account membership — zero shared passwords.
    `invited_contact_bidx` is a blind-index schema placeholder (not active yet).
    `invite_token_hash` stores ONLY a SHA-256 digest — never a plaintext invite token.
    """

    __tablename__ = "family_memberships"
    __table_args__ = (
        CheckConstraint(
            "status IN ('invited', 'active', 'revoked')",
            name="valid_status",
        ),
        CheckConstraint(
            "invite_expires_at IS NULL OR invite_expires_at > created_at",
            name="valid_invite_expiry",
        ),
        Index("ix_family_memberships_circle_status", "circle_id", "status"),
        Index("ix_family_memberships_member_user", "member_user_id"),
    )

    circle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.family_circles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    member_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    invited_contact_bidx: Mapped[str] = mapped_column(Text, nullable=False)
    relationship: Mapped[str] = mapped_column(Text, nullable=False)
    invite_token_hash: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="invited", server_default="invited"
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class FamilyPermission(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Granular per-category permission grant for a family caregiver membership.
    Includes nullable `expires_at` (reported refinement to 2.1A spec) to enforce time-bound
    consent expiration alongside explicit `revoked_at`.
    """

    __tablename__ = "family_permissions"
    __table_args__ = (
        UniqueConstraint("membership_id", "permission_category", name="uq_family_perm_member_cat"),
        CheckConstraint(
            "permission_category IN ('emergency_alerts', 'live_location', 'medical_summary', "
            "'records_read', 'appointments', 'bookings_assist', 'billing')",
            name="valid_permission_category",
        ),
        CheckConstraint(
            "expires_at IS NULL OR granted_at IS NULL OR expires_at > granted_at",
            name="valid_permission_expiry",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR granted_at IS NULL OR revoked_at >= granted_at",
            name="valid_permission_revocation",
        ),
    )

    membership_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.family_memberships.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    permission_category: Mapped[str] = mapped_column(String(32), nullable=False)
    granted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
