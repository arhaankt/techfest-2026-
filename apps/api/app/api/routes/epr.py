"""FastAPI routes for Stage 8 EPR Digital Ledger & Complete Waste Traceability."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.epr.ledger import verify_entire_ledger
from app.modules.epr.schemas import (
    CityId,
    EprBatchCorrectionPayload,
    EprBatchCreatePayload,
    EprBatchFromFieldPayload,
    EprBatchView,
    EprFacilityCreatePayload,
    EprFacilityView,
    EprLedgerOverviewResponse,
    EprLedgerVerificationResult,
    EprProcessingUpdatePayload,
    EprWeightCreatePayload,
    ExportScope,
    ProcessingStatus,
)
from app.modules.epr.service import (
    add_batch_weight,
    append_batch_correction,
    build_epr_overview,
    create_batch_from_field_submission,
    create_epr_batch,
    export_epr_csv,
    get_epr_batch_detail,
    list_epr_facilities,
    register_epr_facility,
    update_batch_processing,
)

router = APIRouter(prefix="/epr", tags=["epr"])


@router.get(
    "/overview",
    response_model=EprLedgerOverviewResponse,
    summary="Get EPR dashboard stats, filtered batches, and facilities",
)
def read_epr_overview(
    search: str | None = Query(default=None),
    city: CityId | None = Query(default=None),
    date_prefix: str | None = Query(default=None),
    material_category: str | None = Query(default=None),
    processing_status: ProcessingStatus | None = Query(default=None),
    measurement_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> EprLedgerOverviewResponse:
    return build_epr_overview(
        db,
        search=search,
        city=city,
        date_prefix=date_prefix,
        material_category=material_category,
        processing_status=processing_status,
        measurement_status=measurement_status,
    )


@router.post(
    "/batches",
    response_model=EprBatchView,
    summary="Create a unique EPR traceability batch",
)
def post_create_batch(
    payload: EprBatchCreatePayload,
    db: Session = Depends(get_db),
) -> EprBatchView:
    try:
        return create_epr_batch(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/batches/from-field/{submission_id}",
    response_model=EprBatchView,
    summary="Create an EPR batch from a worker-confirmed Field submission",
)
def post_batch_from_field(
    submission_id: str,
    payload: EprBatchFromFieldPayload,
    db: Session = Depends(get_db),
) -> EprBatchView:
    try:
        created = create_batch_from_field_submission(db, submission_id, payload)
    except FileExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field submission not found.",
        )
    return created


@router.get(
    "/batches/{batch_id}",
    response_model=EprBatchView,
    summary="Get complete EPR batch detail and SHA-256 ledger events",
)
def read_batch_detail(
    batch_id: str,
    db: Session = Depends(get_db),
) -> EprBatchView:
    item = get_epr_batch_detail(db, batch_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="EPR batch not found.")
    return item


@router.post(
    "/batches/{batch_id}/weight",
    response_model=EprBatchView,
    summary="Record an authorized manual weighbridge measurement",
)
def post_batch_weight(
    batch_id: str,
    payload: EprWeightCreatePayload,
    db: Session = Depends(get_db),
) -> EprBatchView:
    updated = add_batch_weight(db, batch_id, payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="EPR batch not found.")
    return updated


@router.post(
    "/batches/{batch_id}/processing",
    response_model=EprBatchView,
    summary="Advance batch processing status and destination confirmation",
)
def post_batch_processing(
    batch_id: str,
    payload: EprProcessingUpdatePayload,
    db: Session = Depends(get_db),
) -> EprBatchView:
    try:
        updated = update_batch_processing(db, batch_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="EPR batch not found.")
    return updated


@router.post(
    "/batches/{batch_id}/correct",
    response_model=EprBatchView,
    summary="Append a correction event to the SHA-256 audit ledger",
)
def post_batch_correction(
    batch_id: str,
    payload: EprBatchCorrectionPayload,
    db: Session = Depends(get_db),
) -> EprBatchView:
    try:
        updated = append_batch_correction(db, batch_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="EPR batch not found.")
    return updated


@router.get(
    "/ledger/verify",
    response_model=EprLedgerVerificationResult,
    summary="Verify entire SHA-256 hash-chained EPR ledger",
)
def get_verify_ledger(
    db: Session = Depends(get_db),
) -> EprLedgerVerificationResult:
    return verify_entire_ledger(db)


@router.get(
    "/facilities",
    response_model=list[EprFacilityView],
    summary="List configured processing facilities with verification status",
)
def read_facilities(
    city: CityId | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[EprFacilityView]:
    return list_epr_facilities(db, city=city)


@router.post(
    "/facilities",
    response_model=EprFacilityView,
    summary="Register a processing facility",
)
def post_facility(
    payload: EprFacilityCreatePayload,
    db: Session = Depends(get_db),
) -> EprFacilityView:
    return register_epr_facility(db, payload)


@router.get(
    "/export",
    summary="Export EPR batches or audit history as CSV",
)
def download_epr_csv(
    scope: ExportScope = Query(default="all_batches"),
    db: Session = Depends(get_db),
) -> Response:
    csv_text = export_epr_csv(db, scope)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="tideloop_epr_{scope}.csv"'
        },
    )
