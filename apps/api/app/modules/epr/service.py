"""EPR waste batch traceability, weighbridge, processing journey, and CSV export service."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.epr.ledger import (
    append_ledger_event,
    list_ledger_events_for_batch,
    verify_entire_ledger,
)
from app.modules.epr.models import EprBatchRecord, EprLedgerEventRecord, EprWeightRecord
from app.modules.epr.schemas import (
    CityId,
    EprAiEstimateSnapshot,
    EprBatchCorrectionPayload,
    EprBatchCreatePayload,
    EprBatchFromFieldPayload,
    EprBatchView,
    EprDashboardStats,
    EprFacilityCreatePayload,
    EprFacilityView,
    EprLedgerOverviewResponse,
    EprMaterialClassification,
    EprProcessingUpdatePayload,
    EprWeightCreatePayload,
    EprWeightRecordView,
    ExportScope,
    ProcessingStatus,
)
from app.modules.field.models import FieldSubmissionRecord
from app.modules.field.schemas import GeminiWasteAnalysis, WorkerConfirmedClassification
from app.modules.gis.models import GisDestinationRecord
from app.modules.gis.service import ensure_default_gis_data

PROCESSING_ORDER: dict[str, int] = {
    "COLLECTED": 0,
    "WEIGHED": 1,
    "CLASSIFIED": 2,
    "ROUTED": 3,
    "RECEIVED": 4,
    "PROCESSED": 5,
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _generate_batch_id(city: CityId) -> str:
    prefix = "MUM" if city == "mumbai" else "JAI"
    date_part = _utc_now().strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"EPR-{prefix}-{date_part}-{suffix}"


def _resolve_destination(
    db: Session,
    destination_id: str | None,
) -> tuple[str | None, str | None, bool]:
    """Resolve destination from configured GIS facility registry; mark demo ones UNVERIFIED."""
    if not destination_id:
        return None, None, False
    ensure_default_gis_data(db)
    dest = db.get(GisDestinationRecord, destination_id)
    if dest is None:
        raise ValueError(f"Destination facility '{destination_id}' does not exist in configured registry.")
    return dest.id, dest.name, (not dest.is_demonstration)


def _batch_to_view(
    db: Session,
    record: EprBatchRecord,
    duplicate_prevented: bool = False,
) -> EprBatchView:
    weight_rows = db.scalars(
        select(EprWeightRecord)
        .where(EprWeightRecord.batch_id == record.id)
        .order_by(EprWeightRecord.created_at.asc())
    ).all()
    ledger_events = list_ledger_events_for_batch(db, record.id)

    ai_est = (
        EprAiEstimateSnapshot(**json.loads(record.ai_estimates_json))
        if record.ai_estimates_json
        else None
    )
    mat_cls = EprMaterialClassification(**json.loads(record.material_categories_json))
    ev_docs = json.loads(record.evidence_documents_json or "[]")

    if record.destination_id is None and record.destination_name is None:
        fac_status = "UNASSIGNED"
    elif record.facility_verified:
        fac_status = "VERIFIED"
    else:
        fac_status = "UNVERIFIED"

    return EprBatchView(
        id=record.id,
        city=record.city,  # type: ignore[arg-type]
        collection_timestamp=record.collection_timestamp,
        collection_location=record.collection_location,
        gps_lat=record.gps_lat,
        gps_lng=record.gps_lng,
        location_source=record.location_source,
        collection_source=record.collection_source,
        field_submission_id=record.field_submission_id,
        boom_id=record.boom_id,
        ai_estimates=ai_est,
        material_categories=mat_cls,
        contamination_notes=record.contamination_notes,
        measured_weight_kg=record.measured_weight_kg,
        measurement_status="WEIGHED" if record.measured_weight_kg is not None else "NOT WEIGHED",
        weight_measurement_method=record.weight_measurement_method,
        weight_measured_at=record.weight_measured_at,
        weight_operator=record.weight_operator,
        weight_evidence_ref=record.weight_evidence_ref,
        destination_id=record.destination_id,
        destination_name=record.destination_name,
        facility_verification_status=fac_status,  # type: ignore[arg-type]
        processing_status=record.processing_status,  # type: ignore[arg-type]
        dispatch_timestamp=record.dispatch_timestamp,
        receipt_confirmed_at=record.receipt_confirmed_at,
        processed_weight_kg=record.processed_weight_kg,
        processing_notes=record.processing_notes,
        evidence_documents=ev_docs,
        is_demonstration=record.is_demonstration,
        notes=record.notes,
        duplicate_prevented=duplicate_prevented,
        created_at=record.created_at,
        updated_at=record.updated_at,
        weight_records=[
            EprWeightRecordView(
                id=w.id,
                batch_id=w.batch_id,
                weight_kg=w.weight_kg,
                measurement_method=w.measurement_method,
                measured_at=w.measured_at,
                operator_confirmation=w.operator_confirmation,
                evidence_attachment=w.evidence_attachment,
                is_correction=w.is_correction,
                created_at=w.created_at,
            )
            for w in weight_rows
        ],
        ledger_events=ledger_events,
    )


def _attach_weight_record(
    db: Session,
    record: EprBatchRecord,
    payload: EprWeightCreatePayload,
    *,
    is_correction: bool,
    actor: str | None,
) -> EprWeightRecord:
    now_iso = _utc_now_iso()
    measured_at = (
        payload.measured_at.strip()
        if (payload.measured_at and payload.measured_at.strip())
        else now_iso
    )
    op = (
        payload.operator_confirmation.strip()
        if (payload.operator_confirmation and payload.operator_confirmation.strip())
        else (actor.strip() if (actor and actor.strip()) else None)
    )
    weight_row = EprWeightRecord(
        id=f"WGT-{uuid.uuid4().hex[:8].upper()}",
        batch_id=record.id,
        weight_kg=round(float(payload.weight_kg), 2),
        measurement_method=payload.measurement_method.strip(),
        measured_at=measured_at,
        operator_confirmation=op,
        evidence_attachment=payload.evidence_attachment.strip()
        if payload.evidence_attachment
        else None,
        is_correction=is_correction,
        created_at=now_iso,
    )
    db.add(weight_row)

    record.measured_weight_kg = weight_row.weight_kg
    record.weight_measurement_method = weight_row.measurement_method
    record.weight_measured_at = weight_row.measured_at
    record.weight_operator = op
    record.weight_evidence_ref = weight_row.evidence_attachment
    if PROCESSING_ORDER.get(record.processing_status, 0) < PROCESSING_ORDER["WEIGHED"]:
        record.processing_status = "WEIGHED"
    record.updated_at = now_iso

    append_ledger_event(
        db,
        batch_id=record.id,
        event_type="CORRECTION_RECORDED" if is_correction else "WEIGHT_RECORDED",
        actor=op,
        payload={
            "weight_id": weight_row.id,
            "weight_kg": weight_row.weight_kg,
            "measurement_method": weight_row.measurement_method,
            "measured_at": weight_row.measured_at,
            "is_correction": is_correction,
        },
    )
    return weight_row


def create_epr_batch(db: Session, payload: EprBatchCreatePayload) -> EprBatchView:
    """Create a unique EPR traceability batch record and append genesis ledger event."""
    cleaned_token = payload.client_batch_token.strip() if payload.client_batch_token else None
    if cleaned_token:
        existing = db.scalar(
            select(EprBatchRecord).where(EprBatchRecord.client_batch_token == cleaned_token)
        )
        if existing is not None:
            return _batch_to_view(db, existing, duplicate_prevented=True)

    if payload.location_source != "UNAVAILABLE" and (
        payload.gps_lat is None or payload.gps_lng is None
    ):
        raise ValueError("Latitude and longitude are required unless location_source is UNAVAILABLE.")

    dest_id, dest_name, dest_verified = _resolve_destination(db, payload.destination_id)
    now_iso = _utc_now_iso()
    col_ts = (
        payload.collection_timestamp.strip()
        if (payload.collection_timestamp and payload.collection_timestamp.strip())
        else now_iso
    )
    batch_id = _generate_batch_id(payload.city)

    initial_status: ProcessingStatus = "ROUTED" if dest_id else "CLASSIFIED"

    record = EprBatchRecord(
        id=batch_id,
        client_batch_token=cleaned_token,
        city=payload.city,
        collection_timestamp=col_ts,
        collection_location=payload.collection_location.strip(),
        gps_lat=round(payload.gps_lat, 6) if payload.gps_lat is not None else None,
        gps_lng=round(payload.gps_lng, 6) if payload.gps_lng is not None else None,
        location_source=payload.location_source,
        collection_source=payload.collection_source,
        field_submission_id=None,
        boom_id=payload.boom_id.strip() if payload.boom_id else None,
        ai_estimates_json=None,
        material_categories_json=payload.material_categories.model_dump_json(),
        contamination_notes=payload.contamination_notes.strip(),
        measured_weight_kg=None,
        destination_id=dest_id,
        destination_name=dest_name,
        facility_verified=dest_verified,
        processing_status=initial_status,
        is_demonstration=payload.is_demonstration,
        notes=payload.notes.strip(),
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(record)

    append_ledger_event(
        db,
        batch_id=batch_id,
        event_type="BATCH_CREATED",
        actor=payload.actor,
        payload={
            "city": payload.city,
            "collection_location": record.collection_location,
            "collection_source": payload.collection_source,
            "location_source": payload.location_source,
            "material_categories": payload.material_categories.model_dump(),
            "destination_id": dest_id,
            "facility_verified": dest_verified,
            "is_demonstration": payload.is_demonstration,
        },
    )

    if payload.initial_weight is not None:
        _attach_weight_record(
            db,
            record,
            payload.initial_weight,
            is_correction=False,
            actor=payload.actor,
        )
        # Keep ROUTED status if destination was already assigned
        if dest_id:
            record.processing_status = "ROUTED"

    db.commit()
    return _batch_to_view(db, record)


def create_batch_from_field_submission(
    db: Session,
    submission_id: str,
    payload: EprBatchFromFieldPayload,
) -> EprBatchView | None:
    """Create a traceability batch from a worker-confirmed Stage 6 field submission."""
    sub = db.get(FieldSubmissionRecord, submission_id)
    if sub is None:
        return None

    if not sub.worker_confirmed or not sub.worker_classification_json:
        raise ValueError(
            "Field submission must be reviewed and confirmed by a worker before creating a waste batch."
        )

    existing = db.scalar(
        select(EprBatchRecord).where(EprBatchRecord.field_submission_id == submission_id)
    )
    if existing is not None:
        raise FileExistsError(f"Batch '{existing.id}' already exists for field submission '{submission_id}'.")

    confirmed = WorkerConfirmedClassification(**json.loads(sub.worker_classification_json))
    mat_cls = EprMaterialClassification(
        cat_1_rigid_pct=confirmed.composition.cat_1_rigid_plastics_pct,
        cat_2_flexible_pct=confirmed.composition.cat_2_flexible_plastics_pct,
        cat_3_multilayer_pct=confirmed.composition.cat_3_mlp_wrappers_pct,
        contaminated_pct=confirmed.composition.mud_algae_fouling_pct,
        other_unclassified_pct=confirmed.composition.other_unclassifiable_pct,
        classification_provenance="MANUALLY CONFIRMED",
    )

    ai_snapshot_json: str | None = None
    ai_raw = GeminiWasteAnalysis(**json.loads(sub.ai_analysis_json))
    if ai_raw.status == "completed" and ai_raw.estimated_composition is not None:
        ai_snap = EprAiEstimateSnapshot(
            model=ai_raw.model,
            analyzed_at=ai_raw.analyzed_at,
            cat_1_rigid_pct=ai_raw.estimated_composition.cat_1_rigid_plastics_pct,
            cat_2_flexible_pct=ai_raw.estimated_composition.cat_2_flexible_plastics_pct,
            cat_3_multilayer_pct=ai_raw.estimated_composition.cat_3_mlp_wrappers_pct,
            fouling_pct=ai_raw.estimated_composition.mud_algae_fouling_pct,
            other_pct=ai_raw.estimated_composition.other_unclassifiable_pct,
        )
        ai_snapshot_json = ai_snap.model_dump_json()

    dest_id, dest_name, dest_verified = _resolve_destination(db, payload.destination_id)
    now_iso = _utc_now_iso()
    batch_id = _generate_batch_id(sub.city)  # type: ignore[arg-type]
    loc_label = (
        payload.collection_location.strip()
        if (payload.collection_location and payload.collection_location.strip())
        else f"{sub.city.title()} Field Capture ({sub.boom_id or sub.id})"
    )

    record = EprBatchRecord(
        id=batch_id,
        client_batch_token=f"field:{submission_id}",
        city=sub.city,
        collection_timestamp=sub.captured_at,
        collection_location=loc_label,
        gps_lat=sub.gps_lat,
        gps_lng=sub.gps_lng,
        location_source=sub.location_source,
        collection_source="field_submission",
        field_submission_id=sub.id,
        boom_id=sub.boom_id,
        ai_estimates_json=ai_snapshot_json,
        material_categories_json=mat_cls.model_dump_json(),
        contamination_notes=confirmed.correction_note or sub.worker_note,
        measured_weight_kg=None,
        destination_id=dest_id,
        destination_name=dest_name,
        facility_verified=dest_verified,
        processing_status="ROUTED" if dest_id else "CLASSIFIED",
        is_demonstration=False,
        notes=payload.notes.strip() or sub.worker_note,
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(record)

    append_ledger_event(
        db,
        batch_id=batch_id,
        event_type="BATCH_CREATED",
        actor=payload.actor,
        payload={
            "field_submission_id": sub.id,
            "city": sub.city,
            "gps_lat": sub.gps_lat,
            "gps_lng": sub.gps_lng,
            "location_source": sub.location_source,
            "material_categories": mat_cls.model_dump(),
            "ai_estimates_present": ai_snapshot_json is not None,
            "destination_id": dest_id,
            "facility_verified": dest_verified,
        },
    )

    if payload.initial_weight is not None:
        _attach_weight_record(
            db,
            record,
            payload.initial_weight,
            is_correction=False,
            actor=payload.actor,
        )
        if dest_id:
            record.processing_status = "ROUTED"

    db.commit()
    return _batch_to_view(db, record)


def add_batch_weight(
    db: Session,
    batch_id: str,
    payload: EprWeightCreatePayload,
) -> EprBatchView | None:
    """Record an authorized manual weighbridge measurement on an existing batch."""
    record = db.get(EprBatchRecord, batch_id)
    if record is None:
        return None
    is_corr = record.measured_weight_kg is not None
    _attach_weight_record(
        db,
        record,
        payload,
        is_correction=is_corr,
        actor=payload.operator_confirmation,
    )
    db.commit()
    return _batch_to_view(db, record)


def update_batch_processing(
    db: Session,
    batch_id: str,
    payload: EprProcessingUpdatePayload,
) -> EprBatchView | None:
    """Advance batch destination and processing journey with explicit confirmation checks."""
    record = db.get(EprBatchRecord, batch_id)
    if record is None:
        return None

    now_iso = _utc_now_iso()
    if payload.destination_id is not None:
        dest_id, dest_name, dest_verified = _resolve_destination(db, payload.destination_id)
        record.destination_id = dest_id
        record.destination_name = dest_name
        record.facility_verified = dest_verified

    target_status = payload.processing_status
    if target_status in {"ROUTED", "RECEIVED", "PROCESSED"} and not record.destination_id:
        raise ValueError(f"Cannot set status to '{target_status}' without a destination facility.")
    if target_status == "RECEIVED" and not payload.receipt_confirmed_at:
        raise ValueError("Receipt confirmation timestamp is required before marking batch RECEIVED.")
    if target_status == "PROCESSED" and payload.processed_weight_kg is None:
        raise ValueError("Actual processed_weight_kg is required before marking batch PROCESSED.")

    if payload.dispatch_timestamp:
        record.dispatch_timestamp = payload.dispatch_timestamp.strip()
    if payload.receipt_confirmed_at:
        record.receipt_confirmed_at = payload.receipt_confirmed_at.strip()
    if payload.processed_weight_kg is not None:
        record.processed_weight_kg = round(payload.processed_weight_kg, 2)
    if payload.processing_notes:
        record.processing_notes = payload.processing_notes.strip()
    if payload.evidence_document and payload.evidence_document.strip():
        docs = json.loads(record.evidence_documents_json or "[]")
        docs.append(payload.evidence_document.strip())
        record.evidence_documents_json = json.dumps(docs)

    record.processing_status = target_status
    record.updated_at = now_iso

    ev_type = (
        "BATCH_PROCESSED"
        if target_status == "PROCESSED"
        else ("FACILITY_RECEIVED" if target_status == "RECEIVED" else "FACILITY_ROUTED")
    )
    append_ledger_event(
        db,
        batch_id=record.id,
        event_type=ev_type,
        actor=payload.actor,
        payload={
            "processing_status": target_status,
            "destination_id": record.destination_id,
            "destination_name": record.destination_name,
            "facility_verified": record.facility_verified,
            "dispatch_timestamp": record.dispatch_timestamp,
            "receipt_confirmed_at": record.receipt_confirmed_at,
            "processed_weight_kg": record.processed_weight_kg,
        },
    )
    db.commit()
    return _batch_to_view(db, record)


def append_batch_correction(
    db: Session,
    batch_id: str,
    payload: EprBatchCorrectionPayload,
) -> EprBatchView | None:
    """Apply a correction by appending a CORRECTION_RECORDED ledger event (never altering history)."""
    record = db.get(EprBatchRecord, batch_id)
    if record is None:
        return None

    now_iso = _utc_now_iso()
    changes: dict[str, object] = {"correction_reason": payload.correction_reason.strip()}

    if payload.material_categories is not None:
        record.material_categories_json = payload.material_categories.model_dump_json()
        changes["material_categories"] = payload.material_categories.model_dump()

    if payload.destination_id is not None:
        dest_id, dest_name, dest_verified = _resolve_destination(db, payload.destination_id)
        record.destination_id = dest_id
        record.destination_name = dest_name
        record.facility_verified = dest_verified
        changes["destination_id"] = dest_id
        changes["facility_verified"] = dest_verified

    if payload.notes is not None:
        record.notes = payload.notes.strip()
        changes["notes"] = record.notes

    if payload.weight_correction is not None:
        w = _attach_weight_record(
            db,
            record,
            payload.weight_correction,
            is_correction=True,
            actor=payload.actor,
        )
        changes["corrected_weight_kg"] = w.weight_kg

    record.updated_at = now_iso
    append_ledger_event(
        db,
        batch_id=record.id,
        event_type="CORRECTION_RECORDED",
        actor=payload.actor,
        payload=changes,
    )
    db.commit()
    return _batch_to_view(db, record)


def list_epr_facilities(db: Session, city: CityId | None = None) -> list[EprFacilityView]:
    ensure_default_gis_data(db)
    stmt = select(GisDestinationRecord).order_by(GisDestinationRecord.id)
    if city:
        stmt = stmt.where(GisDestinationRecord.city == city)
    rows = db.scalars(stmt).all()
    return [
        EprFacilityView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            name=r.name,
            facility_type=r.facility_type,
            accepted_categories=json.loads(r.accepted_categories_json),
            lat=r.lat,
            lng=r.lng,
            operational=r.operational,
            verification_status="UNVERIFIED" if r.is_demonstration else "VERIFIED",
            is_demonstration=r.is_demonstration,
            notes=r.notes,
        )
        for r in rows
    ]


def register_epr_facility(
    db: Session,
    payload: EprFacilityCreatePayload,
) -> EprFacilityView:
    ensure_default_gis_data(db)
    fac_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    row = GisDestinationRecord(
        id=fac_id,
        city=payload.city,
        name=payload.name.strip(),
        facility_type=payload.facility_type,
        accepted_categories_json=json.dumps(payload.accepted_categories),
        min_batch_kg=0.0,
        max_batch_kg=50000.0,
        lat=payload.lat,
        lng=payload.lng,
        operational=True,
        is_demonstration=not payload.is_verified,
        notes=payload.notes.strip(),
    )
    db.add(row)
    db.commit()
    return next(f for f in list_epr_facilities(db) if f.id == fac_id)


def list_epr_batches(
    db: Session,
    *,
    search: str | None = None,
    city: CityId | None = None,
    date_prefix: str | None = None,
    material_category: str | None = None,
    processing_status: ProcessingStatus | None = None,
    measurement_status: str | None = None,
) -> list[EprBatchView]:
    stmt = select(EprBatchRecord).order_by(EprBatchRecord.created_at.desc())
    if city:
        stmt = stmt.where(EprBatchRecord.city == city)
    rows = db.scalars(stmt).all()

    views = [_batch_to_view(db, r) for r in rows]
    results: list[EprBatchView] = []
    q = (search or "").strip().lower()

    for v in views:
        if q and q not in v.id.lower() and q not in v.collection_location.lower() and q not in (v.field_submission_id or "").lower():
            continue
        if date_prefix and not v.collection_timestamp.startswith(date_prefix.strip()):
            continue
        if processing_status and v.processing_status != processing_status:
            continue
        if measurement_status == "WEIGHED" and v.measured_weight_kg is None:
            continue
        if measurement_status == "NOT WEIGHED" and v.measured_weight_kg is not None:
            continue
        if material_category:
            mc = v.material_categories
            cat_map = {
                "cat_1": mc.cat_1_rigid_pct,
                "cat_2": mc.cat_2_flexible_pct,
                "cat_3": mc.cat_3_multilayer_pct,
                "contaminated": mc.contaminated_pct,
                "other": mc.other_unclassified_pct,
            }
            if cat_map.get(material_category, 0.0) <= 0.0:
                continue
        results.append(v)

    return results


def get_epr_batch_detail(db: Session, batch_id: str) -> EprBatchView | None:
    record = db.get(EprBatchRecord, batch_id)
    if record is None:
        return None
    return _batch_to_view(db, record)


def build_epr_overview(
    db: Session,
    *,
    search: str | None = None,
    city: CityId | None = None,
    date_prefix: str | None = None,
    material_category: str | None = None,
    processing_status: ProcessingStatus | None = None,
    measurement_status: str | None = None,
) -> EprLedgerOverviewResponse:
    all_rows = db.scalars(
        select(EprBatchRecord).order_by(EprBatchRecord.created_at.desc())
    ).all()
    all_views = [_batch_to_view(db, r) for r in all_rows]

    total_weighed = 0.0
    cat1_kg = 0.0
    cat2_kg = 0.0
    cat3_kg = 0.0
    unweighed_count = 0

    for b in all_views:
        if b.measured_weight_kg is None:
            unweighed_count += 1
            continue
        w = b.measured_weight_kg
        total_weighed += w
        cat1_kg += w * (b.material_categories.cat_1_rigid_pct / 100.0)
        cat2_kg += w * (b.material_categories.cat_2_flexible_pct / 100.0)
        cat3_kg += w * (b.material_categories.cat_3_multilayer_pct / 100.0)

    facilities = list_epr_facilities(db, city=city)
    verified_fac_count = sum(1 for f in facilities if f.verification_status == "VERIFIED")
    integrity = verify_entire_ledger(db)

    filtered = list_epr_batches(
        db,
        search=search,
        city=city,
        date_prefix=date_prefix,
        material_category=material_category,
        processing_status=processing_status,
        measurement_status=measurement_status,
    )

    stats = EprDashboardStats(
        total_batches=len(all_views),
        total_actually_weighed_kg=round(total_weighed, 2),
        cat_1_weighed_kg=round(cat1_kg, 2),
        cat_2_weighed_kg=round(cat2_kg, 2),
        cat_3_weighed_kg=round(cat3_kg, 2),
        unweighed_batches=unweighed_count,
        processing_pending=sum(1 for b in all_views if b.processing_status != "PROCESSED"),
        processing_completed=sum(1 for b in all_views if b.processing_status == "PROCESSED"),
        verified_destination_count=verified_fac_count,
        ledger_integrity=integrity,
    )

    return EprLedgerOverviewResponse(
        stats=stats,
        batches=filtered,
        facilities=facilities,
    )


def export_epr_csv(db: Session, scope: ExportScope) -> str:
    """Generate transparent CSV export clearly separating estimates from measured weights."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    if scope == "audit_history":
        writer.writerow(
            [
                "sequence",
                "ledger_event_id",
                "batch_id",
                "event_type",
                "actor",
                "event_timestamp",
                "previous_hash",
                "event_hash",
                "payload_json",
            ]
        )
        events = db.scalars(
            select(EprLedgerEventRecord).order_by(EprLedgerEventRecord.seq.asc())
        ).all()
        for ev in events:
            writer.writerow(
                [
                    ev.seq,
                    ev.id,
                    ev.batch_id,
                    ev.event_type,
                    ev.actor or "UNSPECIFIED",
                    ev.event_timestamp,
                    ev.previous_hash,
                    ev.event_hash,
                    ev.payload_json,
                ]
            )
        return buf.getvalue()

    batches = list_epr_batches(db)
    if scope == "weighed_batches":
        batches = [b for b in batches if b.measured_weight_kg is not None]
    elif scope == "unweighed_batches":
        batches = [b for b in batches if b.measured_weight_kg is None]

    if scope == "category_breakdown":
        writer.writerow(
            [
                "batch_id",
                "city",
                "measurement_status",
                "measured_weight_kg",
                "classification_provenance",
                "cat_1_rigid_pct",
                "cat_2_flexible_pct",
                "cat_3_multilayer_pct",
                "contaminated_pct",
                "other_unclassified_pct",
                "ai_estimate_cat_3_pct_not_measured",
                "ai_estimate_fouling_pct_not_measured",
            ]
        )
        for b in batches:
            mc = b.material_categories
            writer.writerow(
                [
                    b.id,
                    b.city,
                    b.measurement_status,
                    b.measured_weight_kg if b.measured_weight_kg is not None else "NOT WEIGHED",
                    mc.classification_provenance,
                    mc.cat_1_rigid_pct,
                    mc.cat_2_flexible_pct,
                    mc.cat_3_multilayer_pct,
                    mc.contaminated_pct,
                    mc.other_unclassified_pct,
                    b.ai_estimates.cat_3_multilayer_pct if b.ai_estimates else "UNAVAILABLE",
                    b.ai_estimates.fouling_pct if b.ai_estimates else "UNAVAILABLE",
                ]
            )
        return buf.getvalue()

    if scope == "processing_status":
        writer.writerow(
            [
                "batch_id",
                "city",
                "processing_status",
                "destination_name",
                "facility_verification_status",
                "dispatch_timestamp",
                "receipt_confirmed_at",
                "measured_weight_kg",
                "processed_weight_kg",
                "processing_notes",
            ]
        )
        for b in batches:
            writer.writerow(
                [
                    b.id,
                    b.city,
                    b.processing_status,
                    b.destination_name or "UNASSIGNED",
                    b.facility_verification_status,
                    b.dispatch_timestamp or "",
                    b.receipt_confirmed_at or "",
                    b.measured_weight_kg if b.measured_weight_kg is not None else "NOT WEIGHED",
                    b.processed_weight_kg if b.processed_weight_kg is not None else "",
                    b.processing_notes,
                ]
            )
        return buf.getvalue()

    # all_batches / weighed_batches / unweighed_batches
    writer.writerow(
        [
            "batch_id",
            "city",
            "collection_timestamp",
            "collection_location",
            "location_source",
            "gps_lat",
            "gps_lng",
            "collection_source",
            "field_submission_id",
            "measurement_status",
            "measured_weight_kg",
            "weight_measurement_method",
            "weight_measured_at",
            "classification_provenance",
            "cat_1_rigid_pct",
            "cat_2_flexible_pct",
            "cat_3_multilayer_pct",
            "contaminated_pct",
            "ai_estimate_present_not_measured",
            "destination_name",
            "facility_verification_status",
            "processing_status",
            "is_demonstration",
        ]
    )
    for b in batches:
        mc = b.material_categories
        writer.writerow(
            [
                b.id,
                b.city,
                b.collection_timestamp,
                b.collection_location,
                b.location_source,
                b.gps_lat if b.gps_lat is not None else "",
                b.gps_lng if b.gps_lng is not None else "",
                b.collection_source,
                b.field_submission_id or "",
                b.measurement_status,
                b.measured_weight_kg if b.measured_weight_kg is not None else "NOT WEIGHED",
                b.weight_measurement_method or "",
                b.weight_measured_at or "",
                mc.classification_provenance,
                mc.cat_1_rigid_pct,
                mc.cat_2_flexible_pct,
                mc.cat_3_multilayer_pct,
                mc.contaminated_pct,
                "AI ESTIMATE PRESENT" if b.ai_estimates else "NONE",
                b.destination_name or "UNASSIGNED",
                b.facility_verification_status,
                b.processing_status,
                b.is_demonstration,
            ]
        )
    return buf.getvalue()
