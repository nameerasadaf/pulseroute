"""Identity, RBAC role assignments, session revocation, and DB-backed rate limits."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, LegacyIdMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import CANONICAL_ROLES, CIText, sql_in

if TYPE_CHECKING:
    from app.models.patient import PatientProfile

_ZERO_UUID = "00000000-0000-0000-0000-000000000000"


class User(UUIDv7PrimaryKeyMixin, LegacyIdMixin, TimestampMixin, Base):
    """
    Core auth identity (FastAPI Argon2id + HttpOnly cookies; NOT Supabase Auth).
    `phone_enc` / `phone_bidx` are schema placeholders for future envelope encryption.
    """

    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_active_not_deleted", "is_active", postgresql_where=text("deleted_at IS NULL")),
    )

    email: Mapped[str] = mapped_column(CIText(), unique=True, nullable=False)
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    phone_bidx: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    # Argon2id hash ONLY — never plaintext. NULL permitted for inactive non-login placeholders.
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_phone_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    role_assignments: Mapped[list["UserRoleAssignment"]] = relationship(
        back_populates="user", foreign_keys="UserRoleAssignment.user_id"
    )
    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", passive_deletes=True
    )
    patient_profile: Mapped["PatientProfile | None"] = relationship(
        back_populates="user", uselist=False
    )


class UserRoleAssignment(UUIDv7PrimaryKeyMixin, Base):
    """
    Scoped RBAC assignments supporting all 9 canonical target roles.
    All organization-scope foreign keys are resolved (Phase 2.2C).
    """

    __tablename__ = "user_role_assignments"
    __table_args__ = (
        CheckConstraint(f"role IN {sql_in(CANONICAL_ROLES)}", name="valid_canonical_role"),
        Index(
            "uq_user_role_active_scope",
            "user_id",
            "role",
            text(f"COALESCE(hospital_id, '{_ZERO_UUID}'::uuid)"),
            text(f"COALESCE(operator_id, '{_ZERO_UUID}'::uuid)"),
            text(f"COALESCE(pharmacy_id, '{_ZERO_UUID}'::uuid)"),
            text(f"COALESCE(laboratory_id, '{_ZERO_UUID}'::uuid)"),
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_user_role_assignments_hospital_id", "hospital_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    sub_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=True
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.ambulance_operators.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    pharmacy_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.pharmacies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    laboratory_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.laboratories.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    payer_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"), nullable=True
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="role_assignments", foreign_keys=[user_id])


class UserSession(UUIDv7PrimaryKeyMixin, Base):
    """
    Replaces backend/data/sessions.json.
    Stores ONLY SHA-256 digests (`jti_hash`, `refresh_token_hash`) — never raw tokens.
    """

    __tablename__ = "user_sessions"
    __table_args__ = (
        Index(
            "ix_user_sessions_user_active",
            "user_id",
            "expires_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="CASCADE"), nullable=False
    )
    jti_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    refresh_token_hash: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    device_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="sessions")


class RateLimitBucket(Base):
    """PostgreSQL-backed rate limiting buckets (replaces memory:// without Redis)."""

    __tablename__ = "rate_limit_buckets"
    __table_args__ = (
        CheckConstraint("hit_count >= 0", name="hit_count_non_negative"),
        Index("ix_rate_limit_buckets_expires_at", "expires_at"),
    )

    bucket_key: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
