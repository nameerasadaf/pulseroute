"""Emergency coordination requests, append-only status events, and route estimates."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdempotencyMixin, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import EMERGENCY_CATEGORIES, EMERGENCY_STATUSES, sql_in


class EmergencyRequest(UUIDv7PrimaryKeyMixin, IdempotencyMixin, TimestampMixin, Base):
    """
    Immediate, unblocked emergency coordination request (NEVER auto-accepted).
    `contact_phone_enc` / `emergency_contact_enc` are BYTEA placeholders for future envelope encryption.
    """

    __tablename__ = "emergency_requests"
    __table_args__ = (
        CheckConstraint("age_snapshot IS NULL OR (age_snapshot BETWEEN 0 AND 120)", name="valid_age_snapshot"),
        CheckConstraint(f"category IN {sql_in(EMERGENCY_CATEGORIES)}", name="valid_category"),
        CheckConstraint("match_score IS NULL OR (match_score BETWEEN 0 AND 100)", name="valid_match_score"),
        CheckConstraint("transport_mode IN ('ambulance', 'self')", name="valid_transport_mode"),
        CheckConstraint(f"status IN {sql_in(EMERGENCY_STATUSES)}", name="valid_status"),
        Index(
            "uq_emergency_requests_patient_idempotency",
            "patient_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_emergency_requests_hospital_status_created", "selected_hospital_id", "status", "created_at"),
        Index("ix_emergency_requests_patient_created", "patient_id", "created_at"),
    )

    display_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="RESTRICT"), nullable=False
    )
    patient_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.patient_profiles.id", ondelete="RESTRICT"), nullable=True
    )
    patient_name_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    age_snapshot: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    contact_phone_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    emergency_contact_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    location_label: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    # Non-diagnostic self-reported note ONLY — never alters clinical ranking
    self_reported_urgency: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_speciality: Mapped[str | None] = mapped_column(Text, nullable=True)
    situation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    allergies_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    history_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=True
    )
    fallback_hospital_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, default=list, server_default="{}"
    )
    match_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    transport_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_hospital", server_default="pending_hospital"
    )
    ack_sla_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hospital_response_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    hospital_responded_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    hospital_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    migration_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status_events: Mapped[list["EmergencyStatusEvent"]] = relationship(
        back_populates="emergency_request", order_by="EmergencyStatusEvent.created_at"
    )


class EmergencyStatusEvent(UUIDv7PrimaryKeyMixin, Base):
    """
    Append-only emergency status transition history.
    Phase 2.2D grants INSERT + SELECT ONLY (no UPDATE/DELETE/TRUNCATE) to `pr_app_rw`.
    """

    __tablename__ = "emergency_status_events"
    __table_args__ = (
        CheckConstraint(f"to_status IN {sql_in(EMERGENCY_STATUSES)}", name="valid_to_status"),
        CheckConstraint(f"from_status IS NULL OR from_status IN {sql_in(EMERGENCY_STATUSES)}", name="valid_from_status"),
        Index("ix_emergency_status_events_req_created", "emergency_request_id", "created_at"),
    )

    emergency_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.emergency_requests.id", ondelete="RESTRICT"),
        nullable=False,
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    emergency_request: Mapped["EmergencyRequest"] = relationship(back_populates="status_events")


class EmergencyRouteEstimate(UUIDv7PrimaryKeyMixin, Base):
    """PULSE PATH route estimate (`traffic_aware=false` for OSRM / Haversine estimates)."""

    __tablename__ = "emergency_route_estimates"
    __table_args__ = (
        CheckConstraint("route_type IN ('fastest', 'shortest', 'fallback_simulated')", name="valid_route_type"),
        CheckConstraint("distance_meters >= 0", name="valid_distance_meters"),
        CheckConstraint("duration_seconds >= 0", name="valid_duration_seconds"),
    )

    emergency_request_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.emergency_requests.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    origin_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    route_path: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="LINESTRING", srid=4326, spatial_index=True), nullable=True
    )
    route_type: Mapped[str] = mapped_column(String(24), nullable=False, default="fastest", server_default="fastest")
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    traffic_aware: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    distance_meters: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
