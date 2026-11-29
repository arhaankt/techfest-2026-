"""FastAPI routes for AI Vision detection, real-time RTSP streaming, camera CRUD, and cleanup logs."""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.vision.cv_engine import VisionEngine, redact_rtsp_secrets
from app.modules.vision.mobile_stream import MobileCameraManager
from app.modules.vision.models import CameraConfigRecord
from app.modules.vision.schemas import (
    CameraCreateOrUpdate,
    CameraProbeResponse,
    CameraUpdatePayload,
    CameraView,
    CleanupRecordView,
    DetectionAnalysisResponse,
    MobileCameraSessionView,
    MobileSessionCreatePayload,
    MobileSessionPairResponse,
    RecordedVideoAnalysisResponse,
    VisionSystemStatus,
    validate_normalized_roi,
)
from app.modules.vision.service import (
    create_cleanup_record,
    delete_camera,
    ensure_default_cameras,
    get_camera_view,
    get_vision_status,
    list_analyses,
    list_cameras,
    list_cleanup_records,
    parse_camera_roi,
    probe_camera,
    save_analysis,
    update_camera,
    upsert_camera,
)
from app.modules.vision.stream_manager import RtspStreamManager
from app.modules.vision.video_service import (
    analyze_recorded_mp4,
    export_recorded_video_csv,
    get_recorded_video_detail,
    list_recorded_videos,
)

router = APIRouter(prefix="/vision", tags=["vision"])


def _get_engine(settings: Settings = Depends(get_settings)) -> VisionEngine:
    return VisionEngine(settings)


def _get_stream_manager(request: Request) -> RtspStreamManager | None:
    return getattr(request.app.state, "stream_manager", None)


def _get_mobile_manager(request: Request) -> MobileCameraManager | None:
    return getattr(request.app.state, "mobile_manager", None)


