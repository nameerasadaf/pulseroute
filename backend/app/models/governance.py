"""DPDP consent proofs, notifications, append-only audit logs, and integration registry."""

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
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, LegacyIdMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import NOTIFICATION_CHANNELS, PROVIDER_TYPES, sql_in


class ConsentRecord(UUIDv7PrimaryKeyMixin, LegacyIdMixin, Base):
    """
    Append-only DPDP consent grant/withdrawal proof history.
    Withdrawals MUST append a new `event_type='withdrawn'` row — never overwrite history.
    Phase 2.2D grants INSERT + SELECT ONLY (no UPDATE/DELETE/TRUNCATE) to `pr_app_rw`.
    """

    __tablename__ = "consent_records"
    __table_args__ = (
        CheckConstraint("event_type IN ('granted', 'withdrawn')", name="valid_consent_event_type"),
        Index("ix_consent_records_user_purpose_time", "user_id", "purpose", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en", server_default="en")
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class Notification(UUIDv7PrimaryKeyMixin, LegacyIdMixin, Base):
    """
    In-app and simulated alert records.

    SECURITY INVARIANT: A NULL `recipient_user_id` (present on legacy seeded records)
    MUST NEVER imply unrestricted visibility. RLS and FastAPI authorization enforce
    strict `recipient_user_id = current_user_id` or explicit scoped role + hospital_id.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(f"channel IN {sql_in(NOTIFICATION_CHANNELS)}", name="valid_channel"),
        Index("ix_notifications_recipient_read_time", "recipient_user_id", "is_read", "created_at"),
        Index("ix_notifications_hospital_role_time", "hospital_id", "recipient_role", "created_at"),
    )

    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    recipient_role: Mapped[str] = mapped_column(String(32), nullable=False)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="in_app", server_default="in_app")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info", server_default="info")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class AuditLog(UUIDv7PrimaryKeyMixin, Base):
    """
    Append-only sanitized security, PHI access, and family activity audit log.
    MUST NEVER store passwords, tokens, raw cookies, QR secrets, or full clinical text.
    Phase 2.2D grants INSERT + SELECT ONLY (no UPDATE/DELETE/TRUNCATE) to `pr_app_rw`.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_occurred_at", "occurred_at"),
        Index("ix_audit_logs_subject_time", "subject_user_id", "occurred_at"),
        Index("ix_audit_logs_actor_time", "actor_user_id", "occurred_at"),
    )

    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    metadata_sanitized: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class IntegrationConnection(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """
    Vendor-agnostic external adapter registry.
    `secret_ref` holds a vault/key identifier ONLY — NEVER plaintext credentials or API keys.
    """

    __tablename__ = "integration_connections"
    __table_args__ = (
        CheckConstraint(f"provider_type IN {sql_in(PROVIDER_TYPES)}", name="valid_provider_type"),
        CheckConstraint("environment IN ('sandbox', 'production')", name="valid_environment"),
        CheckConstraint("status IN ('inactive', 'testing', 'active', 'error')", name="valid_status"),
    )

    region_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"), nullable=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=True
    )
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_name: Mapped[str] = mapped_column(Text, nullable=False)
    environment: Mapped[str] = mapped_column(String(16), nullable=False, default="sandbox", server_default="sandbox")
    secret_ref: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="inactive", server_default="inactive")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
