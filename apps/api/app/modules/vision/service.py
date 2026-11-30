"""Persistence & orchestration service for Stage 3 & Stage 10 Vision, RTSP Streaming, and Hardware APIs."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.vision.cv_engine import (
    BOOM_CALIBRATION_NOTE,
    FrameAnalysisResult,
    VisionEngine,
    collect_hardware_capabilities,
    mask_rtsp_url,
    redact_rtsp_secrets,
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
    CategorySupportItem,
    CleanupRecordView,
    DetectedObject,
    DetectionAnalysisResponse,
    FeedTruthLabel,
    HardwareCapabilities,
    RealtimeCameraState,
    VisionSystemStatus,
)

if TYPE_CHECKING:
    from app.modules.vision.stream_manager import RtspStreamManager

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

_STAGE10_CAMERA_COLUMNS: list[tuple[str, str]] = [
    ("realtime_state", "VARCHAR(32) NOT NULL DEFAULT 'NOT CONFIGURED'"),
    ("last_frame_at", "VARCHAR(64)"),
    ("inference_fps", "FLOAT NOT NULL DEFAULT 1.0"),
    ("inference_width", "INTEGER NOT NULL DEFAULT 640"),
    ("roi_json", "TEXT NOT NULL DEFAULT '[0.15, 0.35, 0.85, 0.85]'"),
    ("roi_calibration_factor", "FLOAT NOT NULL DEFAULT 1.0"),
    ("alert_coverage_threshold_pct", "FLOAT NOT NULL DEFAULT 80.0"),
    ("waste_alert_enabled", "BOOLEAN NOT NULL DEFAULT 1"),
    ("is_test_stream", "BOOLEAN NOT NULL DEFAULT 0"),
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_camera_roi(raw_json: str | None) -> list[float]:
    try:
        vals = json.loads(raw_json or "[]")
        if isinstance(vals, list) and len(vals) == 4:
            x1, y1, x2, y2 = [float(v) for v in vals]
            if 0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0:
                return [x1, y1, x2, y2]
    except Exception:
        pass
    return [0.15, 0.35, 0.85, 0.85]


def ensure_vision_schema_columns(db: Session) -> None:
    """Safely upgrade existing Stage 3 SQLite vision_cameras tables with Stage 10 columns."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "sqlite":
        return
    cols = {
        row[1]
        for row in db.execute(text("PRAGMA table_info(vision_cameras)")).fetchall()
    }
    if not cols:
        return
    altered = False
    for col_name, col_ddl in _STAGE10_CAMERA_COLUMNS:
        if col_name not in cols:
            db.execute(text(f"ALTER TABLE vision_cameras ADD COLUMN {col_name} {col_ddl}"))
            altered = True
    if altered:
        db.commit()


def ensure_default_cameras(db: Session) -> None:
    """Seed empty camera slots (Not Configured, zero invented RTSP URLs) if none exist."""
    ensure_vision_schema_columns(db)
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
                realtime_state="NOT CONFIGURED",
                last_error=None,
                last_checked_at=None,
                last_frame_at=None,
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


def get_vision_status(
    db: Session,
    engine: VisionEngine,
    settings: Settings,
    stream_manager: "RtspStreamManager | None" = None,
) -> VisionSystemStatus:
    """Return runtime capability, hardware telemetry & camera connection summary."""
    ensure_default_cameras(db)
    cameras = db.scalars(select(CameraConfigRecord)).all()
    counts: dict[CameraConnectionStatus, int] = {
        "Connected": 0,
        "Disconnected": 0,
        "Not Configured": 0,
    }
    for cam in cameras:
        runtime = stream_manager.get_snapshot(cam.id) if stream_manager else None
        if not cam.rtsp_url:
            counts["Not Configured"] += 1
        elif runtime is not None and runtime.realtime_state == "CONNECTED":
            counts["Connected"] += 1
        elif cam.last_status == "Connected" and runtime is None:
            counts["Connected"] += 1
        else:
            counts["Disconnected"] += 1

    weights_ok = engine.weights_exist()
    ultralytics_ok = engine.ultralytics_installed()
    model_caps = engine.inspect_model_capabilities()
    model_status = (
        "runtime_unavailable"
        if not ultralytics_ok
        else ("ready" if (weights_ok and model_caps["model_load_verified"]) else "weights_missing")
    )

    active_streams = stream_manager.active_stream_count() if stream_manager else 0
    hw_raw = collect_hardware_capabilities(
        active_stream_count=active_streams,
        max_configured_streams=settings.vision_max_active_streams,
    )

    return VisionSystemStatus(
        opencv_available=True,
        opencv_version=cv2.__version__,
        ultralytics_available=ultralytics_ok,
        bytetrack_supported=engine.bytetrack_supported(),
        yolo_model_path=settings.yolo_model_path,
        weights_available=weights_ok,
        model_status=model_status,
        detection_label="READY" if model_status == "ready" else "DETECTION UNAVAILABLE",
        model_load_verified=bool(model_caps["model_load_verified"]),
        model_architecture=model_caps["model_architecture"],
        supported_classes=list(model_caps["supported_classes"]),
        supports_waste_detection=bool(model_caps["supports_waste_detection"]),
        plastic_support_note=str(model_caps["plastic_support_note"]),
        category_support=[CategorySupportItem(**item) for item in model_caps.get("category_support", [])],
        setup_instructions=engine.setup_instructions(),
        camera_counts=counts,
        hardware=HardwareCapabilities(**hw_raw),
    )


