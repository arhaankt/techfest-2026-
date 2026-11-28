"""Orchestration and SQLite persistence for Stage 4 Environmental Intelligence."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.environment.jaipur_monitor import evaluate_jaipur_environment
from app.modules.environment.models import (
    EnvironmentalAlertRecord,
    SimulationConfigRecord,
)
from app.modules.environment.mumbai_monitor import evaluate_mumbai_environment
from app.modules.environment.risk_engine import (
    build_three_hour_risk_forecast,
    calculate_environmental_risk,
)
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
from app.modules.environment.tide_provider import resolve_mumbai_tide_provider
from app.modules.environment.weather_client import CITY_COORDINATES, OpenMeteoWeatherClient
from app.modules.vision.models import DetectionAnalysisRecord

SIMULATED_RAINFALL_PROFILES: dict[str, tuple[float, list[float]]] = {
    "heavy_rain": (28.0, [32.0, 36.0, 24.0]),
    "extreme_rain": (62.0, [68.0, 74.0, 52.0]),
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_simulation_config(db: Session, city: CityId) -> SimulationConfig:
    """Load persisted simulation config for the given city (defaults to disabled)."""
    record = db.get(SimulationConfigRecord, city)
    if record is None:
        return SimulationConfig(city=city, enabled=False)

    return SimulationConfig(
        city=city,
        enabled=record.enabled,
        rainfall_profile=record.rainfall_profile,  # type: ignore[arg-type]
        mumbai_high_tide=record.mumbai_high_tide if city == "mumbai" else False,
        simulated_boom_fill_pct=record.simulated_boom_fill_pct,
        jaipur_heavy_runoff=record.jaipur_heavy_runoff if city == "jaipur" else False,
        updated_at=record.updated_at,
    )


def _record_alert(
    db: Session,
    city: CityId,
    severity: str,
    category: str,
    title: str,
    detail: str,
    risk_score: float,
    is_simulated: bool,
    source: str,
) -> None:
    db.add(
        EnvironmentalAlertRecord(
            id=f"ENV-{uuid.uuid4().hex[:8].upper()}",
            city=city,
            severity=severity,
            category=category,
            title=title,
            detail=detail,
            risk_score=risk_score,
            is_simulated=is_simulated,
            source=source,
            created_at=_utc_now_iso(),
        )
    )


def _get_real_cv_boom_fill(db: Session, city: CityId) -> tuple[float | None, str]:
    """Read latest real CV 2D ROI coverage estimate for city booms if any exists."""
    prefix = "M" if city == "mumbai" else "J"
    rows = db.scalars(
        select(DetectionAnalysisRecord)
        .order_by(DetectionAnalysisRecord.analyzed_at.desc())
        .limit(20)
    ).all()
    for row in rows:
        if not row.boom_id or not row.boom_id.upper().startswith(prefix):
            continue
        try:
            boom_fill = json.loads(row.boom_fill_json)
            pct = boom_fill.get("estimated_surface_coverage_pct")
            if pct is not None:
                return float(pct), f"CV 2D ROI estimate ({row.boom_id}, {row.id})"
        except (ValueError, TypeError):
            continue
    return None, "Unavailable (no real boom sensor or CV weights estimate)"


def _resolve_effective_inputs(
    db: Session,
    settings: Settings,
    city: CityId,
    weather: WeatherSnapshot,
    simulation: SimulationConfig,
) -> tuple[
    float | None,
    list[float | None],
    list[tuple[str, float | None]],
    float | None,
    str,
]:
    """Determine live vs simulated inputs without silently fabricating live weather."""
    real_rain = weather.current.precipitation_mm_hr if weather.current else None
    real_3h_values: list[float | None] = [pt.precipitation_mm for pt in weather.hourly_next_3h[:3]]
    real_3h_series: list[tuple[str, float | None]] = [
        (pt.hour_label, pt.precipitation_mm) for pt in weather.hourly_next_3h[:3]
    ]
    while len(real_3h_series) < 3:
        idx = len(real_3h_series) + 1
        real_3h_series.append((f"+{idx}h", None))
        real_3h_values.append(None)

    real_boom_fill, real_boom_source = _get_real_cv_boom_fill(db, city)

    if not simulation.enabled:
        return real_rain, real_3h_values, real_3h_series, real_boom_fill, real_boom_source

    if simulation.rainfall_profile in SIMULATED_RAINFALL_PROFILES:
        sim_rain, sim_3h = SIMULATED_RAINFALL_PROFILES[simulation.rainfall_profile]
        eff_rain: float | None = sim_rain
        eff_3h_values: list[float | None] = [float(v) for v in sim_3h]
        eff_3h_series = [
            (real_3h_series[i][0], float(sim_3h[i])) for i in range(3)
        ]
    else:
        eff_rain = real_rain
        eff_3h_values = real_3h_values
        eff_3h_series = real_3h_series

    if simulation.simulated_boom_fill_pct is not None:
        eff_boom: float | None = float(simulation.simulated_boom_fill_pct)
        eff_boom_source = "Simulated boom fill override"
    else:
        eff_boom = real_boom_fill
        eff_boom_source = real_boom_source

    _ = settings
    return eff_rain, eff_3h_values, eff_3h_series, eff_boom, eff_boom_source


def build_environment_overview(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    city: CityId,
    force_weather_refresh: bool = False,
) -> EnvironmentalOverviewResponse:
    """Compute complete Stage 4 environmental overview for Mumbai or Jaipur."""
    weather = weather_client.get_weather(city, force_refresh=force_weather_refresh)
    simulation = get_simulation_config(db, city)

    (
        eff_rain,
        eff_3h_values,
        eff_3h_series,
        eff_boom,
        eff_boom_source,
    ) = _resolve_effective_inputs(db, settings, city, weather, simulation)

    valid_3h = [v for v in eff_3h_values if v is not None]
    forecast_3h_total = round(sum(valid_3h), 2) if valid_3h else None

    mumbai_status = None
    jaipur_status = None
    tidal = None

    if city == "mumbai":
        coords = CITY_COORDINATES["mumbai"]
        tide_provider = resolve_mumbai_tide_provider(
            settings,
            simulate_high_tide=simulation.enabled and simulation.mumbai_high_tide,
        )
        tidal = tide_provider.get_mumbai_tide(coords.lat, coords.lng)
        mumbai_status = evaluate_mumbai_environment(
            weather=weather,
            tidal=tidal,
            boom_fill_pct=eff_boom,
            boom_fill_source=eff_boom_source,
            effective_rainfall_mm_hr=eff_rain,
            effective_forecast_3h_total_mm=forecast_3h_total,
        )
    else:
        jaipur_status = evaluate_jaipur_environment(
            weather=weather,
            boom_fill_pct=eff_boom,
            boom_fill_source=eff_boom_source,
            effective_rainfall_mm_hr=eff_rain,
            effective_forecast_3h_total_mm=forecast_3h_total,
            jaipur_heavy_runoff_sim=simulation.enabled and simulation.jaipur_heavy_runoff,
        )

    risk = calculate_environmental_risk(
        city=city,
        weather=weather,
        tidal=tidal,
        boom_fill_pct=eff_boom,
        boom_fill_source=eff_boom_source,
        simulation=simulation,
        effective_rainfall_mm_hr=eff_rain,
        effective_forecast_points=eff_3h_values,
    )

    risk_forecast = build_three_hour_risk_forecast(
        city=city,
        weather=weather,
        tidal=tidal,
        boom_fill_pct=eff_boom,
        simulation=simulation,
        hourly_rainfall_series=eff_3h_series,
    )

    alerts = list_environmental_alerts(db, city=city, limit=15)

    if risk.category in {"HIGH", "CRITICAL"} and any(f.available for f in risk.factors):
        provenance = "SIMULATED" if risk.simulation_active else "LIVE"
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"env_risk:{city}:{risk.category}:{provenance.lower()}",
            event_type="environmental_risk",
            severity="CRITICAL" if risk.category == "CRITICAL" else "HIGH",
            city=city,
            asset_id=None,
            title=f"{risk.category} Environmental Risk — {city.title()}",
            measured_or_estimated_value=f"{risk.overall_score}/100 ({risk.category})",
            data_provenance=provenance,  # type: ignore[arg-type]
            source="Stage 4 Environmental Risk Engine",
            explanation=risk.explanation,
            recommended_action=(
                "Monitor waterway overflow risk and verify boom retention capacity; review Field PWA submissions."
            ),
            event_timestamp=weather.fetched_at,
        )

    return EnvironmentalOverviewResponse(
        city=city,
        weather=weather,
        mumbai=mumbai_status,
        jaipur=jaipur_status,
        risk=risk,
        risk_forecast=risk_forecast,
        simulation=simulation,
        alerts=alerts,
    )


def update_simulation_config(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    payload: SimulationUpdatePayload,
) -> EnvironmentalOverviewResponse:
    """Persist simulation controls, log simulated alerts when enabled, and return fresh overview."""
    now = _utc_now_iso()
    record = db.get(SimulationConfigRecord, payload.city)

    # Enforce inland Jaipur never sets mumbai_high_tide
    mumbai_tide_flag = payload.mumbai_high_tide if payload.city == "mumbai" else False
    jaipur_runoff_flag = payload.jaipur_heavy_runoff if payload.city == "jaipur" else False

    if record is None:
        record = SimulationConfigRecord(
            city=payload.city,
            enabled=payload.enabled,
            rainfall_profile=payload.rainfall_profile,
            mumbai_high_tide=mumbai_tide_flag,
            simulated_boom_fill_pct=payload.simulated_boom_fill_pct,
            jaipur_heavy_runoff=jaipur_runoff_flag,
            updated_at=now,
        )
        db.add(record)
    else:
        record.enabled = payload.enabled
        record.rainfall_profile = payload.rainfall_profile
        record.mumbai_high_tide = mumbai_tide_flag
        record.simulated_boom_fill_pct = payload.simulated_boom_fill_pct
        record.jaipur_heavy_runoff = jaipur_runoff_flag
        record.updated_at = now

    db.commit()

    overview = build_environment_overview(db, settings, weather_client, payload.city)

    if payload.enabled:
        active_flags: list[str] = []
        if payload.rainfall_profile != "none":
            active_flags.append(payload.rainfall_profile.replace("_", " "))
        if mumbai_tide_flag:
            active_flags.append("Mumbai high tide")
        if jaipur_runoff_flag:
            active_flags.append("Jaipur heavy runoff")
        if payload.simulated_boom_fill_pct is not None:
            active_flags.append(f"boom fill {payload.simulated_boom_fill_pct}%")

        summary = ", ".join(active_flags) if active_flags else "custom profile"
        severity = (
            "critical"
            if overview.risk.category == "CRITICAL"
            else ("warning" if overview.risk.category in {"HIGH", "MODERATE"} else "info")
        )
        _record_alert(
            db=db,
            city=payload.city,
            severity=severity,
            category="simulation",
            title=f"[SIMULATED] {overview.risk.category} Environmental Stress ({overview.risk.overall_score}/100)",
            detail=f"Simulation Mode enabled ({summary}). {overview.risk.explanation}",
            risk_score=float(overview.risk.overall_score),
            is_simulated=True,
            source="TideLoop Simulation Engine",
        )
        db.commit()
        overview = overview.model_copy(
            update={"alerts": list_environmental_alerts(db, city=payload.city, limit=15)}
        )

    return overview


def list_environmental_alerts(
    db: Session,
    city: CityId | None = None,
    limit: int = 20,
) -> list[EnvironmentalAlertView]:
    """Fetch persisted environmental alert history from SQLite."""
    stmt = select(EnvironmentalAlertRecord).order_by(
        EnvironmentalAlertRecord.created_at.desc()
    )
    if city:
        stmt = stmt.where(EnvironmentalAlertRecord.city == city)
    stmt = stmt.limit(limit)
    rows = db.scalars(stmt).all()
    return [
        EnvironmentalAlertView(
            id=row.id,
            city=row.city,  # type: ignore[arg-type]
            severity=row.severity,  # type: ignore[arg-type]
            category=row.category,
            title=row.title,
            detail=row.detail,
            risk_score=row.risk_score,
            is_simulated=row.is_simulated,
            source=row.source,
            created_at=row.created_at,
        )
        for row in rows
    ]


def build_conditions_only(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    city: CityId,
    force_refresh: bool = False,
) -> EnvironmentalConditionsResponse:
    overview = build_environment_overview(db, settings, weather_client, city, force_refresh)
    return EnvironmentalConditionsResponse(
        city=overview.city,
        weather=overview.weather,
        mumbai=overview.mumbai,
        jaipur=overview.jaipur,
        simulation=overview.simulation,
    )


def build_risk_only(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    city: CityId,
) -> EnvironmentalRiskAssessment:
    return build_environment_overview(db, settings, weather_client, city).risk


def build_risk_forecast_only(
    db: Session,
    settings: Settings,
    weather_client: OpenMeteoWeatherClient,
    city: CityId,
) -> ThreeHourRiskForecast:
    return build_environment_overview(db, settings, weather_client, city).risk_forecast
