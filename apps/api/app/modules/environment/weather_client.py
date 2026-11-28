"""Open-Meteo live weather integration with TTL caching and honest failure handling."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import Settings
from app.modules.environment.schemas import (
    CityId,
    CurrentWeatherObservation,
    HourlyWeatherPoint,
    LocationCoordinates,
    WeatherSnapshot,
)

CITY_COORDINATES: dict[CityId, LocationCoordinates] = {
    "mumbai": LocationCoordinates(
        city="mumbai",
        label="Mumbai — Mithi / Mahim Basin",
        lat=19.0715,
        lng=72.8665,
        timezone="Asia/Kolkata",
    ),
    "jaipur": LocationCoordinates(
        city="jaipur",
        label="Jaipur — Amanishah / Dravyavati Basin",
        lat=26.9124,
        lng=75.7873,
        timezone="Asia/Kolkata",
    ),
}

WMO_WEATHER_LABELS: dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    61: "Slight Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    71: "Slight Snow",
    80: "Slight Rain Showers",
    81: "Moderate Rain Showers",
    82: "Violent Rain Showers",
    95: "Thunderstorm",
    96: "Thunderstorm with Hail",
    99: "Severe Thunderstorm with Hail",
}


def decode_wmo_code(code: int | None) -> str:
    if code is None:
        return "Unavailable"
    return WMO_WEATHER_LABELS.get(code, f"WMO Code {code}")


class OpenMeteoWeatherClient:
    """Backend-only Open-Meteo Forecast API client with in-memory TTL cache."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._cache: dict[CityId, tuple[float, WeatherSnapshot]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def get_weather(self, city: CityId, force_refresh: bool = False) -> WeatherSnapshot:
        """Fetch current weather and next 3 hourly forecast points from Open-Meteo."""
        now_mono = time.monotonic()
        ttl = max(0, self._settings.weather_cache_ttl_seconds)

        if not force_refresh and city in self._cache:
            cached_at_mono, cached_snapshot = self._cache[city]
            if now_mono - cached_at_mono < ttl:
                return cached_snapshot.model_copy(update={"cache_hit": True})

        coords = CITY_COORDINATES[city]
        fetched_at = datetime.now(timezone.utc).isoformat()
        params = {
            "latitude": coords.lat,
            "longitude": coords.lng,
            "current": "temperature_2m,precipitation,rain,weather_code,wind_speed_10m",
            "hourly": "precipitation,rain,weather_code,wind_speed_10m",
            "forecast_days": 2,
            "timezone": coords.timezone,
        }

        try:
            with httpx.Client(timeout=float(self._settings.weather_timeout_seconds)) as client:
                response = client.get(self._settings.open_meteo_base_url, params=params)
                response.raise_for_status()
                raw = response.json()
            snapshot = self._parse_open_meteo_payload(raw, coords, fetched_at)
            self._cache[city] = (now_mono, snapshot)
            return snapshot
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            return WeatherSnapshot(
                status="unavailable",
                source="Open-Meteo Forecast API (unavailable)",
                cache_hit=False,
                fetched_at=fetched_at,
                coordinates=coords,
                current=None,
                hourly_next_3h=[],
                warnings=[],
                error_detail=f"Live weather fetch failed ({type(exc).__name__}): {exc}",
            )

    @staticmethod
    def _parse_open_meteo_payload(
        raw: dict[str, Any],
        coords: LocationCoordinates,
        fetched_at: str,
    ) -> WeatherSnapshot:
        current_raw = raw.get("current") or {}
        if not current_raw:
            raise ValueError("Missing 'current' block in Open-Meteo response.")

        weather_code = (
            int(current_raw["weather_code"])
            if current_raw.get("weather_code") is not None
            else None
        )
        rain_val = float(current_raw.get("rain") or 0.0)
        precip_val = float(current_raw.get("precipitation") or rain_val)
        wind_val = float(current_raw.get("wind_speed_10m") or 0.0)
        temp_val = (
            float(current_raw["temperature_2m"])
            if current_raw.get("temperature_2m") is not None
            else None
        )
        current_time = current_raw.get("time")

        current = CurrentWeatherObservation(
            temperature_c=temp_val,
            rainfall_mm_hr=round(rain_val, 2),
            precipitation_mm_hr=round(precip_val, 2),
            wind_speed_kmh=round(wind_val, 1),
            weather_code=weather_code,
            weather_label=decode_wmo_code(weather_code),
            observation_time=str(current_time) if current_time else None,
        )

        hourly_raw = raw.get("hourly") or {}
        times: list[str] = list(hourly_raw.get("time") or [])
        precips: list[Any] = list(hourly_raw.get("precipitation") or [])
        rains: list[Any] = list(hourly_raw.get("rain") or [])
        codes: list[Any] = list(hourly_raw.get("weather_code") or [])
        winds: list[Any] = list(hourly_raw.get("wind_speed_10m") or [])

        start_idx = 0
        if current_time and times:
            current_hour_prefix = str(current_time)[:13]
            for idx, t in enumerate(times):
                if str(t)[:13] >= current_hour_prefix:
                    start_idx = idx + 1 if str(t)[:13] == current_hour_prefix else idx
                    break

        next_3h: list[HourlyWeatherPoint] = []
        for offset in range(3):
            idx = start_idx + offset
            if idx >= len(times):
                break
            t_iso = str(times[idx])
            h_code = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else None
            p_val = float(precips[idx]) if idx < len(precips) and precips[idx] is not None else 0.0
            r_val = float(rains[idx]) if idx < len(rains) and rains[idx] is not None else p_val
            w_val = float(winds[idx]) if idx < len(winds) and winds[idx] is not None else None
            hour_label = t_iso[11:16] if len(t_iso) >= 16 else t_iso
            next_3h.append(
                HourlyWeatherPoint(
                    time_iso=t_iso,
                    hour_label=hour_label,
                    precipitation_mm=round(p_val, 2),
                    rain_mm=round(r_val, 2),
                    wind_speed_kmh=round(w_val, 1) if w_val is not None else None,
                    weather_code=h_code,
                    weather_label=decode_wmo_code(h_code),
                )
            )

        warnings: list[str] = []
        if precip_val >= 35.0:
            warnings.append(f"Open-Meteo reports extreme current precipitation ({precip_val:.1f} mm/h).")
        elif precip_val >= 15.0:
            warnings.append(f"Open-Meteo reports heavy current precipitation ({precip_val:.1f} mm/h).")

        if weather_code in {95, 96, 99}:
            warnings.append(f"Weather condition advisory: {decode_wmo_code(weather_code)}.")
        if wind_val >= 40.0:
            warnings.append(f"Elevated surface wind advisory ({wind_val:.1f} km/h).")

        peak_forecast = max((pt.precipitation_mm for pt in next_3h), default=0.0)
        if peak_forecast >= 15.0:
            warnings.append(f"Hourly forecast indicates up to {peak_forecast:.1f} mm/h within next 3 hours.")

        return WeatherSnapshot(
            status="live",
            source="Open-Meteo Forecast API (api.open-meteo.com)",
            cache_hit=False,
            fetched_at=fetched_at,
            coordinates=coords,
            current=current,
            hourly_next_3h=next_3h,
            warnings=warnings,
            error_detail=None,
        )
