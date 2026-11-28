"""Pydantic schemas for Stage 4 Environmental Intelligence & Risk Prediction."""

from typing import Literal

from pydantic import BaseModel, Field

CityId = Literal["mumbai", "jaipur"]
RiskCategory = Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
RainfallProfile = Literal["none", "heavy_rain", "extreme_rain"]


class LocationCoordinates(BaseModel):
    """Monitoring basin coordinates."""

    city: CityId
    label: str
    lat: float
    lng: float
    timezone: str


class CurrentWeatherObservation(BaseModel):
    """Current weather data retrieved from Open-Meteo (or None if unavailable)."""

    temperature_c: float | None = None
    rainfall_mm_hr: float | None = None
    precipitation_mm_hr: float | None = None
    wind_speed_kmh: float | None = None
    weather_code: int | None = None
    weather_label: str
    observation_time: str | None = None


class HourlyWeatherPoint(BaseModel):
    """Single hourly forecast entry from Open-Meteo."""

    time_iso: str
    hour_label: str
    precipitation_mm: float
    rain_mm: float
    wind_speed_kmh: float | None = None
    weather_code: int | None = None
    weather_label: str


class WeatherSnapshot(BaseModel):
    """Complete live weather + 3-hour forecast status with explicit provenance."""

    status: Literal["live", "unavailable"]
    source: str
    cache_hit: bool
    fetched_at: str
    coordinates: LocationCoordinates
    current: CurrentWeatherObservation | None = None
    hourly_next_3h: list[HourlyWeatherPoint]
    warnings: list[str]
    error_detail: str | None = None


class TidalObservation(BaseModel):
    """Configurable tidal provider payload (Mumbai only; never returned for Jaipur)."""

    provider_name: str
    available: bool
    verified: bool
    simulated: bool
    state: str
    tide_height_m: float | None = None
    tidal_stress_score: float | None = None
    next_high_tide_note: str | None = None
    note: str


class MumbaiEnvironmentalStatus(BaseModel):
    """Mumbai coastal and tidal environmental monitoring view."""

    city: Literal["mumbai"] = "mumbai"
    region_type: Literal["coastal"] = "coastal"
    rainfall_intensity_mm_hr: float | None = None
    forecast_3h_total_mm: float | None = None
    boom_fill_pct: float | None = None
    boom_fill_source: str
    coastal_tidal_risk: str
    overflow_backflush_risk: str
    tidal: TidalObservation


class JaipurEnvironmentalStatus(BaseModel):
    """Jaipur inland waterway runoff & drainage monitoring view (no tidal fields)."""

    city: Literal["jaipur"] = "jaipur"
    region_type: Literal["inland"] = "inland"
    rainfall_intensity_mm_hr: float | None = None
    forecast_3h_total_mm: float | None = None
    waterway_runoff_risk: str
    drainage_overflow_potential: str
    boom_stress_indicator: str
    boom_fill_pct: float | None = None
    boom_fill_source: str


class RiskFactor(BaseModel):
    """Individual contributing factor inside the environmental risk calculation."""

    key: str
    label: str
    available: bool
    raw_value: str
    normalized_score: float | None = None
    configured_weight: float
    effective_weight: float
    weighted_contribution: float
    source_type: Literal["live", "vision_estimate", "simulated", "unavailable"]


class DataFreshnessInfo(BaseModel):
    """Freshness and provenance metadata for risk outputs."""

    weather_status: Literal["live", "unavailable"]
    weather_source: str
    weather_fetched_at: str
    boom_fill_source: str
    tide_source: str | None = None
    simulation_active: bool


class EnvironmentalRiskAssessment(BaseModel):
    """Overall 0-100 environmental stress assessment with factor breakdown."""

    city: CityId
    overall_score: int = Field(ge=0, le=100)
    category: RiskCategory
    factors: list[RiskFactor]
    missing_inputs: list[str]
    explanation: str
    simulation_active: bool
    freshness: DataFreshnessInfo


class RiskForecastPoint(BaseModel):
    """One hour of the 3-hour environmental risk forecast."""

    horizon: str
    hour_label: str
    predicted_rainfall_mm_hr: float | None = None
    expected_stress_score: int = Field(ge=0, le=100)
    predicted_category: RiskCategory
    boom_overflow_warning: bool
    warning_detail: str | None = None
    observation_type: Literal["weather_forecast", "simulated_projection", "unavailable"]


class ThreeHourRiskForecast(BaseModel):
    """3-hour forward environmental risk projection."""

    city: CityId
    simulation_active: bool
    distinction_note: str
    weather_source: str
    fetched_at: str
    points: list[RiskForecastPoint]


class SimulationConfig(BaseModel):
    """Interactive extreme weather & monsoon simulation settings."""

    city: CityId
    enabled: bool = False
    rainfall_profile: RainfallProfile = "none"
    mumbai_high_tide: bool = False
    simulated_boom_fill_pct: int | None = Field(default=None, ge=0, le=100)
    jaipur_heavy_runoff: bool = False
    updated_at: str | None = None


class SimulationUpdatePayload(BaseModel):
    """Request body to update simulation controls for a city."""

    city: CityId
    enabled: bool = False
    rainfall_profile: RainfallProfile = "none"
    mumbai_high_tide: bool = False
    simulated_boom_fill_pct: int | None = Field(default=None, ge=0, le=100)
    jaipur_heavy_runoff: bool = False


class EnvironmentalAlertView(BaseModel):
    """Environmental alert history entry."""

    id: str
    city: CityId
    severity: Literal["info", "warning", "critical"]
    category: str
    title: str
    detail: str
    risk_score: float
    is_simulated: bool
    source: str
    created_at: str


class EnvironmentalConditionsResponse(BaseModel):
    """Combined current weather and city-specific monitoring response."""

    city: CityId
    weather: WeatherSnapshot
    mumbai: MumbaiEnvironmentalStatus | None = None
    jaipur: JaipurEnvironmentalStatus | None = None
    simulation: SimulationConfig


class EnvironmentalOverviewResponse(BaseModel):
    """Unified dashboard payload combining conditions, risk, 3h forecast, simulation, and alerts."""

    city: CityId
    weather: WeatherSnapshot
    mumbai: MumbaiEnvironmentalStatus | None = None
    jaipur: JaipurEnvironmentalStatus | None = None
    risk: EnvironmentalRiskAssessment
    risk_forecast: ThreeHourRiskForecast
    simulation: SimulationConfig
    alerts: list[EnvironmentalAlertView]
