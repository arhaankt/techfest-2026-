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
    realtime_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="NOT CONFIGURED"
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_frame_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    inference_fps: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    inference_width: Mapped[int] = mapped_column(Integer, nullable=False, default=640)
    roi_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[0.15, 0.35, 0.85, 0.85]"
    )
    roi_calibration_factor: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0
    )
    alert_coverage_threshold_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=80.0
    )
    waste_alert_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    is_test_stream: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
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


class RecordedVideoAnalysisRecord(Base):
    """Persisted recorded MP4 river/pollution video analysis run."""

    __tablename__ = "vision_recorded_videos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    video_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    video_fps: Mapped[float] = mapped_column(Float, nullable=False)
    total_frames: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_fps: Mapped[float] = mapped_column(Float, nullable=False)
    frames_processed: Mapped[int] = mapped_column(Integer, nullable=False)
    roi_json: Mapped[str] = mapped_column(Text, nullable=False)
    roi_calibration_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    model_status: Mapped[str] = mapped_column(String(64), nullable=False)
    tracker_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    supported_classes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    total_detections: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unique_track_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    max_boom_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_boom_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    clip_role: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    source_context: Mapped[str | None] = mapped_column(String(160), nullable=True)
    recorded_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frame_results_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
