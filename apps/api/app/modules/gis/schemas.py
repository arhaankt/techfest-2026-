"""Pydantic schemas for Stage 5 GIS, Geospatial Intelligence, and Smart Routing."""

from typing import Literal

from pydantic import BaseModel, Field

from app.modules.environment.schemas import EnvironmentalOverviewResponse

CityId = Literal["mumbai", "jaipur"]
BoomInstallStatus = Literal["demonstration_placeholder", "installed", "planned"]
BoomOperationalStatus = Literal["nominal", "elevated", "critical", "offline"]
WasteCategory = Literal["Mixed Plastics", "MLP / Film", "PET", "HDPE", "Silted Debris"]
CollectionStatus = Literal["staged", "awaiting_routing", "in_transit", "delivered"]
FacilityType = Literal["pwd_bitumen_plant", "paver_block_unit", "cement_coprocessing"]


class WaterwayCorridor(BaseModel):
    """Reference waterway polyline rendered on the GIS map."""

    id: str
    name: str
    city: CityId
    coordinates: list[list[float]]
    is_demonstration: bool = True


class BoomLocationView(BaseModel):
    """Boom monitoring point with location, status, and fill estimate."""

    id: str
    city: CityId
    name: str
    waterway: str
    lat: float
    lng: float
    installation_status: str
    operational_status: str
    latest_fill_estimate_pct: float | None = None
    is_demonstration: bool
    updated_at: str


class BoomLocationUpsert(BaseModel):
    """Create or update boom location coordinates and status."""

    id: str = Field(min_length=2, max_length=32)
    city: CityId
    name: str = Field(min_length=2, max_length=160)
    waterway: str = Field(min_length=2, max_length=120)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    installation_status: BoomInstallStatus = "demonstration_placeholder"
    operational_status: BoomOperationalStatus = "nominal"
    latest_fill_estimate_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    is_demonstration: bool = True


class BoomLocationPatch(BaseModel):
    """Partial update for an existing boom location."""

    name: str | None = None
    waterway: str | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    installation_status: BoomInstallStatus | None = None
    operational_status: BoomOperationalStatus | None = None
    latest_fill_estimate_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class CollectionPointView(BaseModel):
    """Waste collection point awaiting or undergoing routing."""

    id: str
    city: CityId
    boom_id: str | None = None
    label: str
    lat: float
    lng: float
    collected_at: str
    verified_quantity_kg: float | None = None
    waste_category: str
    status: str
    is_demonstration: bool
    notes: str


class CollectionPointCreate(BaseModel):
    """Create a waste collection point."""

    city: CityId
    boom_id: str | None = None
    label: str = Field(min_length=2, max_length=160)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    verified_quantity_kg: float | None = Field(default=None, ge=0.0)
    waste_category: WasteCategory = "MLP / Film"
    status: CollectionStatus = "awaiting_routing"
    is_demonstration: bool = True
    notes: str = ""


class CollectionPointPatch(BaseModel):
    """Update status or verified quantity for a collection point."""

    verified_quantity_kg: float | None = Field(default=None, ge=0.0)
    waste_category: WasteCategory | None = None
    status: CollectionStatus | None = None
    notes: str | None = None


class RestrictedZoneView(BaseModel):
    """Mechanical MRF rejection or restricted area overlay."""

    id: str
    city: CityId
    name: str
    zone_type: str
    center_lat: float
    center_lng: float
    radius_m: float
    rejection_reason: str
    active: bool
    is_demonstration: bool
    created_at: str


class RestrictedZoneCreate(BaseModel):
    """Create a restricted processing or MRF rejection zone."""

    city: CityId
    name: str = Field(min_length=2, max_length=160)
    zone_type: Literal["mechanical_mrf_rejection", "environmental_buffer"] = (
        "mechanical_mrf_rejection"
    )
    center_lat: float = Field(ge=-90.0, le=90.0)
    center_lng: float = Field(ge=-180.0, le=180.0)
    radius_m: float = Field(default=650.0, ge=50.0, le=15000.0)
    rejection_reason: str = Field(min_length=3, max_length=500)
    active: bool = True
    is_demonstration: bool = True


class RestrictedZonePatch(BaseModel):
    """Toggle or update a restricted zone."""

    active: bool | None = None
    rejection_reason: str | None = None
    radius_m: float | None = Field(default=None, ge=50.0, le=15000.0)


class DestinationView(BaseModel):
    """Processing facility destination (PWD bitumen plant / paver unit)."""

    id: str
    city: CityId
    name: str
    facility_type: str
    accepted_categories: list[str]
    min_batch_kg: float
    max_batch_kg: float
    lat: float
    lng: float
    operational: bool
    is_demonstration: bool
    notes: str


class DestinationCreate(BaseModel):
    """Register a configurable processing destination."""

    city: CityId
    name: str = Field(min_length=2, max_length=180)
    facility_type: FacilityType = "pwd_bitumen_plant"
    accepted_categories: list[WasteCategory] = Field(min_length=1)
    min_batch_kg: float = Field(default=0.0, ge=0.0)
    max_batch_kg: float = Field(default=10000.0, gt=0.0)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    operational: bool = True
    is_demonstration: bool = True
    notes: str = ""


class VehicleView(BaseModel):
    """GPS-ready waste collection vehicle."""

    id: str
    city: CityId
    label: str
    gps_connected: bool
    lat: float
    lng: float
    last_gps_update: str | None = None
    status: str
    assigned_collection_id: str | None = None
    assigned_destination_id: str | None = None
    is_simulated_position: bool
    updated_at: str


class VehicleGpsUpdate(BaseModel):
    """Ingest a real GPS telemetry ping for a vehicle."""

    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    status: Literal["gps_active", "en_route", "maintenance"] = "gps_active"
    assigned_collection_id: str | None = None
    assigned_destination_id: str | None = None


class RouteCandidateEvaluation(BaseModel):
    """Evaluation summary for one candidate destination."""

    destination: DestinationView
    eligible: bool
    exclusion_reason: str | None = None
    distance_km: float | None = None
    duration_min: float | None = None
    routing_engine: str | None = None
    avoided_restricted_zones: list[str] = []
    geometry_latlng: list[list[float]] = []


class RouteRecommendationRequest(BaseModel):
    """Request to compute a smart waste transport route recommendation."""

    collection_id: str
    preferred_destination_id: str | None = None


class RouteRecommendationResponse(BaseModel):
    """Route recommendation output with rationale, alternatives, and no-auto-dispatch guard."""

    collection: CollectionPointView
    recommended_destination: DestinationView | None = None
    selected_candidate: RouteCandidateEvaluation | None = None
    alternatives: list[RouteCandidateEvaluation]
    decision_explanation: str
    auto_dispatched: bool = False
    advisory_note: str
    routing_notice: str | None = None


class GisWorkspaceResponse(BaseModel):
    """Unified GIS map payload combining layers, routing targets, vehicles, and Stage 4 weather/risk."""

    city: CityId
    city_label: str
    center: list[float]
    zoom: int
    data_disclaimer: str
    waterways: list[WaterwayCorridor]
    booms: list[BoomLocationView]
    collection_points: list[CollectionPointView]
    restricted_zones: list[RestrictedZoneView]
    destinations: list[DestinationView]
    vehicles: list[VehicleView]
    environment_overlay: EnvironmentalOverviewResponse
