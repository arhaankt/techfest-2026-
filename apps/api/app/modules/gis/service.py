"""Persistence & seeding service for Stage 5 GIS & Smart Waste Routing."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.environment.service import build_environment_overview
from app.modules.environment.weather_client import OpenMeteoWeatherClient
from app.modules.gis.models import (
    GisBoomLocationRecord,
    GisCollectionPointRecord,
    GisDestinationRecord,
    GisRestrictedZoneRecord,
    GisVehicleRecord,
)
from app.modules.gis.routing_engine import recommend_waste_route
from app.modules.gis.schemas import (
    BoomLocationPatch,
    BoomLocationUpsert,
    BoomLocationView,
    CityId,
    CollectionPointCreate,
    CollectionPointPatch,
    CollectionPointView,
    DestinationCreate,
    DestinationView,
    GisWorkspaceResponse,
    RestrictedZoneCreate,
    RestrictedZonePatch,
    RestrictedZoneView,
    RouteRecommendationRequest,
    RouteRecommendationResponse,
    VehicleGpsUpdate,
    VehicleView,
    WaterwayCorridor,
)
from app.modules.vision.models import DetectionAnalysisRecord

GIS_DISCLAIMER = (
    "Demonstration GIS coordinates, placeholder processing facilities, and simulated vehicle positions "
    "are shown where live field GPS trackers, municipal boom deployments, or verified PWD directories "
    "have not yet been supplied."
)

CITY_MAP_CONFIG: dict[CityId, tuple[str, list[float], int]] = {
    "mumbai": ("Mumbai Metropolitan Basin", [19.068, 72.848], 11),
    "jaipur": ("Jaipur Urban Drainage Basin", [26.928, 75.804], 12),
}

REFERENCE_WATERWAYS: dict[CityId, list[WaterwayCorridor]] = {
    "mumbai": [
        WaterwayCorridor(
            id="WW-MUM-MITHI",
            name="Mithi River Corridor (Approx. Reference)",
            city="mumbai",
            coordinates=[
                [19.1245, 72.8930],
                [19.0920, 72.8780],
                [19.0715, 72.8665],
                [19.0540, 72.8520],
                [19.0430, 72.8425],
            ],
        ),
        WaterwayCorridor(
            id="WW-MUM-VERSOVA",
            name="Versova–Malad Creek (Approx. Reference)",
            city="mumbai",
            coordinates=[
                [19.1630, 72.8310],
                [19.1412, 72.8152],
                [19.1240, 72.8040],
            ],
        ),
    ],
    "jaipur": [
        WaterwayCorridor(
            id="WW-JAI-AMANISHAH",
            name="Amanishah / Dravyavati Corridor (Approx. Reference)",
            city="jaipur",
            coordinates=[
                [26.9720, 75.7755],
                [26.9535, 75.7745],
                [26.9210, 75.7752],
                [26.8980, 75.7760],
                [26.8660, 75.7880],
            ],
        ),
        WaterwayCorridor(
            id="WW-JAI-MANSAGAR",
            name="Brahmapuri–Mansagar Drainage Link (Approx. Reference)",
            city="jaipur",
            coordinates=[
                [26.9395, 75.8215],
                [26.9465, 75.8340],
                [26.9532, 75.8462],
            ],
        ),
    ],
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_default_gis_data(db: Session) -> None:
    """Seed clearly labelled demonstration GIS records if tables are empty."""
    if db.scalar(select(GisBoomLocationRecord.id).limit(1)) is not None:
        return

    now = _utc_now_iso()

    booms = [
        # Mumbai M01-M04 (demonstration coordinates)
        GisBoomLocationRecord(
            id="M01",
            city="mumbai",
            name="Mithi River — Vakola Junction (Demo)",
            waterway="Mithi River",
            lat=19.0715,
            lng=72.8665,
            installation_status="demonstration_placeholder",
            operational_status="elevated",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="M02",
            city="mumbai",
            name="Mahim Creek — Causeway Outfall (Demo)",
            waterway="Mahim Creek",
            lat=19.0430,
            lng=72.8425,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="M03",
            city="mumbai",
            name="Bandra Reclamation — Storm Channel (Demo)",
            waterway="Arabian Sea Outfall",
            lat=19.0498,
            lng=72.8255,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="M04",
            city="mumbai",
            name="Versova Creek — Malad Inlet (Demo)",
            waterway="Versova Creek",
            lat=19.1412,
            lng=72.8152,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        # Jaipur J01-J04 (demonstration coordinates)
        GisBoomLocationRecord(
            id="J01",
            city="jaipur",
            name="Amanishah Nallah — Vidyadhar Weir (Demo)",
            waterway="Amanishah Nallah",
            lat=26.9535,
            lng=75.7745,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="J02",
            city="jaipur",
            name="Dravyavati River — Sodala Reach (Demo)",
            waterway="Dravyavati River",
            lat=26.8980,
            lng=75.7760,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="J03",
            city="jaipur",
            name="Mansagar Lake — Jal Mahal Inlet (Demo)",
            waterway="Mansagar Basin",
            lat=26.9532,
            lng=75.8462,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
        GisBoomLocationRecord(
            id="J04",
            city="jaipur",
            name="Brahmapuri Stormwater Channel (Demo)",
            waterway="Brahmapuri Drain",
            lat=26.9395,
            lng=75.8215,
            installation_status="demonstration_placeholder",
            operational_status="nominal",
            latest_fill_estimate_pct=None,
            is_demonstration=True,
            updated_at=now,
        ),
    ]
    db.add_all(booms)

    collections = [
        GisCollectionPointRecord(
            id="COL-MUM-01",
            city="mumbai",
            boom_id="M01",
            label="Vakola Staging Pad (Demo)",
            lat=19.0732,
            lng=72.8685,
            collected_at=now,
            verified_quantity_kg=420.0,
            waste_category="MLP / Film",
            status="awaiting_routing",
            is_demonstration=True,
            notes="Demonstration staged multi-layer plastic & river film batch.",
        ),
        GisCollectionPointRecord(
            id="COL-MUM-02",
            city="mumbai",
            boom_id="M02",
            label="Mahim Causeway Transfer Bay (Demo)",
            lat=19.0448,
            lng=72.8452,
            collected_at=now,
            verified_quantity_kg=310.0,
            waste_category="Mixed Plastics",
            status="staged",
            is_demonstration=True,
            notes="Demonstration mixed river plastics awaiting destination assignment.",
        ),
        GisCollectionPointRecord(
            id="COL-JAI-01",
            city="jaipur",
            boom_id="J01",
            label="Vidyadhar Weir Pickup Point (Demo)",
            lat=26.9518,
            lng=75.7768,
            collected_at=now,
            verified_quantity_kg=280.0,
            waste_category="MLP / Film",
            status="awaiting_routing",
            is_demonstration=True,
            notes="Demonstration urban drain plastic film batch.",
        ),
        GisCollectionPointRecord(
            id="COL-JAI-02",
            city="jaipur",
            boom_id="J02",
            label="Sodala Canal Offload Point (Demo)",
            lat=26.8995,
            lng=75.7782,
            collected_at=now,
            verified_quantity_kg=215.0,
            waste_category="Mixed Plastics",
            status="staged",
            is_demonstration=True,
            notes="Demonstration mixed canal debris staged for paver/bitumen processing.",
        ),
    ]
    db.add_all(collections)

    zones = [
        GisRestrictedZoneRecord(
            id="MRF-REJ-MUM-01",
            city="mumbai",
            name="Demo Mechanical MRF Rejection Zone (Dharavi Corridor)",
            zone_type="mechanical_mrf_rejection",
            center_lat=19.0585,
            center_lng=72.8825,
            radius_m=700.0,
            rejection_reason=(
                "Demonstration zone: wet, bio-fouled waterway plastics exceed mechanical MRF moisture tolerance."
            ),
            active=True,
            is_demonstration=True,
            created_at=now,
        ),
        GisRestrictedZoneRecord(
            id="MRF-REJ-JAI-01",
            city="jaipur",
            name="Demo Mechanical MRF Rejection Zone (Central MRF Buffer)",
            zone_type="mechanical_mrf_rejection",
            center_lat=26.9255,
            center_lng=75.7920,
            radius_m=650.0,
            rejection_reason=(
                "Demonstration zone: silted stormwater plastics unsuitable for dry mechanical sorting."
            ),
            active=True,
            is_demonstration=True,
            created_at=now,
        ),
    ]
    db.add_all(zones)

    destinations = [
        GisDestinationRecord(
            id="DST-MUM-BIT-01",
            city="mumbai",
            name="Demo PWD Bitumen Mixing Plant — Eastern Corridor",
            facility_type="pwd_bitumen_plant",
            accepted_categories_json=json.dumps(["MLP / Film", "Mixed Plastics"]),
            min_batch_kg=100.0,
            max_batch_kg=5000.0,
            lat=19.0490,
            lng=72.9055,
            operational=True,
            is_demonstration=True,
            notes="Placeholder demonstration PWD bitumen plant coordinates.",
        ),
        GisDestinationRecord(
            id="DST-MUM-PAV-02",
            city="mumbai",
            name="Demo Municipal Paver Block Unit — Goregaon East",
            facility_type="paver_block_unit",
            accepted_categories_json=json.dumps(["Mixed Plastics", "HDPE", "PET", "MLP / Film"]),
            min_batch_kg=50.0,
            max_batch_kg=3500.0,
            lat=19.1560,
            lng=72.8620,
            operational=True,
            is_demonstration=True,
            notes="Placeholder demonstration plastic-to-paver manufacturing unit.",
        ),
        GisDestinationRecord(
            id="DST-JAI-BIT-01",
            city="jaipur",
            name="Demo PWD Bitumen Mixing Plant — Vishwakarma Zone",
            facility_type="pwd_bitumen_plant",
            accepted_categories_json=json.dumps(["MLP / Film", "Mixed Plastics"]),
            min_batch_kg=100.0,
            max_batch_kg=4500.0,
            lat=26.9740,
            lng=75.7980,
            operational=True,
            is_demonstration=True,
            notes="Placeholder demonstration PWD bitumen plant coordinates.",
        ),
        GisDestinationRecord(
            id="DST-JAI-PAV-02",
            city="jaipur",
            name="Demo Paver Block Unit — Sitapura Industrial Sector",
            facility_type="paver_block_unit",
            accepted_categories_json=json.dumps(["Mixed Plastics", "HDPE", "PET", "MLP / Film"]),
            min_batch_kg=50.0,
            max_batch_kg=3500.0,
            lat=26.8680,
            lng=75.8260,
            operational=True,
            is_demonstration=True,
            notes="Placeholder demonstration paver block facility.",
        ),
    ]
    db.add_all(destinations)

    vehicles = [
        GisVehicleRecord(
            id="TRK-MUM-01",
            city="mumbai",
            label="Municipal Skimmer Hauler M-01 (Simulated Pos)",
            gps_connected=False,
            lat=19.0690,
            lng=72.8615,
            last_gps_update=None,
            status="simulated_standby",
            assigned_collection_id="COL-MUM-01",
            assigned_destination_id=None,
            is_simulated_position=True,
            updated_at=now,
        ),
        GisVehicleRecord(
            id="TRK-JAI-01",
            city="jaipur",
            label="Jaipur Canal Tipper J-01 (Simulated Pos)",
            gps_connected=False,
            lat=26.9420,
            lng=75.7810,
            last_gps_update=None,
            status="simulated_standby",
            assigned_collection_id="COL-JAI-01",
            assigned_destination_id=None,
            is_simulated_position=True,
            updated_at=now,
        ),
    ]
    db.add_all(vehicles)
    db.commit()


def _latest_cv_fill_map(db: Session) -> dict[str, float]:
    rows = db.scalars(
        select(DetectionAnalysisRecord).order_by(DetectionAnalysisRecord.analyzed_at.desc()).limit(30)
    ).all()
    fill_by_boom: dict[str, float] = {}
    for row in rows:
        if not row.boom_id or row.boom_id in fill_by_boom:
            continue
        try:
            parsed = json.loads(row.boom_fill_json)
            pct = parsed.get("estimated_surface_coverage_pct")
            if pct is not None:
                fill_by_boom[row.boom_id] = float(pct)
        except (ValueError, TypeError):
            continue
    return fill_by_boom


def list_booms(db: Session, city: CityId | None = None) -> list[BoomLocationView]:
    ensure_default_gis_data(db)
    stmt = select(GisBoomLocationRecord).order_by(GisBoomLocationRecord.id)
    if city:
        stmt = stmt.where(GisBoomLocationRecord.city == city)
    rows = db.scalars(stmt).all()
    cv_fills = _latest_cv_fill_map(db)
    return [
        BoomLocationView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            name=r.name,
            waterway=r.waterway,
            lat=r.lat,
            lng=r.lng,
            installation_status=r.installation_status,
            operational_status=r.operational_status,
            latest_fill_estimate_pct=(
                r.latest_fill_estimate_pct
                if r.latest_fill_estimate_pct is not None
                else cv_fills.get(r.id)
            ),
            is_demonstration=r.is_demonstration,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def upsert_boom(db: Session, payload: BoomLocationUpsert) -> BoomLocationView:
    ensure_default_gis_data(db)
    now = _utc_now_iso()
    record = db.get(GisBoomLocationRecord, payload.id)
    if record is None:
        record = GisBoomLocationRecord(
            id=payload.id.strip().upper(),
            city=payload.city,
            name=payload.name.strip(),
            waterway=payload.waterway.strip(),
            lat=payload.lat,
            lng=payload.lng,
            installation_status=payload.installation_status,
            operational_status=payload.operational_status,
            latest_fill_estimate_pct=payload.latest_fill_estimate_pct,
            is_demonstration=payload.is_demonstration,
            updated_at=now,
        )
        db.add(record)
    else:
        record.city = payload.city
        record.name = payload.name.strip()
        record.waterway = payload.waterway.strip()
        record.lat = payload.lat
        record.lng = payload.lng
        record.installation_status = payload.installation_status
        record.operational_status = payload.operational_status
        record.latest_fill_estimate_pct = payload.latest_fill_estimate_pct
        record.is_demonstration = payload.is_demonstration
        record.updated_at = now
    db.commit()
    return next(b for b in list_booms(db) if b.id == record.id)


def patch_boom(
    db: Session,
    boom_id: str,
    payload: BoomLocationPatch,
    settings: Settings | None = None,
) -> BoomLocationView | None:
    ensure_default_gis_data(db)
    record = db.get(GisBoomLocationRecord, boom_id)
    if record is None:
        return None
    if payload.name is not None:
        record.name = payload.name.strip()
    if payload.waterway is not None:
        record.waterway = payload.waterway.strip()
    if payload.lat is not None:
        record.lat = payload.lat
    if payload.lng is not None:
        record.lng = payload.lng
    if payload.installation_status is not None:
        record.installation_status = payload.installation_status
    if payload.operational_status is not None:
        record.operational_status = payload.operational_status
    if payload.latest_fill_estimate_pct is not None:
        record.latest_fill_estimate_pct = payload.latest_fill_estimate_pct
    record.updated_at = _utc_now_iso()
    db.commit()

    if settings is not None and record.latest_fill_estimate_pct is not None:
        threshold = settings.alert_boom_fill_threshold_pct
        if record.latest_fill_estimate_pct >= threshold:
            provenance = "SIMULATED" if record.is_demonstration else "LIVE"
            fill_val = record.latest_fill_estimate_pct
            process_alert_candidate(
                db=db,
                settings=settings,
                dedup_key=f"boom_fill:{record.id}:{int(threshold)}",
                event_type="boom_fill_threshold",
                severity="CRITICAL" if fill_val >= 90.0 else "HIGH",
                city=record.city,
                asset_id=record.id,
                title=f"Boom Fill Threshold Exceeded — {record.id}",
                measured_or_estimated_value=f"{fill_val:.1f}% (threshold {threshold:.0f}%)",
                data_provenance=provenance,  # type: ignore[arg-type]
                source="Stage 5 GIS Boom Monitor",
                explanation=f"{record.name} reported {fill_val:.1f}% fill level.",
                recommended_action="Stage collection team for boom clearance and inspect downstream outfall.",
                event_timestamp=record.updated_at,
            )

    return next(b for b in list_booms(db) if b.id == record.id)


def list_collections(db: Session, city: CityId | None = None) -> list[CollectionPointView]:
    ensure_default_gis_data(db)
    stmt = select(GisCollectionPointRecord).order_by(GisCollectionPointRecord.collected_at.desc())
    if city:
        stmt = stmt.where(GisCollectionPointRecord.city == city)
    rows = db.scalars(stmt).all()
    return [
        CollectionPointView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            boom_id=r.boom_id,
            label=r.label,
            lat=r.lat,
            lng=r.lng,
            collected_at=r.collected_at,
            verified_quantity_kg=r.verified_quantity_kg,
            waste_category=r.waste_category,
            status=r.status,
            is_demonstration=r.is_demonstration,
            notes=r.notes,
        )
        for r in rows
    ]


def create_collection_point(db: Session, payload: CollectionPointCreate) -> CollectionPointView:
    ensure_default_gis_data(db)
    prefix = "MUM" if payload.city == "mumbai" else "JAI"
    col_id = f"COL-{prefix}-{uuid.uuid4().hex[:5].upper()}"
    record = GisCollectionPointRecord(
        id=col_id,
        city=payload.city,
        boom_id=payload.boom_id,
        label=payload.label.strip(),
        lat=payload.lat,
        lng=payload.lng,
        collected_at=_utc_now_iso(),
        verified_quantity_kg=payload.verified_quantity_kg,
        waste_category=payload.waste_category,
        status=payload.status,
        is_demonstration=payload.is_demonstration,
        notes=payload.notes.strip(),
    )
    db.add(record)
    db.commit()
    return next(c for c in list_collections(db) if c.id == record.id)


def patch_collection_point(
    db: Session, collection_id: str, payload: CollectionPointPatch
) -> CollectionPointView | None:
    ensure_default_gis_data(db)
    record = db.get(GisCollectionPointRecord, collection_id)
    if record is None:
        return None
    if payload.verified_quantity_kg is not None:
        record.verified_quantity_kg = payload.verified_quantity_kg
    if payload.waste_category is not None:
        record.waste_category = payload.waste_category
    if payload.status is not None:
        record.status = payload.status
    if payload.notes is not None:
        record.notes = payload.notes.strip()
    db.commit()
    return next(c for c in list_collections(db) if c.id == record.id)


def list_restricted_zones(db: Session, city: CityId | None = None) -> list[RestrictedZoneView]:
    ensure_default_gis_data(db)
    stmt = select(GisRestrictedZoneRecord).order_by(GisRestrictedZoneRecord.created_at.desc())
    if city:
        stmt = stmt.where(GisRestrictedZoneRecord.city == city)
    rows = db.scalars(stmt).all()
    return [
        RestrictedZoneView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            name=r.name,
            zone_type=r.zone_type,
            center_lat=r.center_lat,
            center_lng=r.center_lng,
            radius_m=r.radius_m,
            rejection_reason=r.rejection_reason,
            active=r.active,
            is_demonstration=r.is_demonstration,
            created_at=r.created_at,
        )
        for r in rows
    ]


def create_restricted_zone(db: Session, payload: RestrictedZoneCreate) -> RestrictedZoneView:
    ensure_default_gis_data(db)
    zone_id = f"ZONE-{uuid.uuid4().hex[:6].upper()}"
    record = GisRestrictedZoneRecord(
        id=zone_id,
        city=payload.city,
        name=payload.name.strip(),
        zone_type=payload.zone_type,
        center_lat=payload.center_lat,
        center_lng=payload.center_lng,
        radius_m=payload.radius_m,
        rejection_reason=payload.rejection_reason.strip(),
        active=payload.active,
        is_demonstration=payload.is_demonstration,
        created_at=_utc_now_iso(),
    )
    db.add(record)
    db.commit()
    return next(z for z in list_restricted_zones(db) if z.id == record.id)


def patch_restricted_zone(
    db: Session, zone_id: str, payload: RestrictedZonePatch
) -> RestrictedZoneView | None:
    ensure_default_gis_data(db)
    record = db.get(GisRestrictedZoneRecord, zone_id)
    if record is None:
        return None
    if payload.active is not None:
        record.active = payload.active
    if payload.rejection_reason is not None:
        record.rejection_reason = payload.rejection_reason.strip()
    if payload.radius_m is not None:
        record.radius_m = payload.radius_m
    db.commit()
    return next(z for z in list_restricted_zones(db) if z.id == record.id)


def list_destinations(db: Session, city: CityId | None = None) -> list[DestinationView]:
    ensure_default_gis_data(db)
    stmt = select(GisDestinationRecord).order_by(GisDestinationRecord.id)
    if city:
        stmt = stmt.where(GisDestinationRecord.city == city)
    rows = db.scalars(stmt).all()
    return [
        DestinationView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            name=r.name,
            facility_type=r.facility_type,
            accepted_categories=json.loads(r.accepted_categories_json),
            min_batch_kg=r.min_batch_kg,
            max_batch_kg=r.max_batch_kg,
            lat=r.lat,
            lng=r.lng,
            operational=r.operational,
            is_demonstration=r.is_demonstration,
            notes=r.notes,
        )
        for r in rows
    ]


def create_destination(db: Session, payload: DestinationCreate) -> DestinationView:
    ensure_default_gis_data(db)
    dst_id = f"DST-{uuid.uuid4().hex[:6].upper()}"
    record = GisDestinationRecord(
        id=dst_id,
        city=payload.city,
        name=payload.name.strip(),
        facility_type=payload.facility_type,
        accepted_categories_json=json.dumps(list(payload.accepted_categories)),
        min_batch_kg=payload.min_batch_kg,
        max_batch_kg=payload.max_batch_kg,
        lat=payload.lat,
        lng=payload.lng,
        operational=payload.operational,
        is_demonstration=payload.is_demonstration,
        notes=payload.notes.strip(),
    )
    db.add(record)
    db.commit()
    return next(d for d in list_destinations(db) if d.id == record.id)


def list_vehicles(db: Session, city: CityId | None = None) -> list[VehicleView]:
    ensure_default_gis_data(db)
    stmt = select(GisVehicleRecord).order_by(GisVehicleRecord.id)
    if city:
        stmt = stmt.where(GisVehicleRecord.city == city)
    rows = db.scalars(stmt).all()
    return [
        VehicleView(
            id=r.id,
            city=r.city,  # type: ignore[arg-type]
            label=r.label,
            gps_connected=r.gps_connected,
            lat=r.lat,
            lng=r.lng,
            last_gps_update=r.last_gps_update,
            status=r.status,
            assigned_collection_id=r.assigned_collection_id,
            assigned_destination_id=r.assigned_destination_id,
            is_simulated_position=r.is_simulated_position,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def update_vehicle_gps(
    db: Session, vehicle_id: str, payload: VehicleGpsUpdate
) -> VehicleView | None:
    ensure_default_gis_data(db)
    record = db.get(GisVehicleRecord, vehicle_id)
    if record is None:
        return None
    now = _utc_now_iso()
    record.gps_connected = True
    record.is_simulated_position = False
    record.lat = payload.lat
    record.lng = payload.lng
    record.last_gps_update = now
    record.status = payload.status
    if payload.assigned_collection_id is not None:
        record.assigned_collection_id = payload.assigned_collection_id
    if payload.assigned_destination_id is not None:
        record.assigned_destination_id = payload.assigned_destination_id
    record.updated_at = now
    db.commit()
    return next(v for v in list_vehicles(db) if v.id == record.id)


def compute_route_recommendation(
    db: Session,
    settings: Settings,
    payload: RouteRecommendationRequest,
) -> RouteRecommendationResponse | None:
    ensure_default_gis_data(db)
    collection = next(
        (c for c in list_collections(db) if c.id == payload.collection_id),
        None,
    )
    if collection is None:
        return None

    destinations = list_destinations(db, city=collection.city)
    zones = list_restricted_zones(db, city=collection.city)
    return recommend_waste_route(
        collection=collection,
        destinations=destinations,
        restricted_zones=zones,
        settings=settings,
        preferred_destination_id=payload.preferred_destination_id,
    )


def build_gis_workspace(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    city: CityId,
) -> GisWorkspaceResponse:
    ensure_default_gis_data(db)
    label, center, zoom = CITY_MAP_CONFIG[city]
    env_overlay = build_environment_overview(db, settings, weather_client, city)

    return GisWorkspaceResponse(
        city=city,
        city_label=label,
        center=center,
        zoom=zoom,
        data_disclaimer=GIS_DISCLAIMER,
        waterways=REFERENCE_WATERWAYS[city],
        booms=list_booms(db, city=city),
        collection_points=list_collections(db, city=city),
        restricted_zones=list_restricted_zones(db, city=city),
        destinations=list_destinations(db, city=city),
        vehicles=list_vehicles(db, city=city),
        environment_overlay=env_overlay,
    )
