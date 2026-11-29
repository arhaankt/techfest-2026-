"""FastAPI routes for Stage 6 Field Operations PWA & Central Integration."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.field.schemas import (
    CityId,
    FieldOperationsStats,
    FieldSubmissionView,
    LocationSource,
    WorkerConfirmationPayload,
)
from app.modules.field.service import (
    confirm_field_submission,
    create_field_submission,
    get_field_operations_stats,
    get_field_submission,
    list_field_submissions,
    rerun_submission_ai_analysis,
)

router = APIRouter(prefix="/field", tags=["field"])


@router.post(
    "/submissions",
    response_model=FieldSubmissionView,
    summary="Submit mobile field waste photograph, GPS, and trigger Gemini Vision analysis",
)
async def submit_field_report(
    image: UploadFile = File(...),
    city: CityId = Form(default="mumbai"),
    boom_id: str | None = Form(default=None),
    captured_at: str | None = Form(default=None),
    gps_lat: float | None = Form(default=None),
    gps_lng: float | None = Form(default=None),
    gps_accuracy_m: float | None = Form(default=None),
    location_source: LocationSource = Form(default="UNAVAILABLE"),
    worker_note: str = Form(default=""),
    client_submission_token: str | None = Form(default=None),
    run_ai: bool = Form(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FieldSubmissionView:
    raw_bytes = await image.read()
    try:
        return create_field_submission(
            db=db,
            settings=settings,
            raw_bytes=raw_bytes,
            content_type=image.content_type,
            city=city,
            boom_id=boom_id,
            captured_at=captured_at,
            gps_lat=gps_lat,
            gps_lng=gps_lng,
            gps_accuracy_m=gps_accuracy_m,
            location_source=location_source,
            worker_note=worker_note,
            client_submission_token=client_submission_token,
            run_ai=run_ai,
        )
    except OverflowError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/submissions/{submission_id}/analyze",
    response_model=FieldSubmissionView,
    summary="Run or retry Gemini Vision AI analysis for an uploaded field submission",
)
def analyze_field_submission(
    submission_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FieldSubmissionView:
    try:
        updated = rerun_submission_ai_analysis(
            db=db,
            settings=settings,
            submission_id=submission_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field submission not found.")
    return updated


@router.post(
    "/submissions/{submission_id}/confirm",
    response_model=FieldSubmissionView,
    summary="Confirm or correct AI waste classification as field worker",
)
def confirm_submission(
    submission_id: str,
    payload: WorkerConfirmationPayload,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FieldSubmissionView:
    updated = confirm_field_submission(
        db=db,
        settings=settings,
        submission_id=submission_id,
        payload=payload,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field submission not found.")
    return updated


@router.get(
    "/submissions",
    response_model=list[FieldSubmissionView],
    summary="Retrieve field submission history",
)
def read_field_submissions(
    city: CityId | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[FieldSubmissionView]:
    return list_field_submissions(db=db, city=city, limit=limit)


@router.get(
    "/submissions/{submission_id}",
    response_model=FieldSubmissionView,
    summary="Retrieve single field submission detail",
)
def read_single_field_submission(
    submission_id: str,
    db: Session = Depends(get_db),
) -> FieldSubmissionView:
    item = get_field_submission(db=db, submission_id=submission_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field submission not found.")
    return item


@router.get(
    "/stats",
    response_model=FieldOperationsStats,
    summary="Retrieve desktop Field Operations dashboard metrics",
)
def read_field_stats(
    city: CityId | None = Query(default=None),
    db: Session = Depends(get_db),
) -> FieldOperationsStats:
    return get_field_operations_stats(db=db, city=city)


@router.get(
    "/uploads/{filename}",
    summary="Serve persisted field submission photograph",
)
def serve_field_upload(
    filename: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    target = settings.resolve_field_uploads_dir() / safe_name
    if not target.is_file():
        from app.core.media_storage import restore_file_from_cloud

        restore_file_from_cloud(
            settings,
            object_path=f"field_uploads/{safe_name}",
            local_file_path=target,
        )
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field image not found.")
    return FileResponse(target)
