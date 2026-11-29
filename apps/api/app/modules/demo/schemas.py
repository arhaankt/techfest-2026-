"""Pydantic schemas for Stage 11 Techfest Demonstration Mode & System Readiness."""

from typing import Literal

from pydantic import BaseModel

from app.modules.vision.schemas import RecordedVideoAnalysisResponse

ReadinessStatus = Literal[
    "CONNECTED",
    "AVAILABLE",
    "SIMULATED",
    "UNAVAILABLE",
    "PENDING HARDWARE",
]

HealthStatusTag = Literal[
    "LIVE",
    "RECORDED",
    "AI ESTIMATE",
    "SIMULATED",
    "UNAVAILABLE",
    "PENDING HARDWARE",
]


class ReadinessComponent(BaseModel):
    """Truthful operational readiness entry for a single TideLoop subsystem."""

    key: str
    name: str
    status: ReadinessStatus
    health_status_tag: HealthStatusTag
    provenance_label: str
    detail: str
    target_section: str


class DeploymentChecklistItem(BaseModel):
    """Production deployment configuration and security hygiene check."""

    item: str
    status: Literal["CONFIGURED", "OK", "ACTION NEEDED"]
    detail: str


class TechfestReadinessResponse(BaseModel):
    """Comprehensive live system readiness snapshot without fabricated hardware claims."""

    generated_at: str
    overall_demo_status: Literal["TECHFEST DEMO READY"] = "TECHFEST DEMO READY"
    database_backend: str
    yolo_detection_label: Literal["READY", "DETECTION UNAVAILABLE"]
    yolo_supports_waste: bool
    gemini_configured: bool
    telegram_configured: bool
    total_field_submissions: int
    total_recorded_videos: int
    total_epr_batches: int
    ledger_integrity_status: str
    connected_rtsp_count: int
    not_configured_rtsp_count: int
    active_mobile_sessions: int
    health_status_counts: dict[HealthStatusTag, int] = {}
    components: list[ReadinessComponent]
    deployment_checklist: list[DeploymentChecklistItem]


class DemoSampleVideoResult(BaseModel):
    """Result of generating and processing the built-in Techfest sample MP4 video."""

    message: str
    sample_label: Literal["RECORDED VIDEO ANALYSIS"] = "RECORDED VIDEO ANALYSIS"
    video_analysis: RecordedVideoAnalysisResponse
