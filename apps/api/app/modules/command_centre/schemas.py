"""Pydantic schemas for the simulated Municipal Command Centre API."""

from typing import Literal

from pydantic import BaseModel

CityId = Literal["mumbai", "jaipur"]


class CameraFeed(BaseModel):
    """Simulated CCTV monitoring panel metadata."""

    id: str
    label: str
    sector: str
    boom_id: str
    status: Literal["simulated-active", "simulated-alert", "simulated-standby"]
    stream_note: str
    visibility_pct: int
    surface_debris_index: Literal["Low", "Moderate", "High"]


class BoomLocation(BaseModel):
    """Simulated floating boom installation for GIS mapping."""

    id: str
    name: str
    waterway: str
    lat: float
    lng: float
    fill_pct: int
    collected_kg: int
    status: Literal["nominal", "elevated", "critical"]
    camera_id: str


class ForecastPoint(BaseModel):
    """Three-hour environmental risk projection slice."""

    horizon: str
    risk_score: int
    rainfall_mm_hr: float
    flow_rate_label: str


class ActivityItem(BaseModel):
    """Simulated command-centre event or alert item."""

    id: str
    category: Literal["alert", "collection", "system"]
    severity: Literal["info", "warning", "critical"]
    title: str
    detail: str
    timestamp_label: str
    boom_id: str | None = None


class EprLedgerEntry(BaseModel):
    """Simulated Extended Producer Responsibility material recovery row."""

    batch_id: str
    boom_id: str
    polymer: str
    mass_kg: int
    destination: str
    audit_status: Literal["Simulated Verified", "Simulated Pending"]
    recorded_date: str


class TidalContext(BaseModel):
    """Coastal tidal information (only applicable to coastal cities such as Mumbai)."""

    state: str
    next_high_tide: str
    tide_height_m: float


class CommandCentreKpis(BaseModel):
    """Top-level KPI summary values."""

    active_booms: int
    total_booms: int
    waste_collected_kg: int
    average_boom_fill_pct: int
    environmental_risk_score: int
    environmental_risk_band: Literal["Low", "Moderate", "High", "Severe"]


class CommandCentrePayload(BaseModel):
    """Complete Stage 2 simulated telemetry payload for a selected city."""

    simulated: bool = True
    disclaimer: str
    city: CityId
    city_label: str
    region_type: Literal["coastal", "inland"]
    monsoon_active: bool
    rainfall_mm_hr: float
    tidal: TidalContext | None = None
    kpis: CommandCentreKpis
    cameras: list[CameraFeed]
    booms: list[BoomLocation]
    risk_forecast: list[ForecastPoint]
    activity_feed: list[ActivityItem]
    epr_ledger: list[EprLedgerEntry]
