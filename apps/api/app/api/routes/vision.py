"""FastAPI routes for AI Vision detection, CCTV RTSP management, and cleanup logs."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.vision.cv_engine import VisionEngine
from app.modules.vision.schemas import (
    CameraCreateOrUpdate,
    CameraProbeResponse,
    CameraUpdatePayload,
    CameraView,
    CleanupRecordView,
    DetectionAnalysisResponse,
    VisionSystemStatus,
)
from app.modules.vision.service import (
    create_cleanup_record,
    list_analyses,
    list_cameras,
    list_cleanup_records,
    probe_camera,
    save_analysis,
    update_camera,
    upsert_camera,
    get_vision_status,
)

router = APIRouter(prefix="/vision", tags=["vision"])


def _get_engine(settings: Settings = Depends(get_settings)) -> VisionEngine:
    return VisionEngine(settings)


@router.get("/status", response_model=VisionSystemStatus, summary="Vision runtime and weight status")
def read_vision_status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: VisionEngine = Depends(_get_engine),
) -> VisionSystemStatus:
    """Report OpenCV, Ultralytics YOLO, ByteTrack readiness, and camera status counts."""
    return get_vision_status(db=db, engine=engine, settings=settings)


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

    result = engine.analyze_frame(
        frame=frame,
        boom_id=boom_id.strip() if boom_id else None,
        use_bytetrack=use_bytetrack,
        persist_tracks=False,
    )

    return save_analysis(
        db=db,
        settings=settings,
        result=result,
        source_type="image_upload",
        filename=file.filename or "upload.jpg",
        camera_id=camera_id.strip() if camera_id else None,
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
    city: Literal["mumbai", "jaipur"] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CameraView]:
    return list_cameras(db=db, city=city)


@router.post("/cameras", response_model=CameraView, summary="Register or update a CCTV camera")
def create_or_update_camera(
    payload: CameraCreateOrUpdate,
    db: Session = Depends(get_db),
) -> CameraView:
    try:
        return upsert_camera(db=db, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/cameras/{camera_id}", response_model=CameraView, summary="Update camera configuration")
def edit_camera(
    camera_id: str,
    payload: CameraUpdatePayload,
    db: Session = Depends(get_db),
) -> CameraView:
    try:
        updated = update_camera(db=db, camera_id=camera_id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    return updated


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
    from app.modules.vision.models import CameraConfigRecord

    record = db.get(CameraConfigRecord, camera_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    if not record.rtsp_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Camera RTSP URL is Not Configured.",
        )

    ok, detail, frame = engine.probe_rtsp_stream(record.rtsp_url)
    if not ok or frame is None:
        prev_status = record.last_status
        record.last_status = "Disconnected"
        record.last_error = detail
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
                explanation=f"Previously connected camera {record.label} lost RTSP stream: {detail}",
                recommended_action="Check camera power, NVR network link, and RTSP credentials.",
            )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)

    record.last_status = "Connected"
    record.last_error = None
    db.commit()

    result = engine.analyze_frame(
        frame=frame,
        boom_id=record.boom_id,
        use_bytetrack=use_bytetrack,
        persist_tracks=True,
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


@router.get("/uploads/{bucket}/{filename}", summary="Serve uploaded vision or cleanup image")
def serve_vision_upload(
    bucket: Literal["analyses", "cleanup"],
    filename: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    target = settings.resolve_uploads_dir() / bucket / safe_name
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    return FileResponse(target)
