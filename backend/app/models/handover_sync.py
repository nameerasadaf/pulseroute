"""Future PULSE PASS QR tokens, PULSE BRIDGE ER handover packets, and PULSE LITE offline sync."""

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
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now


class QrToken(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] PULSE PASS expiring emergency QR token.
    Stores ONLY the SHA-256 digest (`token_hash`) — NEVER plaintext opaque tokens.
    Exposes minimal emergency fields (`blood_group`, `allergies`, `emergency_contacts`)
    only — never full PHI or complete medical record history.
    """

    __tablename__ = "qr_tokens"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="valid_expiry_period"),
        CheckConstraint("scan_count >= 0", name="non_negative_scan_count"),
        Index("ix_qr_tokens_patient_expires", "patient_id", "expires_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    allowed_scope: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=lambda: ["blood_group", "allergies", "emergency_contacts"],
        server_default="{blood_group,allergies,emergency_contacts}",
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scan_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class ErHandoverPacket(UUIDv7PrimaryKeyMixin, Base):
    """[FUTURE] PULSE BRIDGE structured SBAR pre-arrival handover packet & ER acknowledgement."""

    __tablename__ = "er_handover_packets"
    __table_args__ = (
        Index("ix_er_handover_packets_request", "emergency_request_id"),
    )

    emergency_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.emergency_requests.id", ondelete="RESTRICT"),
        nullable=False,
    )
    authored_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    sbar_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    verified_verbally_by_staff: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    acknowledged_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.staff_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class OfflineSyncEvent(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] PULSE LITE offline synchronization ledger with idempotent replay keys.
    Queued offline events MUST NEVER be surfaced as dispatched or hospital-confirmed.
    """

    __tablename__ = "offline_sync_events"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_offline_sync_user_idem"),
        CheckConstraint(
            "sync_status IN ('queued', 'sent', 'confirmed', 'conflict', 'failed')",
            name="valid_sync_status",
        ),
        Index("ix_offline_sync_events_status_received", "sync_status", "received_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    client_device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    sync_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="queued", server_default="queued"
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
