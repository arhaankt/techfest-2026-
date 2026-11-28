"""SQLAlchemy ORM models for EPR waste batches, weighbridge records, and SHA-256 ledger."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class EprBatchRecord(Base):
    """Persistent waste traceability batch record."""

    __tablename__ = "epr_batches"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_batch_token: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    collection_timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
    collection_location: Mapped[str] = mapped_column(String(200), nullable=False)
    gps_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNAVAILABLE"
    )
    collection_source: Mapped[str] = mapped_column(String(32), nullable=False)
    field_submission_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    ai_estimates_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    material_categories_json: Mapped[str] = mapped_column(Text, nullable=False)
    contamination_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    measured_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_measurement_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    weight_measured_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    weight_operator: Mapped[str | None] = mapped_column(String(120), nullable=True)
    weight_evidence_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)

    destination_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    destination_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    facility_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="COLLECTED"
    )
    dispatch_timestamp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_confirmed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processed_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_documents_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EprWeightRecord(Base):
    """Individual weighbridge or scale measurement linked to an EPR batch."""

    __tablename__ = "epr_weight_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    measurement_method: Mapped[str] = mapped_column(String(64), nullable=False)
    measured_at: Mapped[str] = mapped_column(String(64), nullable=False)
    operator_confirmation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_attachment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_correction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EprLedgerEventRecord(Base):
    """Append-only SHA-256 hash-chained audit ledger event."""

    __tablename__ = "epr_ledger_events"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    batch_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
