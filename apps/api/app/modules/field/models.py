"""SQLAlchemy ORM model for persistent Field Operations PWA submissions."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FieldSubmissionRecord(Base):
    """Persistent mobile field report with photograph, GPS, Gemini AI estimate, and confirmation."""

    __tablename__ = "field_submissions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_submission_token: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    city: Mapped[str] = mapped_column(String(32), nullable=False, default="mumbai")
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    worker_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    image_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    image_mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    image_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    captured_at: Mapped[str] = mapped_column(String(64), nullable=False)

    gps_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNAVAILABLE"
    )

    ai_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ai_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    ai_analysis_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    ai_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    worker_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    worker_classification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)

    routing_recommendation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    fouling_alert: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cat3_alert: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submission_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="pending_confirmation"
    )

    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)