def _camera_to_view(
    cam: CameraConfigRecord,
    *,
    latest_by_camera: dict[str, DetectionAnalysisResponse],
    latest_by_boom: dict[str, DetectionAnalysisResponse],
    stream_manager: "RtspStreamManager | None" = None,
    detection_ready: bool = False,
) -> CameraView:
    rtsp_configured = bool(cam.rtsp_url)
    runtime = stream_manager.get_snapshot(cam.id) if stream_manager else None

    if not rtsp_configured:
        realtime_state: RealtimeCameraState = "NOT CONFIGURED"
        status: CameraConnectionStatus = "Not Configured"
    elif runtime is not None:
        realtime_state = runtime.realtime_state
        status = "Connected" if realtime_state == "CONNECTED" else "Disconnected"
    else:
        db_state = cam.realtime_state or ("CONNECTED" if cam.last_status == "Connected" else "DISCONNECTED")
        valid_states = {"NOT CONFIGURED", "CONNECTING", "CONNECTED", "RECONNECTING", "DISCONNECTED", "ERROR"}
        realtime_state = db_state if db_state in valid_states else "DISCONNECTED"  # type: ignore[assignment]
        status = "Connected" if realtime_state == "CONNECTED" else "Disconnected"

    feed_label: FeedTruthLabel
    if realtime_state == "CONNECTED":
        feed_label = "TEST STREAM" if cam.is_test_stream else "LIVE CAMERA"
    else:
        feed_label = "DISCONNECTED"

    latest = (
        (runtime.latest_analysis if runtime and runtime.latest_analysis is not None else None)
        or latest_by_camera.get(cam.id)
        or (latest_by_boom.get(cam.boom_id) if cam.boom_id else None)
    )

    stream_active = bool(runtime.stream_active) if runtime else False
    live_url = (
        f"/api/v1/vision/cameras/{cam.id}/stream"
        if (stream_active and realtime_state == "CONNECTED")
        else None
    )

    return CameraView(
        id=cam.id,
        label=cam.label,
        sector=cam.sector,
        city=cam.city,
        boom_id=cam.boom_id,
        rtsp_configured=rtsp_configured,
        rtsp_url_masked=mask_rtsp_url(cam.rtsp_url),
        enabled=cam.enabled,
        status=status,
        realtime_state=realtime_state,
        feed_label=feed_label,
        detection_label="READY" if detection_ready else "DETECTION UNAVAILABLE",
        last_error=runtime.last_error if runtime and runtime.last_error else cam.last_error,
        last_checked_at=cam.last_checked_at,
        last_frame_at=runtime.last_frame_at if runtime and runtime.last_frame_at else cam.last_frame_at,
        updated_at=cam.updated_at,
        stream_active=stream_active,
        analysis_active=bool(runtime.analysis_active) if runtime else False,
        reconnect_attempts=runtime.reconnect_attempts if runtime else 0,
        measured_stream_fps=runtime.measured_stream_fps if runtime else None,
        inference_fps=cam.inference_fps,
        inference_width=cam.inference_width,
        roi_box_normalized=parse_camera_roi(cam.roi_json),
        roi_calibration_factor=cam.roi_calibration_factor,
        alert_coverage_threshold_pct=cam.alert_coverage_threshold_pct,
        waste_alert_enabled=cam.waste_alert_enabled,
        is_test_stream=cam.is_test_stream,
        live_stream_url=live_url,
        latest_analysis=latest,
    )


