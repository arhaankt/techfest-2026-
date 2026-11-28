"""Configurable Python environmental risk calculation engine (0-100 scale)."""

from __future__ import annotations

from dataclasses import dataclass

from app.modules.environment.schemas import (
    CityId,
    DataFreshnessInfo,
    EnvironmentalRiskAssessment,
    RiskCategory,
    RiskFactor,
    RiskForecastPoint,
    SimulationConfig,
    ThreeHourRiskForecast,
    TidalObservation,
    WeatherSnapshot,
)


@dataclass(frozen=True)
class MumbaiRiskWeights:
    """Documented risk weights for coastal Mumbai."""

    rainfall_intensity: float = 0.30
    forecast_precipitation: float = 0.25
    boom_fill: float = 0.25
    tidal_stress: float = 0.20


@dataclass(frozen=True)
class JaipurRiskWeights:
    """Documented risk weights for inland Jaipur."""

    rainfall_intensity: float = 0.35
    forecast_precipitation: float = 0.25
    runoff_indicator: float = 0.20
    boom_fill: float = 0.20


MUMBAI_WEIGHTS = MumbaiRiskWeights()
JAIPUR_WEIGHTS = JaipurRiskWeights()


def classify_risk_score(score: int | float) -> RiskCategory:
    """Map numeric 0-100 environmental stress score to required category."""
    if score < 25:
        return "LOW"
    if score < 50:
        return "MODERATE"
    if score < 75:
        return "HIGH"
    return "CRITICAL"


def _scale_rainfall(mm_hr: float) -> float:
    """Scale rainfall intensity (0 to 50+ mm/hr) to 0-100 stress."""
    return min(100.0, max(0.0, (mm_hr / 50.0) * 100.0))


def _scale_forecast_precip(peak_mm_hr: float) -> float:
    """Scale 3h peak hourly precipitation (0 to 50+ mm/hr) to 0-100 stress."""
    return min(100.0, max(0.0, (peak_mm_hr / 50.0) * 100.0))


def _scale_jaipur_runoff(
    rain_mm_hr: float | None,
    forecast_total_3h: float | None,
    heavy_runoff_sim: bool,
) -> float | None:
    if heavy_runoff_sim:
        base = 75.0
        extra = min(25.0, ((rain_mm_hr or 0.0) / 50.0) * 25.0)
        return round(min(100.0, base + extra), 1)
    if rain_mm_hr is None and forecast_total_3h is None:
        return None
    r_component = min(60.0, ((rain_mm_hr or 0.0) / 40.0) * 60.0)
    f_component = min(40.0, ((forecast_total_3h or 0.0) / 60.0) * 40.0)
    return round(min(100.0, r_component + f_component), 1)


def _normalize_factors(
    raw_factors: list[tuple[str, str, bool, str, float | None, float, str]],
) -> tuple[int, list[RiskFactor], list[str]]:
    """Compute re-normalized score across available factors without fabricating missing inputs."""
    active_weight_sum = sum(cfg_w for _, _, avail, _, score, cfg_w, _ in raw_factors if avail and score is not None)
    missing_inputs: list[str] = [label for _, label, avail, _, _, _, _ in raw_factors if not avail]

    factors: list[RiskFactor] = []
    total_score = 0.0

    for key, label, avail, raw_val, norm_score, cfg_w, src_type in raw_factors:
        if avail and norm_score is not None and active_weight_sum > 0:
            eff_w = cfg_w / active_weight_sum
            contrib = norm_score * eff_w
            total_score += contrib
        else:
            eff_w = 0.0
            contrib = 0.0

        factors.append(
            RiskFactor(
                key=key,
                label=label,
                available=avail,
                raw_value=raw_val,
                normalized_score=round(norm_score, 1) if norm_score is not None else None,
                configured_weight=round(cfg_w, 2),
                effective_weight=round(eff_w, 3),
                weighted_contribution=round(contrib, 1),
                source_type=src_type,  # type: ignore[arg-type]
            )
        )

    final_score = int(round(min(100.0, max(0.0, total_score))))
    return final_score, factors, missing_inputs


def calculate_environmental_risk(
    city: CityId,
    weather: WeatherSnapshot,
    tidal: TidalObservation | None,
    boom_fill_pct: float | None,
    boom_fill_source: str,
    simulation: SimulationConfig,
    effective_rainfall_mm_hr: float | None,
    effective_forecast_points: list[float | None],
) -> EnvironmentalRiskAssessment:
    """Compute 0-100 environmental risk score with transparent weights and freshness."""
    sim_active = simulation.enabled
    rain_available = effective_rainfall_mm_hr is not None
    rain_score = _scale_rainfall(effective_rainfall_mm_hr) if effective_rainfall_mm_hr is not None else None
    rain_source = "simulated" if (sim_active and simulation.rainfall_profile != "none") else ("live" if weather.status == "live" else "unavailable")

    valid_forecasts = [v for v in effective_forecast_points if v is not None]
    peak_forecast = max(valid_forecasts) if valid_forecasts else None
    forecast_total = sum(valid_forecasts) if valid_forecasts else None
    forecast_available = peak_forecast is not None
    forecast_score = _scale_forecast_precip(peak_forecast) if peak_forecast is not None else None
    forecast_source = "simulated" if (sim_active and simulation.rainfall_profile != "none") else ("live" if weather.status == "live" and forecast_available else "unavailable")

    boom_available = boom_fill_pct is not None
    boom_source_type = (
        "simulated"
        if (sim_active and simulation.simulated_boom_fill_pct is not None)
        else ("vision_estimate" if boom_available else "unavailable")
    )

    if city == "mumbai":
        tide_available = bool(tidal and tidal.available and tidal.tidal_stress_score is not None)
        tide_source_type = (
            "simulated"
            if (tidal and tidal.simulated)
            else ("live" if tide_available else "unavailable")
        )
        tide_raw = (
            f"{tidal.tide_height_m:.1f}m ({tidal.state})"
            if (tidal and tidal.available and tidal.tide_height_m is not None)
            else "Unavailable (no verified tide provider)"
        )
        raw_factors = [
            (
                "rainfall_intensity",
                "Current Rainfall Intensity",
                rain_available,
                f"{effective_rainfall_mm_hr:.1f} mm/hr" if rain_available else "Unavailable",
                rain_score,
                MUMBAI_WEIGHTS.rainfall_intensity,
                rain_source,
            ),
            (
                "forecast_precipitation",
                "3-Hour Forecast Peak",
                forecast_available,
                f"{peak_forecast:.1f} mm/hr" if forecast_available else "Unavailable",
                forecast_score,
                MUMBAI_WEIGHTS.forecast_precipitation,
                forecast_source,
            ),
            (
                "boom_fill",
                "Boom Fill Level",
                boom_available,
                f"{boom_fill_pct:.1f}%" if boom_available else "Unavailable (no live sensor/CV fill)",
                boom_fill_pct,
                MUMBAI_WEIGHTS.boom_fill,
                boom_source_type,
            ),
            (
                "tidal_stress",
                "Coastal Tidal Stress",
                tide_available,
                tide_raw,
                tidal.tidal_stress_score if (tidal and tide_available) else None,
                MUMBAI_WEIGHTS.tidal_stress,
                tide_source_type,
            ),
        ]
        tide_source_label = tidal.provider_name if tidal else "Unconfigured"
    else:
        runoff_score = _scale_jaipur_runoff(
            effective_rainfall_mm_hr,
            forecast_total,
            sim_active and simulation.jaipur_heavy_runoff,
        )
        runoff_available = runoff_score is not None
        runoff_source = (
            "simulated"
            if (sim_active and (simulation.jaipur_heavy_runoff or simulation.rainfall_profile != "none"))
            else ("live" if runoff_available else "unavailable")
        )
        raw_factors = [
            (
                "rainfall_intensity",
                "Current Rainfall Intensity",
                rain_available,
                f"{effective_rainfall_mm_hr:.1f} mm/hr" if rain_available else "Unavailable",
                rain_score,
                JAIPUR_WEIGHTS.rainfall_intensity,
                rain_source,
            ),
            (
                "forecast_precipitation",
                "3-Hour Forecast Peak",
                forecast_available,
                f"{peak_forecast:.1f} mm/hr" if forecast_available else "Unavailable",
                forecast_score,
                JAIPUR_WEIGHTS.forecast_precipitation,
                forecast_source,
            ),
            (
                "runoff_indicator",
                "Inland Waterway Runoff",
                runoff_available,
                f"Index {runoff_score:.0f}/100" if runoff_available and runoff_score is not None else "Unavailable",
                runoff_score,
                JAIPUR_WEIGHTS.runoff_indicator,
                runoff_source,
            ),
            (
                "boom_fill",
                "Boom Fill Level",
                boom_available,
                f"{boom_fill_pct:.1f}%" if boom_available else "Unavailable (no live sensor/CV fill)",
                boom_fill_pct,
                JAIPUR_WEIGHTS.boom_fill,
                boom_source_type,
            ),
        ]
        tide_source_label = None

    overall_score, factors, missing_inputs = _normalize_factors(raw_factors)
    category = classify_risk_score(overall_score)

    active_names = [f.label for f in factors if f.available]
    if not active_names:
        explanation = (
            "No live weather, sensor, or simulated inputs were available to score risk; "
            "defaulting safely to 0 without fabricating telemetry."
        )
    else:
        mode_prefix = "SIMULATION MODE: " if sim_active else ""
        missing_note = (
            f" Excluded unavailable inputs (weights re-normalized): {', '.join(missing_inputs)}."
            if missing_inputs
            else ""
        )
        explanation = (
            f"{mode_prefix}Computed {category} ({overall_score}/100) for {city.title()} "
            f"using {', '.join(active_names)}.{missing_note}"
        )

    return EnvironmentalRiskAssessment(
        city=city,
        overall_score=overall_score,
        category=category,
        factors=factors,
        missing_inputs=missing_inputs,
        explanation=explanation,
        simulation_active=sim_active,
        freshness=DataFreshnessInfo(
            weather_status=weather.status,
            weather_source=weather.source,
            weather_fetched_at=weather.fetched_at,
            boom_fill_source=boom_fill_source,
            tide_source=tide_source_label,
            simulation_active=sim_active,
        ),
    )


