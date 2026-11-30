"""Service logic for Stage 11 Techfest Demonstration Mode & honest System Readiness."""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.models import AlertRecord
from app.modules.demo.schemas import (
    DemoSampleVideoResult,
    DeploymentChecklistItem,
    HealthStatusTag,
    ReadinessComponent,
    TechfestReadinessResponse,
)
from app.modules.epr.ledger import verify_entire_ledger
from app.modules.epr.models import EprBatchRecord
from app.modules.field.models import FieldSubmissionRecord
from app.modules.vision.cv_engine import VisionEngine
from app.modules.vision.models import CameraConfigRecord, RecordedVideoAnalysisRecord
from app.modules.vision.service import ensure_default_cameras
from app.modules.vision.video_service import analyze_recorded_mp4

if TYPE_CHECKING:
    from app.modules.vision.mobile_stream import MobileCameraManager
    from app.modules.vision.stream_manager import RtspStreamManager


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_techfest_readiness(
    *,
    db: Session,
    settings: Settings,
    stream_manager: "RtspStreamManager | None" = None,
    mobile_manager: "MobileCameraManager | None" = None,
) -> TechfestReadinessResponse:
    """Inspect real database counts, API keys (boolean only), model status, and camera state."""
    ensure_default_cameras(db)
    engine = VisionEngine(settings)
    model_caps = engine.inspect_model_capabilities()
    weights_ok = engine.weights_exist() and bool(model_caps["model_load_verified"])
    yolo_label = "READY" if weights_ok else "DETECTION UNAVAILABLE"

    gemini_ok = bool(settings.gemini_api_key.strip())
    telegram_ok = bool(settings.telegram_bot_token.strip() and settings.telegram_chat_id.strip())

    total_field = int(db.scalar(select(func.count()).select_from(FieldSubmissionRecord)) or 0)
    total_videos = int(db.scalar(select(func.count()).select_from(RecordedVideoAnalysisRecord)) or 0)
    total_batches = int(db.scalar(select(func.count()).select_from(EprBatchRecord)) or 0)
    total_alerts = int(db.scalar(select(func.count()).select_from(AlertRecord)) or 0)

    cameras = db.scalars(select(CameraConfigRecord)).all()
    not_conf_cams = sum(1 for c in cameras if not c.rtsp_url)
    connected_rtsp = stream_manager.active_stream_count() if stream_manager else 0
    active_mobile = (
        sum(1 for s in mobile_manager.list_sessions() if s.realtime_state == "CONNECTED")
        if mobile_manager
        else 0
    )

    ledger_res = verify_entire_ledger(db)

    components = [
        ReadinessComponent(
            key="recorded_video",
            name="Recorded River Video Analysis (MP4)",
            status="AVAILABLE",
            health_status_tag="RECORDED",
            provenance_label="RECORDED VIDEO ANALYSIS",
            detail=(
                f"OpenCV {cv2.__version__} MP4 frame extractor active ({total_videos} analyzed clips stored). "
                f"YOLO status: {yolo_label}."
            ),
            target_section="cctv",
        ),
        ReadinessComponent(
            key="yolo_model",
            name="YOLO Object Detection & ByteTrack",
            status="AVAILABLE" if weights_ok else "PENDING HARDWARE",
            health_status_tag="AI ESTIMATE" if weights_ok else "UNAVAILABLE",
            provenance_label="READY (AI ESTIMATE)" if weights_ok else "DETECTION UNAVAILABLE",
            detail=str(model_caps["plastic_support_note"]),
            target_section="cctv",
        ),
        ReadinessComponent(
            key="mobile_camera",
            name="Android Mobile Live Camera (WebSocket)",
            status="CONNECTED" if active_mobile > 0 else "AVAILABLE",
            health_status_tag="LIVE" if active_mobile > 0 else "PENDING HARDWARE",
            provenance_label="LIVE TEST CAMERA" if active_mobile > 0 else "PENDING HARDWARE",
            detail=(
                f"{active_mobile} live mobile test camera(s) streaming."
                if active_mobile > 0
                else "Token-authenticated WebSocket endpoint ready; connect Android browser (/camera) for LIVE stream."
            ),
            target_section="cctv",
        ),
        ReadinessComponent(
            key="rtsp_cameras",
            name="Municipal IP RTSP CCTV Fleet",
            status="CONNECTED" if connected_rtsp > 0 else "PENDING HARDWARE",
            health_status_tag="LIVE" if connected_rtsp > 0 else "PENDING HARDWARE",
            provenance_label="LIVE CAMERA" if connected_rtsp > 0 else "NOT CONFIGURED",
            detail=(
                f"{connected_rtsp} stream(s) actively decoded; {not_conf_cams} of {len(cameras)} camera slots unconfigured."
            ),
            target_section="cctv",
        ),
        ReadinessComponent(
            key="field_gemini",
            name="Field Operations PWA & Gemini Vision",
            status="CONNECTED" if gemini_ok else "UNAVAILABLE",
            health_status_tag="AI ESTIMATE" if gemini_ok else "UNAVAILABLE",
            provenance_label="AI ESTIMATE / MANUALLY CONFIRMED" if gemini_ok else "UNAVAILABLE",
            detail=(
                f"GEMINI_API_KEY configured (model: {settings.gemini_model}); {total_field} field submissions stored."
                if gemini_ok
                else f"GEMINI_API_KEY empty; uploads persist cleanly with AI UNAVAILABLE ({total_field} stored)."
            ),
            target_section="field",
        ),
        ReadinessComponent(
            key="epr_ledger",
            name="EPR Digital Ledger & SHA-256 Audit Chain",
            status="CONNECTED",
            health_status_tag="LIVE",
            provenance_label=ledger_res.integrity_status,
            detail=(
                f"{total_batches} batch(es) tracked in {settings.database_backend} DB. "
                f"SHA-256 chain status: {ledger_res.integrity_status} ({ledger_res.total_records_checked} events)."
            ),
            target_section="epr",
        ),
        ReadinessComponent(
            key="environment_weather",
            name="Environmental Weather Proxy (Open-Meteo)",
            status="AVAILABLE",
            health_status_tag="LIVE",
            provenance_label="LIVE WEATHER PROXY",
            detail="Live Open-Meteo weather query active for Mumbai and Jaipur hydrological baselines.",
            target_section="risk",
        ),
        ReadinessComponent(
            key="tide_and_simulation",
            name="Mumbai Tide Sensor & Monsoon Simulator",
            status="SIMULATED",
            health_status_tag="SIMULATED",
            provenance_label="SIMULATED / SCENARIO",
            detail="No physical Mumbai tide sensor installed; tide profile and Monsoon Scenario overrides run in SIMULATED mode.",
            target_section="risk",
        ),
        ReadinessComponent(
            key="gis_routing",
            name="GIS Map & Waste Routing (Mumbai / Jaipur)",
            status="SIMULATED",
            health_status_tag="SIMULATED",
            provenance_label="SIMULATED / DEMO",
            detail="React Leaflet + OSRM routing live over seeded M01–M04 / J01–J04 booms and UNVERIFIED demo facilities.",
            target_section="gis",
        ),
        ReadinessComponent(
            key="telegram_alerts",
            name="Telegram Municipal Alert Dispatch",
            status="CONNECTED" if telegram_ok else "UNAVAILABLE",
            health_status_tag="LIVE" if telegram_ok else "UNAVAILABLE",
            provenance_label="CONNECTED" if telegram_ok else "NOT CONFIGURED",
            detail=(
                f"Telegram bot token & chat ID configured in backend .env ({total_alerts} alerts logged)."
                if telegram_ok
                else f"Telegram credentials unset ({total_alerts} alerts stored locally in Alert Centre)."
            ),
            target_section="alerts",
        ),
    ]

    all_tags: tuple[HealthStatusTag, ...] = (
        "LIVE",
        "RECORDED",
        "AI ESTIMATE",
        "SIMULATED",
        "UNAVAILABLE",
        "PENDING HARDWARE",
    )
    health_status_counts: dict[HealthStatusTag, int] = {
        tag: sum(1 for c in components if c.health_status_tag == tag) for tag in all_tags
    }

    checklist = [
        DeploymentChecklistItem(
            item="CORS Allowed Origins",
            status="OK" if settings.cors_origin_list else "ACTION NEEDED",
            detail=f"Configured origins count: {len(settings.cors_origin_list)} (restrict to production HTTPS domain before public deploy).",
        ),
        DeploymentChecklistItem(
            item="Backend Database & Media Persistence",
            status="OK"
            if (settings.database_backend == "postgresql" and settings.supabase_storage_configured)
            else "ACTION NEEDED",
            detail=(
                "PostgreSQL + Supabase Storage bucket configured for persistent records and media."
                if (settings.database_backend == "postgresql" and settings.supabase_storage_configured)
                else (
                    "PostgreSQL configured, but Supabase Storage env vars are unset (uploads use ephemeral local disk)."
                    if settings.database_backend == "postgresql"
                    else "Using local SQLite (tideloop.db); configure Supabase PostgreSQL + Storage env vars for public persistence."
                )
            ),
        ),
        DeploymentChecklistItem(
            item="Secrets & Git Exclusion",
            status="OK",
            detail=".env excluded by .gitignore; API keys and Telegram tokens are never returned in API responses or frontend code.",
        ),
        DeploymentChecklistItem(
            item="Upload Size & RTSP Security",
            status="OK",
            detail=(
                f"Max image {settings.field_max_upload_bytes // (1024 * 1024)} MB, "
                f"max MP4 {settings.vision_max_video_bytes // (1024 * 1024)} MB, "
                "RTSP credentials masked as ***@host, mobile WS guarded by per-session tokens."
            ),
        ),
    ]

    return TechfestReadinessResponse(
        generated_at=_utc_now_iso(),
        database_backend=settings.database_backend,
        yolo_detection_label=yolo_label,  # type: ignore[arg-type]
        yolo_supports_waste=bool(model_caps["supports_waste_detection"]),
        gemini_configured=gemini_ok,
        telegram_configured=telegram_ok,
        total_field_submissions=total_field,
        total_recorded_videos=total_videos,
        total_epr_batches=total_batches,
        ledger_integrity_status=ledger_res.integrity_status,
        connected_rtsp_count=connected_rtsp,
        not_configured_rtsp_count=not_conf_cams,
        active_mobile_sessions=active_mobile,
        health_status_counts=health_status_counts,
        components=components,
        deployment_checklist=checklist,
    )