@router.get("/status", response_model=VisionSystemStatus, summary="Vision runtime, hardware, and weight status")
def read_vision_status(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> VisionSystemStatus:
    """Report OpenCV, Ultralytics YOLO, ByteTrack readiness, hardware metrics, and camera counts."""
    return get_vision_status(
        db=db,
        engine=engine,
        settings=settings,
        stream_manager=_get_stream_manager(request),
    )


@router.post(
    "/detect",
    response_model=DetectionAnalysisResponse,
    summary="Upload an image for OpenCV + YOLO waste analysis and boom fill estimation",
)
async def detect_waste_in_image(
    file: UploadFile = File(...),
    camera_id: str | None = Form(default=None),
    boom_id: str | None = Form(default=None),
    use_bytetrack: bool = Form(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> DetectionAnalysisResponse:
    """Decode an uploaded image with OpenCV, run YOLO if weights exist, and estimate ROI fill."""
    raw_bytes = await file.read()
    if len(raw_bytes) > settings.field_max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded image exceeds max limit ({settings.field_max_upload_bytes // (1024 * 1024)} MB).",
        )
    try:
        frame = engine.decode_image_bytes(raw_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    roi_norm: list[float] | None = None
    cal_factor = 1.0
    max_width: int | None = None
    clean_cam = camera_id.strip() if camera_id else None
    if clean_cam:
        cam_row = db.get(CameraConfigRecord, clean_cam)
        if cam_row is not None:
            roi_norm = parse_camera_roi(cam_row.roi_json)
            cal_factor = cam_row.roi_calibration_factor
            max_width = cam_row.inference_width

    result = engine.analyze_frame(
        frame=frame,
        boom_id=boom_id.strip() if boom_id else None,
        use_bytetrack=use_bytetrack,
        persist_tracks=False,
        roi_normalized=roi_norm,
        calibration_factor=cal_factor,
        max_inference_width=max_width,
    )

    return save_analysis(
        db=db,
        settings=settings,
        result=result,
        source_type="image_upload",
        filename=file.filename or "upload.jpg",
        camera_id=clean_cam,
        boom_id=boom_id.strip() if boom_id else None,
    )


@router.get(
    "/analyses",
    response_model=list[DetectionAnalysisResponse],
    summary="List recent persisted vision detection analyses",
)
def read_recent_analyses(
    limit: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[DetectionAnalysisResponse]:
    return list_analyses(db=db, limit=limit)


@router.get("/cameras", response_model=list[CameraView], summary="List configurable CCTV cameras")
def read_cameras(
    request: Request,
    city: Literal["mumbai", "jaipur"] | None = Query(default=None),
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> list[CameraView]:
    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    return list_cameras(
        db=db,
        city=city,
        stream_manager=_get_stream_manager(request),
        detection_ready=detection_ready,
    )


@router.post("/cameras", response_model=CameraView, summary="Register or update a CCTV camera")
def create_or_update_camera(
    request: Request,
    payload: CameraCreateOrUpdate,
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraView:
    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    try:
        return upsert_camera(
            db=db,
            payload=payload,
            stream_manager=_get_stream_manager(request),
            detection_ready=detection_ready,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/cameras/{camera_id}", response_model=CameraView, summary="Update camera configuration")
def edit_camera(
    request: Request,
    camera_id: str,
    payload: CameraUpdatePayload,
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraView:
    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    try:
        updated = update_camera(
            db=db,
            camera_id=camera_id,
            payload=payload,
            stream_manager=_get_stream_manager(request),
            detection_ready=detection_ready,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    return updated


@router.delete("/cameras/{camera_id}", summary="Remove a CCTV camera and release any active stream")
def remove_camera(
    request: Request,
    camera_id: str,
    db: Session = Depends(get_db),
) -> dict[str, str | bool]:
    deleted = delete_camera(db=db, camera_id=camera_id, stream_manager=_get_stream_manager(request))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    return {"deleted": True, "camera_id": camera_id}


@router.post(
    "/cameras/{camera_id}/probe",
    response_model=CameraProbeResponse,
    summary="Probe RTSP camera stream from backend OpenCV",
)
def probe_camera_stream(
    camera_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraProbeResponse:
    result = probe_camera(db=db, engine=engine, camera_id=camera_id, settings=settings)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    return result


@router.post(
    "/cameras/{camera_id}/connect",
    response_model=CameraView,
    summary="Start live backend RTSP capture worker for a camera",
)
def connect_camera_stream(
    request: Request,
    camera_id: str,
    start_analysis: bool = Query(default=False),
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraView:
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    manager = _get_stream_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stream manager unavailable.")
    try:
        manager.connect_camera(record, start_analysis=start_analysis)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    view = get_camera_view(db, camera_id, stream_manager=manager, detection_ready=detection_ready)
    assert view is not None
    return view


@router.post(
    "/cameras/{camera_id}/disconnect",
    response_model=CameraView,
    summary="Stop RTSP capture worker and release backend VideoCapture resources",
)
def disconnect_camera_stream(
    request: Request,
    camera_id: str,
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraView:
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    manager = _get_stream_manager(request)
    if manager is not None:
        manager.disconnect_camera(camera_id)
    db.expire_all()
    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    view = get_camera_view(db, camera_id, stream_manager=manager, detection_ready=detection_ready)
    assert view is not None
    return view


@router.post(
    "/cameras/{camera_id}/analysis/{action}",
    response_model=CameraView,
    summary="Start or stop real-time YOLO/ByteTrack analysis on a connected camera stream",
)
def toggle_camera_analysis(
    request: Request,
    camera_id: str,
    action: Literal["start", "stop"],
    db: Session = Depends(get_db),
    engine: VisionEngine = Depends(_get_engine),
) -> CameraView:
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    manager = _get_stream_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stream manager unavailable.")
    try:
        manager.set_analysis(record, active=(action == "start"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    detection_ready = engine.weights_exist() and engine.ultralytics_installed()
    view = get_camera_view(db, camera_id, stream_manager=manager, detection_ready=detection_ready)
    assert view is not None
    return view


@router.get(
    "/cameras/{camera_id}/snapshot",
    summary="Fetch the latest verified live JPEG frame from an active RTSP camera stream",
)
def read_camera_live_snapshot(
    request: Request,
    camera_id: str,
) -> Response:
    manager = _get_stream_manager(request)
    worker = manager.get_worker(camera_id) if manager is not None else None
    if worker is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Camera stream not connected.")
    _, jpeg = worker.get_latest_jpeg()
    if jpeg is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Awaiting first verified camera frame.")
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@router.get(
    "/cameras/{camera_id}/stream",
    summary="Stream live backend-decoded RTSP camera frames via MJPEG",
)
async def stream_camera_mjpeg(
    request: Request,
    camera_id: str,
) -> StreamingResponse:
    manager = _get_stream_manager(request)
    worker = manager.get_worker(camera_id) if manager is not None else None
    if worker is None or not worker.stream_active:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera live stream is not active. Connect the RTSP camera first.",
        )

    async def _mjpeg_frames() -> AsyncIterator[bytes]:
        last_seq = -1
        while True:
            if await request.is_disconnected():
                break
            seq, jpeg, alive = await asyncio.to_thread(worker.wait_for_next_jpeg, last_seq, 2.0)
            if not alive:
                break
            if jpeg is not None and seq != last_seq:
                last_seq = seq
                header = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                )
                yield header + jpeg + b"\r\n"
            else:
                await asyncio.sleep(0.05)

    return StreamingResponse(
        _mjpeg_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@router.post(
    "/cameras/{camera_id}/analyze",
    response_model=DetectionAnalysisResponse,
    summary="Capture and analyze one RTSP frame on the backend with ByteTrack",
)
def analyze_camera_rtsp_frame(
    camera_id: str,
    use_bytetrack: bool = Query(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> DetectionAnalysisResponse:
    ensure_default_cameras(db)
    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    if not record.rtsp_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Camera RTSP URL is Not Configured.",
        )

    ok, detail, frame = engine.probe_rtsp_stream(record.rtsp_url)
    safe_detail = redact_rtsp_secrets(detail, record.rtsp_url)
    if not ok or frame is None:
        prev_status = record.last_status
        record.last_status = "Disconnected"
        record.realtime_state = "DISCONNECTED" if prev_status == "Connected" else "ERROR"
        record.last_error = safe_detail
        db.commit()
        if prev_status == "Connected":
            from app.modules.alerts.service import process_alert_candidate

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
                explanation=f"Previously connected camera {record.label} lost RTSP stream: {safe_detail}",
                recommended_action="Check camera power, NVR network link, and RTSP credentials.",
            )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=safe_detail)

    record.last_status = "Connected"
    record.realtime_state = "CONNECTED"
    record.last_error = None
    db.commit()

    result = engine.analyze_frame(
        frame=frame,
        boom_id=record.boom_id,
        use_bytetrack=use_bytetrack,
        persist_tracks=True,
        roi_normalized=parse_camera_roi(record.roi_json),
        calibration_factor=record.roi_calibration_factor,
        max_inference_width=record.inference_width,
    )
    return save_analysis(
        db=db,
        settings=settings,
        result=result,
        source_type="rtsp_frame",
        filename=f"{record.id}_rtsp_frame.jpg",
        camera_id=record.id,
        boom_id=record.boom_id,
    )


@router.get(
    "/cleanup-records",
    response_model=list[CleanupRecordView],
    summary="List before-and-after cleanup records",
)
def read_cleanup_records(
    city: Literal["mumbai", "jaipur"] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CleanupRecordView]:
    return list_cleanup_records(db=db, city=city)


@router.post(
    "/cleanup-records",
    response_model=CleanupRecordView,
    summary="Upload before-and-after cleanup photographic verification pair",
)
async def upload_cleanup_record(
    boom_id: str = Form(...),
    city: Literal["mumbai", "jaipur"] = Form("mumbai"),
    notes: str = Form(""),
    before_image: UploadFile = File(...),
    after_image: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> CleanupRecordView:
    before_bytes = await before_image.read()
    after_bytes = await after_image.read()
    if (
        len(before_bytes) > settings.field_max_upload_bytes
        or len(after_bytes) > settings.field_max_upload_bytes
    ):
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Cleanup image exceeds max limit ({settings.field_max_upload_bytes // (1024 * 1024)} MB).",
        )
    try:
        return create_cleanup_record(
            db=db,
            engine=engine,
            settings=settings,
            boom_id=boom_id,
            city=city,
            notes=notes,
            before_bytes=before_bytes,
            after_bytes=after_bytes,
            before_ext=Path(before_image.filename or "before.jpg").suffix.lower(),
            after_ext=Path(after_image.filename or "after.jpg").suffix.lower(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/uploads/{bucket}/{filename}", summary="Serve uploaded vision, cleanup, or MP4 video file")
def serve_vision_upload(
    bucket: Literal["analyses", "cleanup", "videos"],
    filename: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    target = settings.resolve_uploads_dir() / bucket / safe_name
    if not target.is_file():
        from app.core.media_storage import restore_file_from_cloud

        restore_file_from_cloud(
            settings,
            object_path=f"vision_uploads/{bucket}/{safe_name}",
            local_file_path=target,
        )
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
    media_type = "video/mp4" if bucket == "videos" else None
    return FileResponse(target, media_type=media_type)


# ==============================================================================
# PART A — RECORDED VIDEO ANALYSIS
# ==============================================================================


@router.post(
    "/videos/analyze",
    response_model=RecordedVideoAnalysisResponse,
    summary="Upload MP4 video, extract frames, run YOLO + ByteTrack, and compute ROI coverage",
)
async def upload_and_analyze_video(
    file: UploadFile = File(...),
    city: Literal["mumbai", "jaipur"] = Form("mumbai"),
    boom_id: str | None = Form(default=None),
    sample_fps: float = Form(default=1.0),
    roi_json: str | None = Form(default=None),
    calibration_factor: float = Form(default=1.0),
    use_bytetrack: bool = Form(default=True),
    emit_alert: bool = Form(default=False),
    clip_role: Literal["general", "before_cleanup", "after_cleanup"] = Form(default="general"),
    source_context: str | None = Form(default=None),
    recorded_date: str | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordedVideoAnalysisResponse:
    raw_bytes = await file.read()
    roi: list[float] | None = None
    if roi_json and roi_json.strip():
        try:
            roi = validate_normalized_roi(json.loads(roi_json))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid ROI coordinates: {exc}",
            ) from exc

    try:
        return await asyncio.to_thread(
            analyze_recorded_mp4,
            db=db,
            settings=settings,
            raw_bytes=raw_bytes,
            filename=file.filename or "upload.mp4",
            city=city,
            boom_id=boom_id,
            sample_fps=sample_fps,
            roi_normalized=roi,
            calibration_factor=calibration_factor,
            use_bytetrack=use_bytetrack,
            emit_alert=emit_alert,
            clip_role=clip_role,
            source_context=source_context,
            recorded_date=recorded_date,
        )
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/videos",
    response_model=list[RecordedVideoAnalysisResponse],
    summary="List persisted RECORDED VIDEO ANALYSIS runs",
)
def read_recorded_videos(
    city: Literal["mumbai", "jaipur"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[RecordedVideoAnalysisResponse]:
    return list_recorded_videos(db=db, city=city, limit=limit)


@router.get(
    "/videos/{video_id}",
    response_model=RecordedVideoAnalysisResponse,
    summary="Get complete frame-by-frame recorded MP4 analysis",
)
def read_recorded_video_detail(
    video_id: str,
    db: Session = Depends(get_db),
) -> RecordedVideoAnalysisResponse:
    item = get_recorded_video_detail(db=db, video_id=video_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recorded video analysis not found.")
    return item


@router.get(
    "/videos/{video_id}/report",
    summary="Download detection & ROI coverage report (CSV or JSON) for recorded video",
)
def download_recorded_video_report(
    video_id: str,
    report_format: Literal["csv", "json"] = Query(default="csv", alias="format"),
    db: Session = Depends(get_db),
) -> Response:
    item = get_recorded_video_detail(db=db, video_id=video_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recorded video analysis not found.")
    if report_format == "json":
        return Response(
            content=item.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{video_id}_report.json"'},
        )
    csv_text = export_recorded_video_csv(item)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{video_id}_report.csv"'},
    )


# ==============================================================================
# PART B — ANDROID MOBILE LIVE CAMERA (LIVE TEST CAMERA)
# ==============================================================================


@router.post(
    "/mobile-sessions",
    response_model=MobileSessionPairResponse,
    summary="Create an authenticated LIVE TEST CAMERA mobile streaming session",
)
def create_mobile_camera_session(
    request: Request,
    payload: MobileSessionCreatePayload,
    settings: Settings = Depends(get_settings),
) -> MobileSessionPairResponse:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    try:
        st = manager.create_session(
            city=payload.city,
            boom_id=payload.boom_id,
            label=payload.label,
            inference_fps=payload.inference_fps,
            inference_width=payload.inference_width,
            roi_normalized=payload.roi_box_normalized or [0.15, 0.35, 0.85, 0.85],
            calibration_factor=payload.calibration_factor,
            alert_coverage_threshold_pct=payload.alert_coverage_threshold_pct,
        )
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    prefix = settings.api_v1_prefix
    return MobileSessionPairResponse(
        session=manager.to_view(st),
        ingest_token=st.ingest_token,
        viewer_token=st.viewer_token,
        mobile_connect_path=f"/camera?session={st.session_id}&token={st.ingest_token}&city={st.city}&boom={st.boom_id or ''}",
        ingest_ws_path=f"{prefix}/vision/mobile-sessions/{st.session_id}/ws/ingest?token={st.ingest_token}",
        stream_path=f"{prefix}/vision/mobile-sessions/{st.session_id}/stream?token={st.viewer_token}",
        snapshot_path=f"{prefix}/vision/mobile-sessions/{st.session_id}/snapshot?token={st.viewer_token}",
    )


@router.get(
    "/mobile-sessions",
    response_model=list[MobileCameraSessionView],
    summary="List active/recent LIVE TEST CAMERA metadata (no tokens or feeds exposed)",
)
def read_mobile_camera_sessions(request: Request) -> list[MobileCameraSessionView]:
    manager = _get_mobile_manager(request)
    if manager is None:
        return []
    return manager.list_sessions()


@router.get(
    "/mobile-sessions/{session_id}",
    response_model=MobileCameraSessionView,
    summary="Read authenticated mobile session telemetry",
)
def read_mobile_camera_session_detail(
    request: Request,
    session_id: str,
    token: str | None = Query(default=None),
    x_mobile_token: str | None = Header(default=None),
) -> MobileCameraSessionView:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    tok = token or x_mobile_token
    if not tok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session token required.")
    view = manager.get_session_view(session_id, token=tok)
    if view is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid session ID or token.")
    return view


@router.post(
    "/mobile-sessions/{session_id}/stop",
    response_model=MobileCameraSessionView,
    summary="Stop mobile camera session and release server frame buffers",
)
def stop_mobile_camera_session(
    request: Request,
    session_id: str,
    token: str | None = Query(default=None),
    x_mobile_token: str | None = Header(default=None),
) -> MobileCameraSessionView:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    tok = token or x_mobile_token
    try:
        view = manager.stop_session(session_id, viewer_or_ingest_token=tok, allow_admin=False)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mobile camera session not found.")
    return view


@router.post(
    "/mobile-sessions/{session_id}/frame",
    response_model=MobileCameraSessionView,
    summary="Authenticated HTTP JPEG frame ingest fallback for mobile camera",
)
async def ingest_mobile_frame_http(
    request: Request,
    session_id: str,
    file: UploadFile = File(...),
    token: str | None = Query(default=None),
    x_mobile_ingest_token: str | None = Header(default=None),
) -> MobileCameraSessionView:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    tok = token or x_mobile_ingest_token or ""
    raw_bytes = await file.read()
    try:
        return await asyncio.to_thread(manager.process_incoming_frame, session_id, tok, raw_bytes)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/mobile-sessions/{session_id}/snapshot",
    summary="Fetch authenticated latest annotated frame from LIVE TEST CAMERA",
)
def read_mobile_camera_snapshot(
    request: Request,
    session_id: str,
    token: str | None = Query(default=None),
) -> Response:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    try:
        jpeg = manager.get_latest_jpeg(session_id, token or "")
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if jpeg is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Awaiting first mobile camera frame.")
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@router.get(
    "/mobile-sessions/{session_id}/stream",
    summary="Authenticated live MJPEG stream for LIVE TEST CAMERA",
)
async def stream_mobile_camera_mjpeg(
    request: Request,
    session_id: str,
    token: str | None = Query(default=None),
) -> StreamingResponse:
    manager = _get_mobile_manager(request)
    if manager is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mobile stream manager unavailable.")
    st = manager.authorize_viewer(session_id, token)
    if st is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing viewer token.")

    async def _frames() -> AsyncIterator[bytes]:
        last_seq = -1
        while True:
            if await request.is_disconnected():
                break
            try:
                seq, jpeg, alive = await asyncio.to_thread(
                    manager.wait_for_next_jpeg,
                    session_id,
                    token or "",
                    last_seq,
                    2.0,
                )
            except PermissionError:
                break
            if not alive:
                break
            if jpeg is not None and seq != last_seq:
                last_seq = seq
                header = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                )
                yield header + jpeg + b"\r\n"
            else:
                await asyncio.sleep(0.05)

    return StreamingResponse(
        _frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@router.websocket("/mobile-sessions/{session_id}/ws/ingest")
async def websocket_mobile_ingest(
    websocket: WebSocket,
    session_id: str,
    token: str | None = Query(default=None),
) -> None:
    manager: MobileCameraManager | None = getattr(websocket.app.state, "mobile_manager", None)
    if manager is None or manager.authorize_ingest(session_id, token) is None:
        await websocket.close(code=4403, reason="Unauthorized mobile camera token.")
        return

    await websocket.accept()
    explicit_stop = False
    try:
        while True:
            raw_bytes = await websocket.receive_bytes()
            if len(raw_bytes) == 0:
                continue
            try:
                view = await asyncio.to_thread(
                    manager.process_incoming_frame,
                    session_id,
                    token or "",
                    raw_bytes,
                )
                await websocket.send_json(
                    {
                        "ok": True,
                        "session_id": view.session_id,
                        "realtime_state": view.realtime_state,
                        "detection_label": view.detection_label,
                        "frames_received": view.frames_received,
                        "last_frame_at": view.last_frame_at,
                        "detection_count": view.latest_analysis.detection_count if view.latest_analysis else 0,
                        "boom_coverage_pct": (
                            view.latest_analysis.boom_fill_estimate.estimated_surface_coverage_pct
                            if view.latest_analysis
                            else None
                        ),
                    }
                )
            except ValueError as exc:
                await websocket.send_json({"ok": False, "error": str(exc)})
            except OverflowError as exc:
                await websocket.send_json({"ok": False, "error": str(exc)})
    except WebSocketDisconnect:
        st_check = manager.authorize_ingest(session_id, token)
        explicit_stop = st_check is not None and not st_check.stream_active
        if not explicit_stop:
            manager.mark_disconnected(session_id, "Mobile WebSocket frame stream interrupted.")

