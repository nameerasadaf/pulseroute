"""Geography & pan-India regional configuration model (`pulseroute.regions`)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import Boolean, CheckConstraint, DateTime, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDv7PrimaryKeyMixin, utc_now


class Region(UUIDv7PrimaryKeyMixin, Base):
    """Operational region driving pan-India expansion (Hyderabad `IN-TG-HYD` pilot)."""

    __tablename__ = "regions"
    __table_args__ = (
        CheckConstraint("road_multiplier > 0", name="road_multiplier_positive"),
        CheckConstraint("avg_emergency_speed_kmh > 0", name="avg_speed_positive"),
    )

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    state_code: Mapped[str] = mapped_column(String(16), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN", server_default="IN")
    emergency_number: Mapped[str] = mapped_column(String(16), nullable=False, default="112", server_default="112")
    ambulance_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    supported_languages: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=lambda: ["en"], server_default="{en}"
    )
    default_schemes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    road_multiplier: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("1.35"), server_default="1.35"
    )
    avg_emergency_speed_kmh: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("24.0"), server_default="24.0"
    )
    # PostGIS WGS 84 great-circle geometry (always store as ST_MakePoint(lng, lat))
    center_point: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    boundary: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