def _load_latest_analyses_maps(
    db: Session,
) -> tuple[dict[str, DetectionAnalysisResponse], dict[str, DetectionAnalysisResponse]]:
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
    return latest_by_camera, latest_by_boom


def list_cameras(
    db: Session,
    city: str | None = None,
    stream_manager: "RtspStreamManager | None" = None,
    detection_ready: bool = False,
) -> list[CameraView]:
    """List registered CCTV cameras with their live stream telemetry and latest detection run."""
    ensure_default_cameras(db)
    stmt = select(CameraConfigRecord).order_by(CameraConfigRecord.id)
    if city:
        stmt = stmt.where(CameraConfigRecord.city == city)
    cameras = db.scalars(stmt).all()
    latest_by_camera, latest_by_boom = _load_latest_analyses_maps(db)

    return [
        _camera_to_view(
            cam,
            latest_by_camera=latest_by_camera,
            latest_by_boom=latest_by_boom,
            stream_manager=stream_manager,
            detection_ready=detection_ready,
        )
        for cam in cameras
    ]


def get_camera_view(
    db: Session,
    camera_id: str,
    *,
    stream_manager: "RtspStreamManager | None" = None,
    detection_ready: bool = False,
) -> CameraView | None:
    ensure_default_cameras(db)
    cam = db.get(CameraConfigRecord, camera_id)
    if cam is None:
        return None
    latest_by_camera, latest_by_boom = _load_latest_analyses_maps(db)
    return _camera_to_view(
        cam,
        latest_by_camera=latest_by_camera,
        latest_by_boom=latest_by_boom,
        stream_manager=stream_manager,
        detection_ready=detection_ready,
    )