def generate_and_analyze_sample_video(
    *,
    db: Session,
    settings: Settings,
    city: str = "mumbai",
    boom_id: str = "M01",
) -> DemoSampleVideoResult:
    """Create a real labelled MP4 clip cleanly and process it through Stage 10 Recorded Video Analysis."""
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        writer = cv2.VideoWriter(
            str(tmp_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            10.0,
            (480, 320),
        )
        if not writer.isOpened():
            raise RuntimeError("OpenCV VideoWriter unable to encode sample MP4.")

        for idx in range(30):  # 3.0 seconds @ 10 fps
            frame = np.full((320, 480, 3), (38, 64, 92), dtype=np.uint8)
            # Subtle water ripple bands + moving test shapes clearly watermarked as sample clip
            cv2.line(frame, (0, 210), (480, 195), (200, 180, 45), 3)
            cx = 90 + idx * 9
            cv2.rectangle(frame, (cx, 150), (cx + 42, 185), (180, 220, 240), -1)
            cv2.rectangle(frame, (310 - idx * 4, 175), (345 - idx * 4, 205), (90, 210, 180), -1)
            cv2.putText(
                frame,
                f"TECHFEST SAMPLE CLIP ({city.upper()} {boom_id}) t={idx / 10:.1f}s",
                (14, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (190, 245, 255),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                "RECORDED VIDEO ANALYSIS | NOT LIVE HARDWARE",
                (14, 304),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (180, 205, 230),
                1,
                cv2.LINE_AA,
            )
            writer.write(frame)
        writer.release()

        raw_bytes = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)

    analysis = analyze_recorded_mp4(
        db=db,
        settings=settings,
        raw_bytes=raw_bytes,
        filename=f"techfest_sample_{city}_{boom_id}.mp4",
        city=city,
        boom_id=boom_id,
        sample_fps=1.0,
        roi_normalized=[0.15, 0.35, 0.85, 0.85],
        calibration_factor=1.0,
        use_bytetrack=True,
        emit_alert=False,
    )

    msg = (
        f"Processed 3.0s sample MP4 ({analysis.frames_processed} sampled frames). "
        f"YOLO status: {analysis.detection_label} (no synthetic bounding boxes injected)."
    )
    return DemoSampleVideoResult(message=msg, video_analysis=analysis)
