"""Pydantic schemas for Stage 3 & Stage 10 AI Vision, Real-Time RTSP Streaming, and Hardware APIs."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

CameraConnectionStatus = Literal["Connected", "Disconnected", "Not Configured"]
RealtimeCameraState = Literal[
    "NOT CONFIGURED",
    "CONNECTING",
    "CONNECTED",
    "RECONNECTING",
    "DISCONNECTED",
    "ERROR",
]
FeedTruthLabel = Literal["LIVE CAMERA", "TEST STREAM", "SIMULATED", "DISCONNECTED"]


def validate_normalized_roi(roi: list[float] | None) -> list[float] | None:
    """Validate normalized [x1, y1, x2, y2] ROI bounds in [0, 1]."""
    if roi is None:
        return None
    if len(roi) != 4:
        raise ValueError("ROI must contain exactly 4 normalized coordinates: [x1, y1, x2, y2].")
    x1, y1, x2, y2 = [float(v) for v in roi]
    if not (0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0):
        raise ValueError("ROI coordinates must satisfy 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1.")
    return [round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)]


class HardwareCapabilities(BaseModel):
    """Runtime CPU, memory, and CUDA/PyTorch hardware capacity snapshot."""

    cpu_cores: int
    ram_total_mb: int | None = None
    opencv_version: str | None = None
    cuda_available: bool = False
    cuda_device_count: int = 0
    gpu_name: str | None = None
    torch_available: bool = False
    active_stream_count: int = 0
    max_configured_streams: int = 4
    benchmark_note: str = (
        "Simultaneous camera capacity depends on live RTSP resolution, YOLO weights, and host load; "
        "no fixed camera throughput is guaranteed without measuring target hardware."
    )


class CategorySupportItem(BaseModel):
    """Mapping between target operational waste category and actual loaded YOLO classes."""

    category: str
    support_level: Literal["SUPPORTED", "PARTIAL / UNCERTAIN", "UNSUPPORTED"]
    mapped_classes: list[str] = []
    note: str


class VisionSystemStatus(BaseModel):
    """Capabilities, model inspection, hardware metrics, and camera readiness."""

    opencv_available: bool
    opencv_version: str | None
    ultralytics_available: bool
    bytetrack_supported: bool
    yolo_model_path: str
    weights_available: bool
    model_status: Literal["ready", "weights_missing", "runtime_unavailable"]
    detection_label: Literal["READY", "DETECTION UNAVAILABLE"] = "DETECTION UNAVAILABLE"
    model_load_verified: bool = False
    model_architecture: str | None = None
    supported_classes: list[str] = []
    supports_waste_detection: bool = False
    plastic_support_note: str = ""
    category_support: list[CategorySupportItem] = []
    setup_instructions: str | None = None
    camera_counts: dict[CameraConnectionStatus, int]
    hardware: HardwareCapabilities | None = None


class DetectedObject(BaseModel):
    """Single detected object produced by Ultralytics YOLO with certainty metadata."""

    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox_xyxy: list[float]
    bbox_normalized: list[float]
    track_id: int | None = None
    box_area_pct: float | None = None
    confidence_tier: Literal["confirmed", "uncertain"] = "confirmed"
    uncertainty_reason: str | None = None


class BoomFillEstimate(BaseModel):
    """2D surface pixel-area estimation within a calibrated boom ROI."""

    boom_id: str | None = None
    estimated_surface_coverage_pct: float | None = None
    roi_box_normalized: list[float]
    roi_pixel_area: int
    covered_pixel_area: int | None = None
    estimation_method: str
    calibration_factor: float = 1.0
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
    inference_fps: float = Field(default=1.0, ge=0.2, le=5.0)
    inference_width: int = Field(default=640, ge=320, le=1920)
    roi_box_normalized: list[float] | None = None
    roi_calibration_factor: float = Field(default=1.0, ge=0.1, le=3.0)
    alert_coverage_threshold_pct: float = Field(default=80.0, ge=10.0, le=100.0)
    waste_alert_enabled: bool = True
    is_test_stream: bool = False

    @field_validator("roi_box_normalized")
    @classmethod
    def check_roi(cls, value: list[float] | None) -> list[float] | None:
        return validate_normalized_roi(value)


class CameraUpdatePayload(BaseModel):
    """Partial update payload for an existing camera."""

    label: str | None = Field(default=None, min_length=2, max_length=128)
    sector: str | None = Field(default=None, min_length=2, max_length=160)
    city: Literal["mumbai", "jaipur"] | None = None
    boom_id: str | None = Field(default=None, max_length=32)
    rtsp_url: str | None = Field(default=None, max_length=512)
    enabled: bool | None = None
    inference_fps: float | None = Field(default=None, ge=0.2, le=5.0)
    inference_width: int | None = Field(default=None, ge=320, le=1920)
    roi_box_normalized: list[float] | None = None
    roi_calibration_factor: float | None = Field(default=None, ge=0.1, le=3.0)
    alert_coverage_threshold_pct: float | None = Field(default=None, ge=10.0, le=100.0)
    waste_alert_enabled: bool | None = None
    is_test_stream: bool | None = None

    @field_validator("roi_box_normalized")
    @classmethod
    def check_roi(cls, value: list[float] | None) -> list[float] | None:
        return validate_normalized_roi(value)


class CameraView(BaseModel):
    """Public camera configuration with masked RTSP credentials and live stream telemetry."""

    id: str
    label: str
    sector: str
    city: str
    boom_id: str | None = None
    rtsp_configured: bool
    rtsp_url_masked: str | None = None
    enabled: bool
    status: CameraConnectionStatus
    realtime_state: RealtimeCameraState
    feed_label: FeedTruthLabel
    detection_label: Literal["READY", "DETECTION UNAVAILABLE"] = "DETECTION UNAVAILABLE"
    last_error: str | None = None
    last_checked_at: str | None = None
    last_frame_at: str | None = None
    updated_at: str
    stream_active: bool = False
    analysis_active: bool = False
    reconnect_attempts: int = 0
    measured_stream_fps: float | None = None
    inference_fps: float = 1.0
    inference_width: int = 640
    roi_box_normalized: list[float] = [0.15, 0.35, 0.85, 0.85]
    roi_calibration_factor: float = 1.0
    alert_coverage_threshold_pct: float = 80.0
    waste_alert_enabled: bool = True
    is_test_stream: bool = False
    live_stream_url: str | None = None
    latest_analysis: DetectionAnalysisResponse | None = None


class CameraProbeResponse(BaseModel):
    """Result of a backend-only OpenCV RTSP stream connectivity probe."""

    camera_id: str
    status: CameraConnectionStatus
    realtime_state: RealtimeCameraState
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


class RecordedVideoFrameResult(BaseModel):
    """Single sampled frame result from a recorded MP4 video."""

    frame_index: int
    video_timestamp_sec: float
    tracker_mode: str
    detection_count: int
    detections: list[DetectedObject]
    boom_coverage_pct: float | None = None
    annotated_image_url: str | None = None


class RecordedVideoAnalysisResponse(BaseModel):
    """Complete recorded MP4 analysis summary and frame timeline."""

    id: str
    source_label: Literal["RECORDED VIDEO ANALYSIS"] = "RECORDED VIDEO ANALYSIS"
    city: str
    boom_id: str | None = None
    filename: str
    video_url: str
    file_size_bytes: int
    duration_seconds: float
    video_fps: float
    total_frames: int
    width: int
    height: int
    sample_fps: float
    frames_processed: int
    roi_box_normalized: list[float]
    roi_calibration_factor: float
    model_status: Literal["ready", "weights_missing", "runtime_unavailable"]
    detection_label: Literal["READY", "DETECTION UNAVAILABLE"]
    tracker_mode: str
    supported_classes: list[str] = []
    total_detections: int
    confirmed_detections: int = 0
    uncertain_detections: int = 0
    class_counts: dict[str, int] = {}
    unique_track_ids: list[int] = []
    max_boom_coverage_pct: float | None = None
    avg_boom_coverage_pct: float | None = None
    processing_duration_seconds: float | None = None
    clip_role: Literal["general", "before_cleanup", "after_cleanup"] = "general"
    source_context: str | None = None
    recorded_date: str | None = None
    is_mass_estimate: bool = False
    calibration_note: str
    frame_results: list[RecordedVideoFrameResult] = []
    created_at: str


class MobileSessionCreatePayload(BaseModel):
    """Request to create an authenticated LIVE TEST CAMERA mobile streaming session."""

    city: Literal["mumbai", "jaipur"] = "mumbai"
    boom_id: str | None = Field(default=None, max_length=32)
    label: str = Field(default="Android Mobile Test Camera", min_length=2, max_length=128)
    inference_fps: float = Field(default=1.5, ge=0.2, le=5.0)
    inference_width: int = Field(default=640, ge=320, le=1280)
    roi_box_normalized: list[float] | None = None
    calibration_factor: float = Field(default=1.0, ge=0.1, le=3.0)
    alert_coverage_threshold_pct: float = Field(default=80.0, ge=10.0, le=100.0)

    @field_validator("roi_box_normalized")
    @classmethod
    def check_roi(cls, value: list[float] | None) -> list[float] | None:
        return validate_normalized_roi(value)


class MobileCameraSessionView(BaseModel):
    """Public metadata for an active/stopped LIVE TEST CAMERA session (never exposes secrets)."""

    session_id: str
    source_label: Literal["LIVE TEST CAMERA"] = "LIVE TEST CAMERA"
    city: str
    boom_id: str | None = None
    label: str
    realtime_state: RealtimeCameraState
    detection_label: Literal["READY", "DETECTION UNAVAILABLE"]
    supported_classes: list[str] = []
    stream_active: bool
    frames_received: int
    last_frame_at: str | None = None
    measured_fps: float | None = None
    inference_fps: float
    inference_width: int
    roi_box_normalized: list[float]
    calibration_factor: float
    alert_coverage_threshold_pct: float
    last_error: str | None = None
    latest_analysis: DetectionAnalysisResponse | None = None
    created_at: str


class MobileSessionPairResponse(BaseModel):
    """Initial pairing credentials returned ONCE upon session creation."""

    session: MobileCameraSessionView
    ingest_token: str
    viewer_token: str
    mobile_connect_path: str
    ingest_ws_path: str
    stream_path: str
    snapshot_path: str
