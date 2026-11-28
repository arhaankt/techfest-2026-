"""SQLAlchemy ORM models for cameras, detection analyses, and cleanup records."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CameraConfigRecord(Base):
    """Configurable CCTV camera registry with backend RTSP status."""

    __tablename__ = "vision_cameras"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    sector: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(32), nullable=False, default="mumbai")
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rtsp_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Not Configured"
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class DetectionAnalysisRecord(Base):
    """Persisted record of an image upload or RTSP frame CV analysis."""

    __tablename__ = "vision_detection_analyses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    camera_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)
    model_status: Mapped[str] = mapped_column(String(64), nullable=False)
    tracker_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    detection_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detections_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    boom_fill_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    annotated_image_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    analyzed_at: Mapped[str] = mapped_column(String(64), nullable=False)


class CleanupRecord(Base):
    """Before-and-after cleanup photographic verification record."""

    __tablename__ = "vision_cleanup_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    boom_id: Mapped[str] = mapped_column(String(32), nullable=False)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    before_image_name: Mapped[str] = mapped_column(String(255), nullable=False)
    after_image_name: Mapped[str] = mapped_column(String(255), nullable=False)
    before_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    after_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
