"""Jaipur-specific inland waterway runoff and drainage monitoring module (non-tidal)."""

from app.modules.environment.schemas import (
    JaipurEnvironmentalStatus,
    WeatherSnapshot,
)


def evaluate_jaipur_environment(
    weather: WeatherSnapshot,
    boom_fill_pct: float | None,
    boom_fill_source: str,
    effective_rainfall_mm_hr: float | None,
    effective_forecast_3h_total_mm: float | None,
    jaipur_heavy_runoff_sim: bool = False,
) -> JaipurEnvironmentalStatus:
    """Assess Jaipur inland canal runoff, drainage overflow, and boom stress (no tides)."""
    rain = effective_rainfall_mm_hr
    forecast_total = effective_forecast_3h_total_mm

    if jaipur_heavy_runoff_sim or (rain is not None and rain >= 25.0):
        runoff_risk = "HIGH — Rapid urban stormwater runoff across impervious nallahs"
    elif rain is not None and rain >= 8.0:
        runoff_risk = "MODERATE — Active catchment runoff"
    elif rain is not None:
        runoff_risk = "LOW — Dry or light baseflow conditions"
    else:
        runoff_risk = "UNAVAILABLE — Live weather data unreachable"

    if (
        (jaipur_heavy_runoff_sim and (rain or 0.0) >= 20.0)
        or (forecast_total is not None and forecast_total >= 45.0)
    ):
        overflow_potential = "HIGH — Potential stormwater drain & weir surcharging"
    elif forecast_total is not None and forecast_total >= 15.0:
        overflow_potential = "MODERATE — Watch Amanishah & Dravyavati weirs"
    elif weather.status == "unavailable" and forecast_total is None:
        overflow_potential = "UNAVAILABLE — Forecast data unreachable"
    else:
        overflow_potential = "LOW — Within channel capacity"

    if boom_fill_pct is None:
        boom_stress = "Unmeasured (awaiting real camera/sensor input)"
    elif boom_fill_pct >= 80.0:
        boom_stress = f"CRITICAL — {boom_fill_pct:.0f}% retention load"
    elif boom_fill_pct >= 55.0:
        boom_stress = f"ELEVATED — {boom_fill_pct:.0f}% retention load"
    else:
        boom_stress = f"NOMINAL — {boom_fill_pct:.0f}% retention load"

    return JaipurEnvironmentalStatus(
        rainfall_intensity_mm_hr=rain,
        forecast_3h_total_mm=forecast_total,
        waterway_runoff_risk=runoff_risk,
        drainage_overflow_potential=overflow_potential,
        boom_stress_indicator=boom_stress,
        boom_fill_pct=boom_fill_pct,
        boom_fill_source=boom_fill_source,
    )
