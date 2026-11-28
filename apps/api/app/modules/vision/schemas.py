"""Pydantic schemas for Stage 3 AI Vision, CCTV RTSP, Boom Fill, and Cleanup APIs."""

from typing import Literal

from pydantic import BaseModel, Field

CameraConnectionStatus = Literal["Connected", "Disconnected", "Not Configured"]


class VisionSystemStatus(BaseModel):
    """Capabilities and weight readiness of the CV runtime."""

    opencv_available: bool
    opencv_version: str | None
    ultralytics_available: bool
    bytetrack_supported: bool
    yolo_model_path: str
    weights_available: bool
    model_status: Literal["ready", "weights_missing", "runtime_unavailable"]
    setup_instructions: str | None = None
    camera_counts: dict[CameraConnectionStatus, int]


class DetectedObject(BaseModel):
    """Single detected object produced by Ultralytics YOLO."""

    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox_xyxy: list[float]
    bbox_normalized: list[float]
    track_id: int | None = None


class BoomFillEstimate(BaseModel):
    """2D surface pixel-area estimation within a calibrated boom ROI."""

    boom_id: str | None = None
    estimated_surface_coverage_pct: float | None = None
    roi_box_normalized: list[float]
    roi_pixel_area: int
    covered_pixel_area: int | None = None
    estimation_method: str
    is_mass_estimate: bool = False
    calibration_note: str


class DetectionAnalysisResponse(BaseModel):
    """Result payload returned by image upload and RTSP frame analysis endpoints."""

    analysis_id: str
    source_type: Literal["image_upload", "rtsp_frame"]
    camera_id: str | None = None
    boom_id: str | None = None
    filename: str
    image_width: int
    image_height: int
    model_status: Literal["ready", "weights_missing", "runtime_unavailable"]
    weights_available: bool
    setup_instructions: str | None = None
    tracker_mode: str
    detection_count: int
    detections: list[DetectedObject]
    boom_fill_estimate: BoomFillEstimate
    annotated_image_url: str | None = None
    timestamp: str


class CameraCreateOrUpdate(BaseModel):
    """Request body to register or update a CCTV camera configuration."""

    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=2, max_length=128)
    sector: str = Field(min_length=2, max_length=160)
    city: Literal["mumbai", "jaipur"] = "mumbai"
    boom_id: str | None = Field(default=None, max_length=32)
    rtsp_url: str | None = Field(default=None, max_length=512)
    enabled: bool = True


class CameraUpdatePayload(BaseModel):
    """Partial update payload for an existing camera."""

    label: str | None = Field(default=None, min_length=2, max_length=128)
    sector: str | None = Field(default=None, min_length=2, max_length=160)
    city: Literal["mumbai", "jaipur"] | None = None
    boom_id: str | None = Field(default=None, max_length=32)
    rtsp_url: str | None = Field(default=None, max_length=512)
    enabled: bool | None = None


class CameraView(BaseModel):
    """Public camera configuration with masked RTSP credentials and live status."""

    id: str
    label: str
    sector: str
    city: str
    boom_id: str | None = None
    rtsp_configured: bool
    rtsp_url_masked: str | None = None
    enabled: bool
    status: CameraConnectionStatus
    last_error: str | None = None
    last_checked_at: str | None = None
    updated_at: str
    latest_analysis: DetectionAnalysisResponse | None = None


class CameraProbeResponse(BaseModel):
    """Result of a backend-only OpenCV RTSP stream connectivity probe."""

    camera_id: str
    status: CameraConnectionStatus
    detail: str
    checked_at: str


class CleanupRecordView(BaseModel):
    """Before-and-after cleanup photographic record."""

    id: str
    boom_id: str
    city: str
    notes: str
    before_image_url: str
    after_image_url: str
    before_coverage_pct: float | None = None
    after_coverage_pct: float | None = None
    is_mass_estimate: bool = False
    calibration_note: str
    created_at: str
