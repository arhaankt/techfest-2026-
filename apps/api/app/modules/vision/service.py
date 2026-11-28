"""Persistence & orchestration service for Stage 3 Vision & CCTV workflows."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.vision.cv_engine import (
    BOOM_CALIBRATION_NOTE,
    FrameAnalysisResult,
    VisionEngine,
    mask_rtsp_url,
    validate_rtsp_url,
)
from app.modules.vision.models import (
    CameraConfigRecord,
    CleanupRecord,
    DetectionAnalysisRecord,
)
from app.modules.vision.schemas import (
    BoomFillEstimate,
    CameraConnectionStatus,
    CameraCreateOrUpdate,
    CameraProbeResponse,
    CameraUpdatePayload,
    CameraView,
    CleanupRecordView,
    DetectedObject,
    DetectionAnalysisResponse,
    VisionSystemStatus,
)

DEFAULT_CAMERA_SLOTS = [
    ("CAM-M01", "Mithi Vakola North", "Sector M01 · Mithi River", "mumbai", "M01"),
    ("CAM-M02", "Mahim Causeway West", "Sector M02 · Mahim Creek", "mumbai", "M02"),
    ("CAM-M03", "Bandra Storm Channel", "Sector M03 · Bandra Outfall", "mumbai", "M03"),
    ("CAM-M04", "Versova Malad Confluence", "Sector M04 · Versova Creek", "mumbai", "M04"),
    ("CAM-J01", "Amanishah North Bridge", "Sector J01 · Amanishah Nallah", "jaipur", "J01"),
    ("CAM-J02", "Dravyavati Sodala Span", "Sector J02 · Dravyavati River", "jaipur", "J02"),
    ("CAM-J03", "Mansagar Inlet Gate", "Sector J03 · Mansagar Basin", "jaipur", "J03"),
    ("CAM-J04", "Brahmapuri Culvert", "Sector J04 · Brahmapuri Drain", "jaipur", "J04"),
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_default_cameras(db: Session) -> None:
    """Seed empty camera slots (Not Configured, zero invented RTSP URLs) if none exist."""
    existing = db.scalar(select(CameraConfigRecord.id).limit(1))
    if existing is not None:
        return

    now = _utc_now_iso()
    for cam_id, label, sector, city, boom_id in DEFAULT_CAMERA_SLOTS:
        db.add(
            CameraConfigRecord(
                id=cam_id,
                label=label,
                sector=sector,
                city=city,
                boom_id=boom_id,
                rtsp_url=None,
                enabled=True,
                last_status="Not Configured",
                last_error=None,
                last_checked_at=None,
                updated_at=now,
            )
        )
    db.commit()


def _analysis_record_to_schema(record: DetectionAnalysisRecord) -> DetectionAnalysisResponse:
    raw_detections = json.loads(record.detections_json)
    raw_fill = json.loads(record.boom_fill_json)
    annotated_url = (
        f"/api/v1/vision/uploads/analyses/{record.annotated_image_name}"
        if record.annotated_image_name
        else None
    )
    return DetectionAnalysisResponse(
        analysis_id=record.id,
        source_type=record.source_type,  # type: ignore[arg-type]
        camera_id=record.camera_id,
        boom_id=record.boom_id,
        filename=record.filename,
        image_width=record.image_width,
        image_height=record.image_height,
        model_status=record.model_status,  # type: ignore[arg-type]
        weights_available=record.model_status == "ready",
        setup_instructions=None,
        tracker_mode=record.tracker_mode,
        detection_count=record.detection_count,
        detections=[DetectedObject(**d) for d in raw_detections],
        boom_fill_estimate=BoomFillEstimate(**raw_fill),
        annotated_image_url=annotated_url,
        timestamp=record.analyzed_at,
    )


def get_vision_status(db: Session, engine: VisionEngine, settings: Settings) -> VisionSystemStatus:
    """Return runtime capability & camera connection summary."""
    ensure_default_cameras(db)
    cameras = db.scalars(select(CameraConfigRecord)).all()
    counts: dict[CameraConnectionStatus, int] = {
        "Connected": 0,
        "Disconnected": 0,
        "Not Configured": 0,
    }
    for cam in cameras:
        status_key: CameraConnectionStatus = (
            cam.last_status
            if cam.last_status in counts
            else "Not Configured"
        )  # type: ignore[assignment]
        counts[status_key] += 1

    weights_ok = engine.weights_exist()
    ultralytics_ok = engine.ultralytics_installed()
    model_status = (
        "runtime_unavailable"
        if not ultralytics_ok
        else ("ready" if weights_ok else "weights_missing")
    )

    return VisionSystemStatus(
        opencv_available=True,
        opencv_version=cv2.__version__,
        ultralytics_available=ultralytics_ok,
        bytetrack_supported=engine.bytetrack_supported(),
        yolo_model_path=settings.yolo_model_path,
        weights_available=weights_ok,
        model_status=model_status,
        setup_instructions=engine.setup_instructions(),
        camera_counts=counts,
    )


def list_cameras(
    db: Session,
    city: str | None = None,
) -> list[CameraView]:
    """List registered CCTV cameras with their latest detection run (if any)."""
    ensure_default_cameras(db)
    stmt = select(CameraConfigRecord).order_by(CameraConfigRecord.id)
    if city:
        stmt = stmt.where(CameraConfigRecord.city == city)
    cameras = db.scalars(stmt).all()

    analyses = db.scalars(
        select(DetectionAnalysisRecord).order_by(DetectionAnalysisRecord.analyzed_at.desc())
    ).all()
    latest_by_camera: dict[str, DetectionAnalysisResponse] = {}
    latest_by_boom: dict[str, DetectionAnalysisResponse] = {}
    for row in analyses:
        schema = _analysis_record_to_schema(row)
        if row.camera_id and row.camera_id not in latest_by_camera:
            latest_by_camera[row.camera_id] = schema
        if row.boom_id and row.boom_id not in latest_by_boom:
            latest_by_boom[row.boom_id] = schema

    views: list[CameraView] = []
    for cam in cameras:
        rtsp_configured = bool(cam.rtsp_url)
        status: CameraConnectionStatus = (
            "Not Configured"
            if not rtsp_configured
            else (cam.last_status if cam.last_status in {"Connected", "Disconnected"} else "Disconnected")  # type: ignore[assignment]
        )
        latest = latest_by_camera.get(cam.id) or (
            latest_by_boom.get(cam.boom_id) if cam.boom_id else None
        )
        views.append(
            CameraView(
                id=cam.id,
                label=cam.label,
                sector=cam.sector,
                city=cam.city,
                boom_id=cam.boom_id,
                rtsp_configured=rtsp_configured,
                rtsp_url_masked=mask_rtsp_url(cam.rtsp_url),
                enabled=cam.enabled,
                status=status,
                last_error=cam.last_error,
                last_checked_at=cam.last_checked_at,
                updated_at=cam.updated_at,
                latest_analysis=latest,
            )
        )
    return views


def upsert_camera(db: Session, payload: CameraCreateOrUpdate) -> CameraView:
    """Create or replace a camera entry without inventing RTSP URLs."""
    ensure_default_cameras(db)
    cleaned_rtsp = validate_rtsp_url(payload.rtsp_url)
    now = _utc_now_iso()
    record = db.get(CameraConfigRecord, payload.id)
    status: CameraConnectionStatus = "Disconnected" if cleaned_rtsp else "Not Configured"

    if record is None:
        record = CameraConfigRecord(
            id=payload.id.strip(),
            label=payload.label.strip(),
            sector=payload.sector.strip(),
            city=payload.city,
            boom_id=payload.boom_id.strip() if payload.boom_id else None,
            rtsp_url=cleaned_rtsp,
            enabled=payload.enabled,
            last_status=status,
            last_error="Stream URL saved; run backend probe to verify." if cleaned_rtsp else None,
            last_checked_at=None,
            updated_at=now,
        )
        db.add(record)
    else:
        record.label = payload.label.strip()
        record.sector = payload.sector.strip()
        record.city = payload.city
        record.boom_id = payload.boom_id.strip() if payload.boom_id else None
        record.rtsp_url = cleaned_rtsp
        record.enabled = payload.enabled
        record.last_status = status
        record.last_error = "Stream URL updated; run backend probe to verify." if cleaned_rtsp else None
        record.updated_at = now

    db.commit()
    return next(c for c in list_cameras(db) if c.id == record.id)


def update_camera(db: Session, camera_id: str, payload: CameraUpdatePayload) -> CameraView | None:
    """Partially update an existing camera record."""
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        return None

    if payload.label is not None:
        record.label = payload.label.strip()
    if payload.sector is not None:
        record.sector = payload.sector.strip()
    if payload.city is not None:
        record.city = payload.city
    if payload.boom_id is not None:
        record.boom_id = payload.boom_id.strip() or None
    if payload.enabled is not None:
        record.enabled = payload.enabled
    if payload.rtsp_url is not None:
        cleaned = validate_rtsp_url(payload.rtsp_url)
        record.rtsp_url = cleaned
        record.last_status = "Disconnected" if cleaned else "Not Configured"
        record.last_error = (
            "Stream URL updated; run backend probe to verify." if cleaned else None
        )

    record.updated_at = _utc_now_iso()
    db.commit()
    return next(c for c in list_cameras(db) if c.id == record.id)


def probe_camera(
    db: Session,
    engine: VisionEngine,
    camera_id: str,
    settings: Settings | None = None,
) -> CameraProbeResponse | None:
    """Probe an RTSP camera stream strictly from the backend OpenCV client."""
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        return None

    previous_status = record.last_status
    now = _utc_now_iso()
    if not record.rtsp_url:
        record.last_status = "Not Configured"
        record.last_error = None
        record.last_checked_at = now
        db.commit()
        return CameraProbeResponse(
            camera_id=record.id,
            status="Not Configured",
            detail="No RTSP URL configured for this camera.",
            checked_at=now,
        )

    ok, detail, _ = engine.probe_rtsp_stream(record.rtsp_url)
    status: CameraConnectionStatus = "Connected" if ok else "Disconnected"
    record.last_status = status
    record.last_error = None if ok else detail
    record.last_checked_at = now
    record.updated_at = now
    db.commit()

    if settings is not None and previous_status == "Connected" and status == "Disconnected":
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"camera_disconnected:{record.id}",
            event_type="camera_disconnected",
            severity="HIGH",
            city=record.city,
            asset_id=record.id,
            title=f"Configured CCTV Camera Disconnected — {record.id}",
            measured_or_estimated_value="Connected -> Disconnected",
            data_provenance="LIVE",
            source="Stage 3 Backend OpenCV RTSP Monitor",
            explanation=f"Previously connected camera {record.label} ({record.sector}) lost RTSP stream: {detail}",
            recommended_action="Check camera power, NVR network link, and RTSP credentials.",
            event_timestamp=now,
        )

    return CameraProbeResponse(
        camera_id=record.id,
        status=status,
        detail=detail,
        checked_at=now,
    )


def save_analysis(
    db: Session,
    settings: Settings,
    result: FrameAnalysisResult,
    source_type: str,
    filename: str,
    camera_id: str | None,
    boom_id: str | None,
) -> DetectionAnalysisResponse:
    """Persist an image or RTSP frame analysis and save the annotated preview."""
    analysis_id = f"VIS-{uuid.uuid4().hex[:10].upper()}"
    now = _utc_now_iso()

    analyses_dir = settings.resolve_uploads_dir() / "analyses"
    analyses_dir.mkdir(parents=True, exist_ok=True)
    annotated_name = f"{analysis_id}.jpg"
    annotated_path = analyses_dir / annotated_name
    cv2.imwrite(str(annotated_path), result.annotated_frame)

    record = DetectionAnalysisRecord(
        id=analysis_id,
        source_type=source_type,
        camera_id=camera_id,
        boom_id=boom_id,
        filename=filename,
        image_width=result.width,
        image_height=result.height,
        model_status=result.model_status,
        tracker_mode=result.tracker_mode,
        detection_count=len(result.detections),
        detections_json=json.dumps([d.model_dump() for d in result.detections]),
        boom_fill_json=json.dumps(result.boom_fill_estimate.model_dump()),
        annotated_image_name=annotated_name,
        analyzed_at=now,
    )
    db.add(record)
    db.commit()

    cov_pct = result.boom_fill_estimate.estimated_surface_coverage_pct
    if cov_pct is not None and cov_pct >= settings.alert_boom_fill_threshold_pct:
        city_guess = "jaipur" if (boom_id or "").upper().startswith("J") else "mumbai"
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"boom_fill_cv:{boom_id or camera_id or analysis_id}",
            event_type="boom_fill_threshold",
            severity="CRITICAL" if cov_pct >= 90.0 else "HIGH",
            city=city_guess,
            asset_id=boom_id or camera_id,
            title=f"CV Boom Surface Coverage Exceeded — {boom_id or camera_id or 'Upload'}",
            measured_or_estimated_value=f"{cov_pct:.1f}% 2D ROI coverage (not kg mass)",
            data_provenance="AI ESTIMATE",
            source="Stage 3 OpenCV + YOLO ROI Estimator",
            explanation=f"Analysis {analysis_id} estimated {cov_pct:.1f}% surface coverage inside boom ROI.",
            recommended_action="Verify physical boom fill on site and schedule extraction if needed.",
            event_timestamp=now,
        )

    schema = _analysis_record_to_schema(record)
    schema.setup_instructions = result.setup_instructions
    return schema


def list_analyses(db: Session, limit: int = 12) -> list[DetectionAnalysisResponse]:
    """Return recent persisted vision analyses."""
    rows = db.scalars(
        select(DetectionAnalysisRecord)
        .order_by(DetectionAnalysisRecord.analyzed_at.desc())
        .limit(limit)
    ).all()
    return [_analysis_record_to_schema(r) for r in rows]


def create_cleanup_record(
    db: Session,
    engine: VisionEngine,
    settings: Settings,
    boom_id: str,
    city: str,
    notes: str,
    before_bytes: bytes,
    after_bytes: bytes,
    before_ext: str = ".jpg",
    after_ext: str = ".jpg",
) -> CleanupRecordView:
    """Validate, store, and persist a before-and-after cleanup image pair."""
    before_frame = engine.decode_image_bytes(before_bytes)
    after_frame = engine.decode_image_bytes(after_bytes)

    before_result = engine.analyze_frame(before_frame, boom_id=boom_id, use_bytetrack=False)
    after_result = engine.analyze_frame(after_frame, boom_id=boom_id, use_bytetrack=False)

    record_id = f"CLN-{uuid.uuid4().hex[:8].upper()}"
    cleanup_dir = settings.resolve_uploads_dir() / "cleanup"
    cleanup_dir.mkdir(parents=True, exist_ok=True)

    safe_before_ext = before_ext if before_ext in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    safe_after_ext = after_ext if after_ext in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    before_name = f"{record_id}_before{safe_before_ext}"
    after_name = f"{record_id}_after{safe_after_ext}"

    Path(cleanup_dir / before_name).write_bytes(before_bytes)
    Path(cleanup_dir / after_name).write_bytes(after_bytes)

    now = _utc_now_iso()
    record = CleanupRecord(
        id=record_id,
        boom_id=boom_id.strip(),
        city=city.strip().lower(),
        notes=notes.strip(),
        before_image_name=before_name,
        after_image_name=after_name,
        before_coverage_pct=before_result.boom_fill_estimate.estimated_surface_coverage_pct,
        after_coverage_pct=after_result.boom_fill_estimate.estimated_surface_coverage_pct,
        created_at=now,
    )
    db.add(record)
    db.commit()

    return _cleanup_record_to_view(record)


def _cleanup_record_to_view(record: CleanupRecord) -> CleanupRecordView:
    return CleanupRecordView(
        id=record.id,
        boom_id=record.boom_id,
        city=record.city,
        notes=record.notes,
        before_image_url=f"/api/v1/vision/uploads/cleanup/{record.before_image_name}",
        after_image_url=f"/api/v1/vision/uploads/cleanup/{record.after_image_name}",
        before_coverage_pct=record.before_coverage_pct,
        after_coverage_pct=record.after_coverage_pct,
        is_mass_estimate=False,
        calibration_note=BOOM_CALIBRATION_NOTE,
        created_at=record.created_at,
    )


def list_cleanup_records(db: Session, city: str | None = None) -> list[CleanupRecordView]:
    """List persisted before-and-after cleanup photographic records."""
    stmt = select(CleanupRecord).order_by(CleanupRecord.created_at.desc())
    if city:
        stmt = stmt.where(CleanupRecord.city == city.lower())
    rows = db.scalars(stmt).all()
    return [_cleanup_record_to_view(r) for r in rows]
