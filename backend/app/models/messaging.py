"""Future WhatsApp consent bindings and zero-PHI notification delivery outbox."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import NOTIFICATION_CHANNELS, sql_in


class WhatsappBinding(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Meta WhatsApp Business Platform consent binding (currently `DEMO / NOT CONNECTED`).
    `phone_enc` / `phone_bidx` are schema placeholders for future envelope encryption
    (not active yet). Never triggers messages without verified opt-in + consent proof.
    """

    __tablename__ = "whatsapp_bindings"
    __table_args__ = (
        CheckConstraint(
            "opt_in_status IN ('not_connected', 'pending_otp', 'opted_in', 'stopped')",
            name="valid_opt_in_status",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    phone_bidx: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    opt_in_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_connected", server_default="not_connected"
    )
    category_prefs_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    consent_record_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.consent_records.id", ondelete="RESTRICT"),
        nullable=True,
    )
    opted_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class NotificationDelivery(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Zero-PHI outbox queue & webhook delivery log.
    Stores approved DLT/Meta `template_id` and hashed short-lived `/s/<token>` references ONLY.
    MUST NEVER store plaintext credentials, raw action tokens, or clinical/medical text.
    """

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        CheckConstraint(f"channel IN {sql_in(NOTIFICATION_CHANNELS)}", name="valid_channel"),
        CheckConstraint(
            "delivery_status IN ('queued', 'sent', 'delivered', 'read', 'failed', 'simulated')",
            name="valid_delivery_status",
        ),
        CheckConstraint("attempt_count >= 0", name="non_negative_attempts"),
        Index("ix_notification_deliveries_status_retry", "delivery_status", "next_retry_at"),
        Index("ix_notification_deliveries_notification_id", "notification_id"),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.notifications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    template_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    action_token_hash: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    action_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="queued", server_default="queued"
    )
    attempt_count: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )
