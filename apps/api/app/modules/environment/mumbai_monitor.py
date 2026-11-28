"""Mumbai-specific coastal and tidal environmental monitoring module."""

from app.modules.environment.schemas import (
    MumbaiEnvironmentalStatus,
    TidalObservation,
    WeatherSnapshot,
)


def evaluate_mumbai_environment(
    weather: WeatherSnapshot,
    tidal: TidalObservation,
    boom_fill_pct: float | None,
    boom_fill_source: str,
    effective_rainfall_mm_hr: float | None,
    effective_forecast_3h_total_mm: float | None,
) -> MumbaiEnvironmentalStatus:
    """Assess Mumbai coastal outfall, rainfall, boom fill, and tidal backflush risk."""
    rain = effective_rainfall_mm_hr
    forecast_total = effective_forecast_3h_total_mm

    if not tidal.available:
        coastal_risk = "Unassessed (No verified tide provider configured)"
    elif (tidal.tidal_stress_score or 0.0) >= 75.0:
        coastal_risk = "Elevated Coastal Surge / High-Tide Window (Simulated)" if tidal.simulated else "Elevated Coastal Surge"
    else:
        coastal_risk = "Moderate Coastal Tide"

    if (
        (rain is not None and rain >= 30.0)
        and tidal.available
        and (tidal.tidal_stress_score or 0.0) >= 70.0
    ):
        backflush_risk = "CRITICAL — Heavy runoff coinciding with high tide (backflush risk)"
    elif (rain is not None and rain >= 20.0) or (boom_fill_pct is not None and boom_fill_pct >= 80.0):
        backflush_risk = "HIGH — Elevated outfall volume or boom retention load"
    elif rain is not None and rain >= 5.0:
        backflush_risk = "MODERATE — Active wet-weather drainage"
    elif weather.status == "unavailable" and rain is None:
        backflush_risk = "UNAVAILABLE — Live weather data unreachable"
    else:
        backflush_risk = "LOW — Nominal coastal drainage"

    return MumbaiEnvironmentalStatus(
        rainfall_intensity_mm_hr=rain,
        forecast_3h_total_mm=forecast_total,
        boom_fill_pct=boom_fill_pct,
        boom_fill_source=boom_fill_source,
        coastal_tidal_risk=coastal_risk,
        overflow_backflush_risk=backflush_risk,
        tidal=tidal,
    )
