"""Future government schemes, insurance policies, cost estimates, and preauthorization."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDv7PrimaryKeyMixin, utc_now
from app.models.constants import DATA_SOURCES, VERIFICATION_STATUSES, sql_in


class SchemePackage(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Reference package catalog for PM-JAY, Telangana Aarogyasri, and state schemes.
    Financial amounts use fixed-precision `NUMERIC(12, 2)`.
    """

    __tablename__ = "scheme_packages"
    __table_args__ = (
        UniqueConstraint("scheme_code", "package_code", name="uq_scheme_package_code"),
        CheckConstraint(
            "scheme_code IN ('pmjay', 'aarogyasri', 'state_other')",
            name="valid_scheme_code",
        ),
        CheckConstraint(
            "indicative_limit_inr IS NULL OR indicative_limit_inr >= 0",
            name="non_negative_indicative_limit",
        ),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        Index("ix_scheme_packages_region_scheme", "region_id", "scheme_code"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scheme_code: Mapped[str] = mapped_column(String(32), nullable=False)
    package_code: Mapped[str] = mapped_column(String(64), nullable=False)
    procedure_name: Mapped[str] = mapped_column(Text, nullable=False)
    indicative_limit_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_source: Mapped[str] = mapped_column(
        Text, nullable=False, default="simulated", server_default="simulated"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class InsurancePolicy(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Patient private, employer, PM-JAY, or Aarogyasri policy reference.
    `policy_number_enc` is a BYTEA schema placeholder for future application-level
    envelope encryption — encryption is NOT active yet.
    """

    __tablename__ = "insurance_policies"
    __table_args__ = (
        CheckConstraint(
            "policy_type IN ('private', 'employer', 'pmjay', 'aarogyasri')",
            name="valid_policy_type",
        ),
        CheckConstraint(
            f"verification_status IN {sql_in(VERIFICATION_STATUSES)}",
            name="valid_verification_status",
        ),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    payer_name: Mapped[str] = mapped_column(Text, nullable=False)
    policy_type: Mapped[str] = mapped_column(String(24), nullable=False)
    policy_number_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    policy_number_last4: Mapped[str | None] = mapped_column(String(8), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified", server_default="unverified"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class CostEstimate(UUIDv7PrimaryKeyMixin, Base):
    """
    [FUTURE] Non-blocking indicative treatment cost range with mandatory disclaimer.
    Financial amounts use fixed-precision `NUMERIC(12, 2)`.
    """

    __tablename__ = "cost_estimates"
    __table_args__ = (
        CheckConstraint("min_estimate_inr >= 0", name="non_negative_min_estimate"),
        CheckConstraint("max_estimate_inr >= min_estimate_inr", name="valid_estimate_range"),
        CheckConstraint(f"data_source IN {sql_in(DATA_SOURCES)}", name="valid_data_source"),
        Index("ix_cost_estimates_region_hospital", "region_id", "hospital_id"),
    )

    region_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.regions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    procedure_label: Mapped[str] = mapped_column(Text, nullable=False)
    min_estimate_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_estimate_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    breakdown_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    data_source: Mapped[str] = mapped_column(
        Text, nullable=False, default="simulated", server_default="simulated"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class PreauthRequest(UUIDv7PrimaryKeyMixin, TimestampMixin, Base):
    """
    [FUTURE] Insurance preauthorization workflow — MUST NEVER block emergency admission.
    Financial amount uses fixed-precision `NUMERIC(12, 2)`.
    """

    __tablename__ = "preauth_requests"
    __table_args__ = (
        CheckConstraint(
            "requested_amount_inr IS NULL OR requested_amount_inr >= 0",
            name="non_negative_requested_amount",
        ),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'query_raised', 'approved', 'rejected', 'cancelled')",
            name="valid_status",
        ),
        Index("ix_preauth_requests_patient_status", "patient_id", "status"),
        Index("ix_preauth_requests_hospital_status", "hospital_id", "status"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.insurance_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.hospitals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pulseroute.appointments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    requested_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft"
    )
    payer_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
