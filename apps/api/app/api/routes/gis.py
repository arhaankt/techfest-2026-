"""FastAPI routes for Stage 5 GIS, Geospatial Intelligence, and Smart Waste Routing."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.environment import get_weather_client
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.environment.weather_client import OpenMeteoWeatherClient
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
)
from app.modules.gis.service import (
    build_gis_workspace,
    compute_route_recommendation,
    create_collection_point,
    create_destination,
    create_restricted_zone,
    list_booms,
    list_collections,
    list_destinations,
    list_restricted_zones,
    list_vehicles,
    patch_boom,
    patch_collection_point,
    patch_restricted_zone,
    update_vehicle_gps,
    upsert_boom,
)

router = APIRouter(prefix="/gis", tags=["gis"])


@router.get("/workspace", response_model=GisWorkspaceResponse, summary="Unified GIS map payload")
def read_gis_workspace(
    city: CityId = Query(default="mumbai"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> GisWorkspaceResponse:
    return build_gis_workspace(db=db, settings=settings, weather_client=weather_client, city=city)


@router.get("/booms", response_model=list[BoomLocationView], summary="List boom locations")
def read_booms(city: CityId | None = Query(default=None), db: Session = Depends(get_db)) -> list[BoomLocationView]:
    return list_booms(db=db, city=city)


@router.post("/booms", response_model=BoomLocationView, summary="Create or replace boom location")
def write_boom(payload: BoomLocationUpsert, db: Session = Depends(get_db)) -> BoomLocationView:
    return upsert_boom(db=db, payload=payload)


@router.put("/booms/{boom_id}", response_model=BoomLocationView, summary="Update boom location")
def edit_boom(
    boom_id: str,
    payload: BoomLocationPatch,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BoomLocationView:
    updated = patch_boom(db=db, boom_id=boom_id, payload=payload, settings=settings)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Boom location not found.")
    return updated


@router.get("/collections", response_model=list[CollectionPointView], summary="List waste collection points")
def read_collections(city: CityId | None = Query(default=None), db: Session = Depends(get_db)) -> list[CollectionPointView]:
    return list_collections(db=db, city=city)


@router.post("/collections", response_model=CollectionPointView, summary="Create waste collection point")
def write_collection(payload: CollectionPointCreate, db: Session = Depends(get_db)) -> CollectionPointView:
    return create_collection_point(db=db, payload=payload)


@router.put("/collections/{collection_id}", response_model=CollectionPointView, summary="Update collection point")
def edit_collection(
    collection_id: str,
    payload: CollectionPointPatch,
    db: Session = Depends(get_db),
) -> CollectionPointView:
    updated = patch_collection_point(db=db, collection_id=collection_id, payload=payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection point not found.")
    return updated


@router.get("/restricted-zones", response_model=list[RestrictedZoneView], summary="List restricted zones")
def read_restricted_zones(city: CityId | None = Query(default=None), db: Session = Depends(get_db)) -> list[RestrictedZoneView]:
    return list_restricted_zones(db=db, city=city)


@router.post("/restricted-zones", response_model=RestrictedZoneView, summary="Create restricted zone")
def write_restricted_zone(payload: RestrictedZoneCreate, db: Session = Depends(get_db)) -> RestrictedZoneView:
    return create_restricted_zone(db=db, payload=payload)


@router.patch("/restricted-zones/{zone_id}", response_model=RestrictedZoneView, summary="Update restricted zone")
def edit_restricted_zone(
    zone_id: str,
    payload: RestrictedZonePatch,
    db: Session = Depends(get_db),
) -> RestrictedZoneView:
    updated = patch_restricted_zone(db=db, zone_id=zone_id, payload=payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restricted zone not found.")
    return updated


@router.get("/destinations", response_model=list[DestinationView], summary="List processing destinations")
def read_destinations(city: CityId | None = Query(default=None), db: Session = Depends(get_db)) -> list[DestinationView]:
    return list_destinations(db=db, city=city)


@router.post("/destinations", response_model=DestinationView, summary="Create processing destination")
def write_destination(payload: DestinationCreate, db: Session = Depends(get_db)) -> DestinationView:
    return create_destination(db=db, payload=payload)


@router.get("/vehicles", response_model=list[VehicleView], summary="List GPS-ready vehicles")
def read_vehicles(city: CityId | None = Query(default=None), db: Session = Depends(get_db)) -> list[VehicleView]:
    return list_vehicles(db=db, city=city)


@router.post("/vehicles/{vehicle_id}/gps", response_model=VehicleView, summary="Ingest GPS ping for a vehicle")
def post_vehicle_gps(
    vehicle_id: str,
    payload: VehicleGpsUpdate,
    db: Session = Depends(get_db),
) -> VehicleView:
    updated = update_vehicle_gps(db=db, vehicle_id=vehicle_id, payload=payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found.")
    return updated


@router.post(
    "/route",
    response_model=RouteRecommendationResponse,
    summary="Compute smart waste transport route recommendation",
)
def compute_smart_route(
    payload: RouteRecommendationRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RouteRecommendationResponse:
    result = compute_route_recommendation(db=db, settings=settings, payload=payload)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection point not found.")
    return result
