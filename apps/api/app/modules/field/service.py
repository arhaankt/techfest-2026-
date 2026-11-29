"""Persistence & orchestration service for Stage 6 Field Operations submissions."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.field.gemini_vision import analyze_waste_with_gemini
from app.modules.field.models import FieldSubmissionRecord
from app.modules.field.routing_rules import evaluate_field_routing
from app.modules.field.schemas import (
    CityId,
    FieldOperationsStats,
    FieldRoutingRecommendation,
    FieldSubmissionView,
    GeminiWasteAnalysis,
    LocationSnapshot,
    LocationSource,
    WasteComposition,
    WorkerConfirmationPayload,
    WorkerConfirmedClassification,
)

ALLOWED_MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_uploaded_image(
    raw_bytes: bytes,
    content_type: str | None,
    settings: Settings,
) -> tuple[str, str]:
    """Verify upload size, content type, and OpenCV decodability."""
    if not raw_bytes:
        raise ValueError("Uploaded photograph is empty.")
    if len(raw_bytes) > settings.field_max_upload_bytes:
        max_mb = settings.field_max_upload_bytes / (1024 * 1024)
        raise OverflowError(f"Image exceeds maximum allowed size of {max_mb:.1f} MB.")

    mime = (content_type or "image/jpeg").lower().split(";")[0].strip()
    if mime not in ALLOWED_MIME_TO_EXT:
        raise ValueError("Unsupported image format. Upload JPEG, PNG, or WebP photographs.")

    buf = np.frombuffer(raw_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if decoded is None or decoded.size == 0:
        raise ValueError("Uploaded file could not be decoded as a valid image.")

    return mime, ALLOWED_MIME_TO_EXT[mime]


def validate_gps_inputs(
    gps_lat: float | None,
    gps_lng: float | None,
    gps_accuracy_m: float | None,
    location_source: LocationSource,
) -> tuple[float | None, float | None, float | None, LocationSource]:
    """Validate GPS bounds and provenance consistency."""
    if location_source == "UNAVAILABLE":
        return None, None, None, "UNAVAILABLE"

    if gps_lat is None or gps_lng is None:
        raise ValueError(
            f"Latitude and longitude are required when location_source is '{location_source}'."
        )
    if not (-90.0 <= gps_lat <= 90.0) or not (-180.0 <= gps_lng <= 180.0):
        raise ValueError("GPS latitude must be in [-90, 90] and longitude in [-180, 180].")
    if gps_accuracy_m is not None and gps_accuracy_m < 0.0:
        raise ValueError("GPS accuracy must be zero or positive (in metres).")

    return round(gps_lat, 6), round(gps_lng, 6), (
        round(gps_accuracy_m, 1) if gps_accuracy_m is not None else None
    ), location_source


def _record_to_view(
    record: FieldSubmissionRecord,
    duplicate_prevented: bool = False,
) -> FieldSubmissionView:
    ai_analysis = GeminiWasteAnalysis(**json.loads(record.ai_analysis_json))
    worker_cls = (
        WorkerConfirmedClassification(**json.loads(record.worker_classification_json))
        if record.worker_classification_json
        else None
    )
    routing = (
        FieldRoutingRecommendation(**json.loads(record.routing_recommendation_json))
        if record.routing_recommendation_json
        else FieldRoutingRecommendation(
            routing_status="cannot_confirm",
            fouling_review_required=False,
            cat3_specialist_required=False,
            reasons=["Routing evaluation pending."],
            auto_dispatched=False,
        )
    )

    return FieldSubmissionView(
        id=record.id,
        client_submission_token=record.client_submission_token,
        city=record.city,  # type: ignore[arg-type]
        boom_id=record.boom_id,
        worker_note=record.worker_note,
        image_url=f"/api/v1/field/uploads/{record.image_filename}",
        image_mime_type=record.image_mime_type,
        image_size_bytes=record.image_size_bytes,
        captured_at=record.captured_at,
        location=LocationSnapshot(
            latitude=record.gps_lat,
            longitude=record.gps_lng,
            accuracy_m=record.gps_accuracy_m,
            location_source=record.location_source,  # type: ignore[arg-type]
        ),
        ai_analysis=ai_analysis,
        worker_confirmed=record.worker_confirmed,
        worker_classification=worker_cls,
        routing_recommendation=routing,
        fouling_alert=record.fouling_alert,
        cat3_alert=record.cat3_alert,
        submission_status=record.submission_status,
        duplicate_submission_prevented=duplicate_prevented,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def create_field_submission(
    db: Session,
    settings: Settings,
    raw_bytes: bytes,
    content_type: str | None,
    city: CityId,
    boom_id: str | None,
    captured_at: str | None,
    gps_lat: float | None,
    gps_lng: float | None,
    gps_accuracy_m: float | None,
    location_source: LocationSource,
    worker_note: str,
    client_submission_token: str | None,
    run_ai: bool = True,
) -> FieldSubmissionView:
    """Persist photograph, prevent duplicate submissions, run Gemini Vision, and evaluate routing."""
    cleaned_token = client_submission_token.strip() if client_submission_token else None
    if cleaned_token:
        existing = db.scalar(
            select(FieldSubmissionRecord).where(
                FieldSubmissionRecord.client_submission_token == cleaned_token
            )
        )
        if existing is not None:
            return _record_to_view(existing, duplicate_prevented=True)

    mime, ext = validate_uploaded_image(raw_bytes, content_type, settings)
    lat, lng, acc, loc_src = validate_gps_inputs(
        gps_lat, gps_lng, gps_accuracy_m, location_source
    )

    sub_id = f"FLD-{uuid.uuid4().hex[:10].upper()}"
    now = _utc_now_iso()
    effective_captured = captured_at.strip() if (captured_at and captured_at.strip()) else now

    storage_dir = settings.resolve_field_uploads_dir()
    filename = f"{sub_id}{ext}"
    local_image_path = Path(storage_dir / filename)
    local_image_path.write_bytes(raw_bytes)
    from app.core.media_storage import backup_file_to_cloud

    backup_file_to_cloud(
        settings,
        object_path=f"field_uploads/{filename}",
        local_file_path=local_image_path,
        content_type=mime,
    )

    if run_ai:
        ai_analysis = analyze_waste_with_gemini(raw_bytes, mime, settings)
    else:
        ai_analysis = GeminiWasteAnalysis(
            status="pending",
            data_label="UNAVAILABLE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=None,
            error_detail="AI analysis deferred.",
        )

    routing = evaluate_field_routing(
        db=db,
        settings=settings,
        city=city,
        boom_id=boom_id.strip() if boom_id else None,
        gps_lat=lat,
        gps_lng=lng,
        composition=ai_analysis.estimated_composition,
    )

    sub_status = (
        "pending_confirmation"
        if ai_analysis.status == "completed"
        else "ai_unavailable_manual_review"
    )

    record = FieldSubmissionRecord(
        id=sub_id,
        client_submission_token=cleaned_token,
        city=city,
        boom_id=boom_id.strip() if boom_id else None,
        worker_note=worker_note.strip(),
        image_filename=filename,
        image_mime_type=mime,
        image_size_bytes=len(raw_bytes),
        captured_at=effective_captured,
        gps_lat=lat,
        gps_lng=lng,
        gps_accuracy_m=acc,
        location_source=loc_src,
        ai_provider=ai_analysis.provider,
        ai_model=ai_analysis.model,
        ai_status=ai_analysis.status,
        ai_analysis_json=ai_analysis.model_dump_json(),
        ai_error=ai_analysis.error_detail,
        worker_confirmed=False,
        worker_classification_json=None,
        confirmed_at=None,
        routing_recommendation_json=routing.model_dump_json(),
        fouling_alert=routing.fouling_review_required,
        cat3_alert=routing.cat3_specialist_required,
        submission_status=sub_status,
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.commit()
    _emit_ai_field_alerts(db, settings, record, ai_analysis)
    return _record_to_view(record)


def _emit_ai_field_alerts(
    db: Session,
    settings: Settings,
    record: FieldSubmissionRecord,
    ai_analysis: GeminiWasteAnalysis,
) -> None:
    """Trigger municipal alerts when Gemini AI estimates cross fouling or Cat III thresholds."""
    if ai_analysis.status != "completed" or ai_analysis.estimated_composition is None:
        return

    comp = ai_analysis.estimated_composition
    fouling = comp.mud_algae_fouling_pct
    cat3 = comp.cat_3_mlp_wrappers_pct

    if fouling > settings.field_fouling_review_threshold_pct:
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"field_fouling:{record.id}",
            event_type="field_fouling",
            severity="HIGH",
            city=record.city,
            asset_id=record.boom_id or record.id,
            title=f"High Mud/Algae Fouling Estimate — {record.id}",
            measured_or_estimated_value=f"{fouling:.1f}% fouling (threshold {settings.field_fouling_review_threshold_pct:.0f}%)",
            data_provenance="AI ESTIMATE",
            source=f"Stage 6 Gemini Vision ({ai_analysis.model or 'gemini'})",
            explanation=(
                f"Gemini AI visual estimate for field upload {record.id} reported {fouling:.1f}% mud/algae/organic fouling."
            ),
            recommended_action="Flag batch for additional pre-screening/washing before processing.",
            event_timestamp=ai_analysis.analyzed_at or record.created_at,
        )

    if cat3 > settings.field_cat3_specialist_threshold_pct:
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"field_cat3:{record.id}",
            event_type="field_cat3",
            severity="HIGH",
            city=record.city,
            asset_id=record.boom_id or record.id,
            title=f"High Cat III MLP Waste Estimate — {record.id}",
            measured_or_estimated_value=f"{cat3:.1f}% Cat III MLP (threshold {settings.field_cat3_specialist_threshold_pct:.0f}%)",
            data_provenance="AI ESTIMATE",
            source=f"Stage 6 Gemini Vision ({ai_analysis.model or 'gemini'})",
            explanation=(
                f"Gemini AI visual estimate for field upload {record.id} reported {cat3:.1f}% multi-layer plastic (MLP) wrappers."
            ),
            recommended_action="Route toward specialist handling (PWD bitumen / co-processing) after worker confirmation.",
            event_timestamp=ai_analysis.analyzed_at or record.created_at,
        )


def rerun_submission_ai_analysis(
    db: Session,
    settings: Settings,
    submission_id: str,
) -> FieldSubmissionView | None:
    """Re-run Gemini Vision analysis on an existing persisted submission."""
    record = db.get(FieldSubmissionRecord, submission_id)
    if record is None:
        return None

    image_path = settings.resolve_field_uploads_dir() / Path(record.image_filename).name
    if not image_path.is_file():
        raise FileNotFoundError("Stored field photograph is missing on disk.")

    raw_bytes = image_path.read_bytes()
    ai_analysis = analyze_waste_with_gemini(raw_bytes, record.image_mime_type, settings)

    active_comp = (
        WorkerConfirmedClassification(**json.loads(record.worker_classification_json)).composition
        if record.worker_classification_json
        else ai_analysis.estimated_composition
    )
    routing = evaluate_field_routing(
        db=db,
        settings=settings,
        city=record.city,  # type: ignore[arg-type]
        boom_id=record.boom_id,
        gps_lat=record.gps_lat,
        gps_lng=record.gps_lng,
        composition=active_comp,
    )

    now = _utc_now_iso()
    record.ai_provider = ai_analysis.provider
    record.ai_model = ai_analysis.model
    record.ai_status = ai_analysis.status
    record.ai_analysis_json = ai_analysis.model_dump_json()
    record.ai_error = ai_analysis.error_detail
    record.routing_recommendation_json = routing.model_dump_json()
    record.fouling_alert = routing.fouling_review_required
    record.cat3_alert = routing.cat3_specialist_required
    if not record.worker_confirmed:
        record.submission_status = (
            "pending_confirmation"
            if ai_analysis.status == "completed"
            else "ai_unavailable_manual_review"
        )
    record.updated_at = now
    db.commit()
    _emit_ai_field_alerts(db, settings, record, ai_analysis)
    return _record_to_view(record)


def confirm_field_submission(
    db: Session,
    settings: Settings,
    submission_id: str,
    payload: WorkerConfirmationPayload,
) -> FieldSubmissionView | None:
    """Confirm or correct waste composition as a field worker and recompute routing."""
    record = db.get(FieldSubmissionRecord, submission_id)
    if record is None:
        return None

    now = _utc_now_iso()
    composition = WasteComposition(
        cat_1_rigid_plastics_pct=round(payload.cat_1_rigid_plastics_pct, 1),
        cat_2_flexible_plastics_pct=round(payload.cat_2_flexible_plastics_pct, 1),
        cat_3_mlp_wrappers_pct=round(payload.cat_3_mlp_wrappers_pct, 1),
        mud_algae_fouling_pct=round(payload.mud_algae_fouling_pct, 1),
        other_unclassifiable_pct=round(payload.other_unclassifiable_pct, 1),
    )
    confirmed_cls = WorkerConfirmedClassification(
        composition=composition,
        correction_note=payload.correction_note.strip(),
        confirmed_at=now,
    )
    routing = evaluate_field_routing(
        db=db,
        settings=settings,
        city=record.city,  # type: ignore[arg-type]
        boom_id=record.boom_id,
        gps_lat=record.gps_lat,
        gps_lng=record.gps_lng,
        composition=composition,
    )

    record.worker_confirmed = True
    record.worker_classification_json = confirmed_cls.model_dump_json()
    record.confirmed_at = now
    record.routing_recommendation_json = routing.model_dump_json()
    record.fouling_alert = routing.fouling_review_required
    record.cat3_alert = routing.cat3_specialist_required
    record.submission_status = "confirmed"
    record.updated_at = now
    db.commit()

    if routing.recommended_destination_name or routing.fouling_review_required or routing.cat3_specialist_required:
        dest_desc = (
            f" -> {routing.recommended_destination_name}"
            if routing.recommended_destination_name
            else " (no destination confirmed)"
        )
        sev = "HIGH" if (routing.fouling_review_required or routing.cat3_specialist_required) else "INFO"
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"field_routing:{record.id}",
            event_type="field_routing",
            severity=sev,  # type: ignore[arg-type]
            city=record.city,
            asset_id=record.boom_id or record.id,
            title=f"Verified Field Routing Advisory — {record.id}",
            measured_or_estimated_value=f"{routing.dominant_category or 'Confirmed'}{dest_desc}",
            data_provenance="LIVE",
            source="Stage 6 Worker Confirmation + Stage 5 Routing",
            explanation=" ".join(routing.reasons),
            recommended_action="Review routing advisory and assign transport manually (no auto-dispatch).",
            event_timestamp=now,
        )

    return _record_to_view(record)


def list_field_submissions(
    db: Session,
    city: CityId | None = None,
    limit: int = 30,
) -> list[FieldSubmissionView]:
    stmt = select(FieldSubmissionRecord).order_by(FieldSubmissionRecord.created_at.desc())
    if city:
        stmt = stmt.where(FieldSubmissionRecord.city == city)
    rows = db.scalars(stmt.limit(limit)).all()
    return [_record_to_view(r) for r in rows]


def get_field_submission(db: Session, submission_id: str) -> FieldSubmissionView | None:
    record = db.get(FieldSubmissionRecord, submission_id)
    if record is None:
        return None
    return _record_to_view(record)


def get_field_operations_stats(
    db: Session,
    city: CityId | None = None,
) -> FieldOperationsStats:
    """Compute real Command Centre metrics strictly from persisted field submissions."""
    stmt = select(FieldSubmissionRecord).order_by(FieldSubmissionRecord.created_at.desc())
    if city:
        stmt = stmt.where(FieldSubmissionRecord.city == city)
    rows = db.scalars(stmt).all()

    return FieldOperationsStats(
        total_submissions=len(rows),
        pending_confirmations=sum(1 for r in rows if not r.worker_confirmed),
        ai_completed=sum(1 for r in rows if r.ai_status == "completed"),
        ai_unavailable_or_failed=sum(
            1 for r in rows if r.ai_status in {"unavailable", "failed", "unclear_image"}
        ),
        location_enabled=sum(
            1 for r in rows if r.gps_lat is not None and r.gps_lng is not None
        ),
        fouling_alerts=sum(1 for r in rows if r.fouling_alert),
        cat3_alerts=sum(1 for r in rows if r.cat3_alert),
        recent_submissions=[_record_to_view(r) for r in rows[:20]],
    )