def build_three_hour_risk_forecast(
    city: CityId,
    weather: WeatherSnapshot,
    tidal: TidalObservation | None,
    boom_fill_pct: float | None,
    simulation: SimulationConfig,
    hourly_rainfall_series: list[tuple[str, float | None]],
) -> ThreeHourRiskForecast:
    """Build 3-hour environmental stress forecast from Open-Meteo or simulation inputs."""
    sim_active = simulation.enabled
    points: list[RiskForecastPoint] = []

    for idx, (hour_label, rain_mm) in enumerate(hourly_rainfall_series[:3], start=1):
        horizon = f"+{idx}h"
        if rain_mm is None and not sim_active:
            points.append(
                RiskForecastPoint(
                    horizon=horizon,
                    hour_label=hour_label,
                    predicted_rainfall_mm_hr=None,
                    expected_stress_score=0,
                    predicted_category="LOW",
                    boom_overflow_warning=False,
                    warning_detail="Weather forecast unavailable",
                    observation_type="unavailable",
                )
            )
            continue

        effective_rain = rain_mm or 0.0
        # Compound boom stress gently over the 3-hour horizon if fill is known
        projected_fill = (
            min(100.0, boom_fill_pct + (idx * 3.0 if effective_rain >= 15.0 else idx * 0.5))
            if boom_fill_pct is not None
            else None
        )

        # Evaluate slice risk using the exact same risk engine rules
        slice_risk = calculate_environmental_risk(
            city=city,
            weather=weather,
            tidal=tidal,
            boom_fill_pct=projected_fill,
            boom_fill_source="projected",
            simulation=simulation,
            effective_rainfall_mm_hr=effective_rain,
            effective_forecast_points=[effective_rain],
        )

        overflow_warn = (
            slice_risk.overall_score >= 70
            or (projected_fill is not None and projected_fill >= 85.0)
            or effective_rain >= 30.0
        )
        warning_detail = None
        if overflow_warn:
            if city == "mumbai" and tidal and tidal.available and (tidal.tidal_stress_score or 0.0) >= 70.0:
                warning_detail = "Potential boom overflow & tidal backflush risk"
            else:
                warning_detail = "Potential boom overflow / high runoff surge"

        obs_type = (
            "simulated_projection"
            if (sim_active and (simulation.rainfall_profile != "none" or simulation.jaipur_heavy_runoff or simulation.mumbai_high_tide))
            else "weather_forecast"
        )

        points.append(
            RiskForecastPoint(
                horizon=horizon,
                hour_label=hour_label,
                predicted_rainfall_mm_hr=round(effective_rain, 1),
                expected_stress_score=slice_risk.overall_score,
                predicted_category=slice_risk.category,
                boom_overflow_warning=overflow_warn,
                warning_detail=warning_detail,
                observation_type=obs_type,
            )
        )

    return ThreeHourRiskForecast(
        city=city,
        simulation_active=sim_active,
        distinction_note=(
            "Hourly projections use Open-Meteo numerical weather forecasts (or user-enabled simulation), "
            "not measured physical gauge observations. No unvalidated scientific accuracy is claimed."
        ),
        weather_source=weather.source,
        fetched_at=weather.fetched_at,
        points=points,
    )
