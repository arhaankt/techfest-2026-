"""FastAPI routes for Stage 4 Environmental Intelligence, Weather, Risk, and Simulation."""

from functools import lru_cache

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.environment.schemas import (
    CityId,
    EnvironmentalAlertView,
    EnvironmentalConditionsResponse,
    EnvironmentalOverviewResponse,
    EnvironmentalRiskAssessment,
    SimulationConfig,
    SimulationUpdatePayload,
    ThreeHourRiskForecast,
    WeatherSnapshot,
)
from app.modules.environment.service import (
    build_conditions_only,
    build_environment_overview,
    build_risk_forecast_only,
    build_risk_only,
    get_simulation_config,
    list_environmental_alerts,
    update_simulation_config,
)
from app.modules.environment.weather_client import OpenMeteoWeatherClient

router = APIRouter(prefix="/environment", tags=["environment"])


@lru_cache
def _cached_weather_client(base_url: str, ttl: int, timeout: int) -> OpenMeteoWeatherClient:
    del base_url, ttl, timeout
    return OpenMeteoWeatherClient(get_settings())


def get_weather_client(settings: Settings = Depends(get_settings)) -> OpenMeteoWeatherClient:
    return _cached_weather_client(
        settings.open_meteo_base_url,
        settings.weather_cache_ttl_seconds,
        settings.weather_timeout_seconds,
    )


@router.get(
    "/overview",
    response_model=EnvironmentalOverviewResponse,
    summary="Combined live weather, city monitor, risk, 3h forecast, simulation, and alerts",
)
def read_environment_overview(
    city: CityId = Query(default="mumbai"),
    refresh: bool = Query(default=False, description="Bypass Open-Meteo TTL cache"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> EnvironmentalOverviewResponse:
    return build_environment_overview(
        db=db,
        settings=settings,
        weather_client=weather_client,
        city=city,
        force_weather_refresh=refresh,
    )


@router.get(
    "/conditions",
    response_model=EnvironmentalConditionsResponse,
    summary="Current Open-Meteo weather and city-specific environmental monitoring",
)
def read_current_conditions(
    city: CityId = Query(default="mumbai"),
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> EnvironmentalConditionsResponse:
    return build_conditions_only(
        db=db,
        settings=settings,
        weather_client=weather_client,
        city=city,
        force_refresh=refresh,
    )


@router.get(
    "/forecast",
    response_model=WeatherSnapshot,
    summary="Open-Meteo current weather and 3-hour precipitation forecast",
)
def read_weather_forecast(
    city: CityId = Query(default="mumbai"),
    refresh: bool = Query(default=False),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> WeatherSnapshot:
    return weather_client.get_weather(city, force_refresh=refresh)


@router.get(
    "/risk",
    response_model=EnvironmentalRiskAssessment,
    summary="Environmental stress score (0-100) and contributing factors",
)
def read_environmental_risk(
    city: CityId = Query(default="mumbai"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> EnvironmentalRiskAssessment:
    return build_risk_only(db=db, settings=settings, weather_client=weather_client, city=city)


@router.get(
    "/risk-forecast",
    response_model=ThreeHourRiskForecast,
    summary="3-hour environmental risk forecast with overflow warnings",
)
def read_three_hour_risk_forecast(
    city: CityId = Query(default="mumbai"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> ThreeHourRiskForecast:
    return build_risk_forecast_only(
        db=db,
        settings=settings,
        weather_client=weather_client,
        city=city,
    )


@router.get(
    "/simulation",
    response_model=SimulationConfig,
    summary="Get active monsoon and extreme-weather simulation state",
)
def read_simulation_state(
    city: CityId = Query(default="mumbai"),
    db: Session = Depends(get_db),
) -> SimulationConfig:
    return get_simulation_config(db, city)


@router.post(
    "/simulation",
    response_model=EnvironmentalOverviewResponse,
    summary="Update monsoon/extreme-weather simulation controls",
)
def write_simulation_state(
    payload: SimulationUpdatePayload,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    weather_client: OpenMeteoWeatherClient = Depends(get_weather_client),
) -> EnvironmentalOverviewResponse:
    return update_simulation_config(
        db=db,
        settings=settings,
        weather_client=weather_client,
        payload=payload,
    )


@router.get(
    "/alerts",
    response_model=list[EnvironmentalAlertView],
    summary="Environmental alert history",
)
def read_environmental_alerts(
    city: CityId | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[EnvironmentalAlertView]:
    return list_environmental_alerts(db=db, city=city, limit=limit)