def upsert_camera(
    db: Session,
    payload: CameraCreateOrUpdate,
    stream_manager: "RtspStreamManager | None" = None,
    detection_ready: bool = False,
) -> CameraView:
    """Create or replace a camera entry without auto-marking it connected."""
    ensure_default_cameras(db)
    cleaned_rtsp = validate_rtsp_url(payload.rtsp_url)
    now = _utc_now_iso()
    cam_id = payload.id.strip()

    if stream_manager is not None:
        stream_manager.disconnect_camera(cam_id)

    record = db.get(CameraConfigRecord, cam_id)
    status: CameraConnectionStatus = "Disconnected" if cleaned_rtsp else "Not Configured"
    rt_state: RealtimeCameraState = "DISCONNECTED" if cleaned_rtsp else "NOT CONFIGURED"
    roi_str = json.dumps(payload.roi_box_normalized or [0.15, 0.35, 0.85, 0.85])

    if record is None:
        record = CameraConfigRecord(
            id=cam_id,
            label=payload.label.strip(),
            sector=payload.sector.strip(),
            city=payload.city,
            boom_id=payload.boom_id.strip() if payload.boom_id else None,
            rtsp_url=cleaned_rtsp,
            enabled=payload.enabled,
            last_status=status,
            realtime_state=rt_state,
            last_error="Stream URL saved; connect or probe to verify live frames." if cleaned_rtsp else None,
            last_checked_at=None,
            last_frame_at=None,
            inference_fps=payload.inference_fps,
            inference_width=payload.inference_width,
            roi_json=roi_str,
            roi_calibration_factor=payload.roi_calibration_factor,
            alert_coverage_threshold_pct=payload.alert_coverage_threshold_pct,
            waste_alert_enabled=payload.waste_alert_enabled,
            is_test_stream=payload.is_test_stream,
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
        record.realtime_state = rt_state
        record.last_error = "Stream URL updated; connect or probe to verify live frames." if cleaned_rtsp else None
        record.inference_fps = payload.inference_fps
        record.inference_width = payload.inference_width
        record.roi_json = roi_str
        record.roi_calibration_factor = payload.roi_calibration_factor
        record.alert_coverage_threshold_pct = payload.alert_coverage_threshold_pct
        record.waste_alert_enabled = payload.waste_alert_enabled
        record.is_test_stream = payload.is_test_stream
        record.updated_at = now

    db.commit()
    return next(
        c
        for c in list_cameras(db, stream_manager=stream_manager, detection_ready=detection_ready)
        if c.id == record.id
    )


def update_camera(
    db: Session,
    camera_id: str,
    payload: CameraUpdatePayload,
    stream_manager: "RtspStreamManager | None" = None,
    detection_ready: bool = False,
) -> CameraView | None:
    """Partially update an existing camera record without pretending stream connection."""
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
    if payload.inference_fps is not None:
        record.inference_fps = payload.inference_fps
    if payload.inference_width is not None:
        record.inference_width = payload.inference_width
    if payload.roi_box_normalized is not None:
        record.roi_json = json.dumps(payload.roi_box_normalized)
    if payload.roi_calibration_factor is not None:
        record.roi_calibration_factor = payload.roi_calibration_factor
    if payload.alert_coverage_threshold_pct is not None:
        record.alert_coverage_threshold_pct = payload.alert_coverage_threshold_pct
    if payload.waste_alert_enabled is not None:
        record.waste_alert_enabled = payload.waste_alert_enabled
    if payload.is_test_stream is not None:
        record.is_test_stream = payload.is_test_stream

    if payload.rtsp_url is not None:
        cleaned = validate_rtsp_url(payload.rtsp_url)
        if stream_manager is not None:
            stream_manager.disconnect_camera(camera_id)
        record.rtsp_url = cleaned
        record.last_status = "Disconnected" if cleaned else "Not Configured"
        record.realtime_state = "DISCONNECTED" if cleaned else "NOT CONFIGURED"
        record.last_error = (
            "Stream URL updated; connect or probe to verify live frames." if cleaned else None
        )
    elif stream_manager is not None:
        stream_manager.refresh_worker_config(record)

    record.updated_at = _utc_now_iso()
    db.commit()
    return next(
        c
        for c in list_cameras(db, stream_manager=stream_manager, detection_ready=detection_ready)
        if c.id == record.id
    )


def delete_camera(
    db: Session,
    camera_id: str,
    stream_manager: "RtspStreamManager | None" = None,
) -> bool:
    """Stop any live stream worker cleanly and delete the camera entry."""
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        return False
    if stream_manager is not None:
        stream_manager.disconnect_camera(camera_id)
    db.delete(record)
    db.commit()
    return True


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
        record.realtime_state = "NOT CONFIGURED"
        record.last_error = None
        record.last_checked_at = now
        db.commit()
        return CameraProbeResponse(
            camera_id=record.id,
            status="Not Configured",
            realtime_state="NOT CONFIGURED",
            detail="No RTSP URL configured for this camera.",
            checked_at=now,
        )

    ok, detail, _ = engine.probe_rtsp_stream(record.rtsp_url)
    safe_detail = redact_rtsp_secrets(detail, record.rtsp_url)
    status: CameraConnectionStatus = "Connected" if ok else "Disconnected"
    rt_state: RealtimeCameraState = (
        "CONNECTED" if ok else ("DISCONNECTED" if previous_status == "Connected" else "ERROR")
    )
    record.last_status = status
    record.realtime_state = rt_state
    record.last_error = None if ok else safe_detail
    record.last_checked_at = now
    if ok:
        record.last_frame_at = now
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
            explanation=f"Previously connected camera {record.label} ({record.sector}) lost RTSP stream: {safe_detail}",
            recommended_action="Check camera power, NVR network link, and RTSP credentials.",
            event_timestamp=now,
        )

    return CameraProbeResponse(
        camera_id=record.id,
        status=status,
        realtime_state=rt_state,
        detail=safe_detail,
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
    from app.core.media_storage import backup_file_to_cloud

    backup_file_to_cloud(
        settings,
        object_path=f"vision_uploads/analyses/{annotated_name}",
        local_file_path=annotated_path,
        content_type="image/jpeg",
    )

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

    before_path = Path(cleanup_dir / before_name)
    after_path = Path(cleanup_dir / after_name)
    before_path.write_bytes(before_bytes)
    after_path.write_bytes(after_bytes)
    from app.core.media_storage import backup_file_to_cloud

    backup_file_to_cloud(
        settings,
        object_path=f"vision_uploads/cleanup/{before_name}",
        local_file_path=before_path,
    )
    backup_file_to_cloud(
        settings,
        object_path=f"vision_uploads/cleanup/{after_name}",
        local_file_path=after_path,
    )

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
