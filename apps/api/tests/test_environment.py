"""Tests for Stage 4 Environmental Intelligence, Open-Meteo integration, and Risk Engine."""

import asyncio
from pathlib import Path

import httpx

from app.api.routes.environment import get_weather_client
from app.core.config import Settings
from app.main import create_app
from app.modules.environment.risk_engine import calculate_environmental_risk, classify_risk_score
from app.modules.environment.schemas import (
    CityId,
    CurrentWeatherObservation,
    HourlyWeatherPoint,
    LocationCoordinates,
    SimulationConfig,
    WeatherSnapshot,
)
from app.modules.environment.weather_client import CITY_COORDINATES, OpenMeteoWeatherClient


class _MockWeatherClient(OpenMeteoWeatherClient):
    """Deterministic weather client stub returning controlled live or unavailable snapshots."""

    def __init__(self, settings: Settings, available: bool = True) -> None:
        super().__init__(settings)
        self._available = available

    def get_weather(self, city: CityId, force_refresh: bool = False) -> WeatherSnapshot:
        del force_refresh
        coords: LocationCoordinates = CITY_COORDINATES[city]
        if not self._available:
            return WeatherSnapshot(
                status="unavailable",
                source="Open-Meteo Forecast API (unavailable)",
                cache_hit=False,
                fetched_at="2026-11-28T17:00:00+00:00",
                coordinates=coords,
                current=None,
                hourly_next_3h=[],
                warnings=[],
                error_detail="Simulated network timeout",
            )

        rain = 12.0 if city == "mumbai" else 2.0
        return WeatherSnapshot(
            status="live",
            source="Open-Meteo Forecast API (api.open-meteo.com)",
            cache_hit=False,
            fetched_at="2026-11-28T17:00:00+00:00",
            coordinates=coords,
            current=CurrentWeatherObservation(
                temperature_c=29.4 if city == "mumbai" else 22.1,
                rainfall_mm_hr=rain,
                precipitation_mm_hr=rain,
                wind_speed_kmh=18.5 if city == "mumbai" else 9.0,
                weather_code=63 if city == "mumbai" else 1,
                weather_label="Moderate Rain" if city == "mumbai" else "Mainly Clear",
                observation_time="2026-11-28T22:30",
            ),
            hourly_next_3h=[
                HourlyWeatherPoint(
                    time_iso="2026-11-28T23:00",
                    hour_label="23:00",
                    precipitation_mm=14.0 if city == "mumbai" else 1.5,
                    rain_mm=14.0 if city == "mumbai" else 1.5,
                    wind_speed_kmh=20.0,
                    weather_code=63 if city == "mumbai" else 2,
                    weather_label="Moderate Rain" if city == "mumbai" else "Partly Cloudy",
                ),
                HourlyWeatherPoint(
                    time_iso="2026-11-29T00:00",
                    hour_label="00:00",
                    precipitation_mm=18.0 if city == "mumbai" else 0.0,
                    rain_mm=18.0 if city == "mumbai" else 0.0,
                    wind_speed_kmh=22.0,
                    weather_code=65 if city == "mumbai" else 0,
                    weather_label="Heavy Rain" if city == "mumbai" else "Clear Sky",
                ),
                HourlyWeatherPoint(
                    time_iso="2026-11-29T01:00",
                    hour_label="01:00",
                    precipitation_mm=8.0 if city == "mumbai" else 0.0,
                    rain_mm=8.0 if city == "mumbai" else 0.0,
                    wind_speed_kmh=15.0,
                    weather_code=61 if city == "mumbai" else 0,
                    weather_label="Slight Rain" if city == "mumbai" else "Clear Sky",
                ),
            ],
            warnings=[],
            error_detail=None,
        )


def _make_app(tmp_path: Path, available: bool = True):
    db_file = tmp_path / "env_test.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
    )
    app = create_app(settings)
    stub = _MockWeatherClient(settings, available=available)
    app.dependency_overrides[get_weather_client] = lambda: stub
    return app


def test_open_meteo_payload_parsing_and_network_failure(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(app_env="test", database_url=f"sqlite:///{(tmp_path / 'w.db').as_posix()}")
    client = OpenMeteoWeatherClient(settings)

    # 1. Mock successful Open-Meteo response + cache hit check
    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "current": {
                    "time": "2026-11-28T22:30",
                    "temperature_2m": 30.2,
                    "precipitation": 16.5,
                    "rain": 16.5,
                    "weather_code": 65,
                    "wind_speed_10m": 24.0,
                },
                "hourly": {
                    "time": [
                        "2026-11-28T22:00",
                        "2026-11-28T23:00",
                        "2026-11-29T00:00",
                        "2026-11-29T01:00",
                    ],
                    "precipitation": [10.0, 20.0, 25.0, 12.0],
                    "rain": [10.0, 20.0, 25.0, 12.0],
                    "weather_code": [63, 65, 65, 61],
                    "wind_speed_10m": [20.0, 25.0, 26.0, 18.0],
                },
            }

    class _FakeHttpxClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, *args, **kwargs) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _FakeHttpxClient)
    snap = client.get_weather("mumbai")
    assert snap.status == "live"
    assert snap.cache_hit is False
    assert snap.current is not None
    assert snap.current.temperature_c == 30.2
    assert len(snap.hourly_next_3h) == 3
    assert snap.hourly_next_3h[0].hour_label == "23:00"
    assert len(snap.warnings) >= 1

    # Second call hits cache
    cached = client.get_weather("mumbai")
    assert cached.cache_hit is True

    # 2. Network failure must return unavailable (never silent fake data)
    class _FailingHttpxClient(_FakeHttpxClient):
        def get(self, *args, **kwargs):
            raise httpx.ConnectError("DNS failed")

    client.clear_cache()
    monkeypatch.setattr(httpx, "Client", _FailingHttpxClient)
    failed = client.get_weather("jaipur")
    assert failed.status == "unavailable"
    assert failed.current is None
    assert failed.hourly_next_3h == []
    assert failed.error_detail


def test_mumbai_and_jaipur_endpoints_and_simulation(tmp_path: Path) -> None:
    app = _make_app(tmp_path, available=True)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Mumbai baseline (coastal, unconfigured tide provider)
            mum_res = await client.get("/api/v1/environment/overview", params={"city": "mumbai"})
            assert mum_res.status_code == 200
            mum = mum_res.json()
            assert mum["mumbai"] is not None
            assert mum["jaipur"] is None
            assert mum["mumbai"]["tidal"]["available"] is False
            assert mum["mumbai"]["tidal"]["verified"] is False
            assert "boom_fill" in [f["key"] for f in mum["risk"]["factors"]]
            assert len(mum["risk_forecast"]["points"]) == 3

            # Jaipur baseline (inland, ZERO tidal data)
            jai_res = await client.get("/api/v1/environment/overview", params={"city": "jaipur"})
            assert jai_res.status_code == 200
            jai = jai_res.json()
            assert jai["jaipur"] is not None
            assert jai["mumbai"] is None
            assert "tidal" not in jai["jaipur"]
            assert jai["risk"]["freshness"]["tide_source"] is None

            # Enable extreme weather + high-tide + boom fill simulation for Mumbai
            sim_res = await client.post(
                "/api/v1/environment/simulation",
                json={
                    "city": "mumbai",
                    "enabled": True,
                    "rainfall_profile": "extreme_rain",
                    "mumbai_high_tide": True,
                    "simulated_boom_fill_pct": 90,
                    "jaipur_heavy_runoff": False,
                },
            )
            assert sim_res.status_code == 200
            sim_body = sim_res.json()
            assert sim_body["simulation"]["enabled"] is True
            assert sim_body["risk"]["simulation_active"] is True
            assert sim_body["risk"]["overall_score"] >= 80
            assert sim_body["risk"]["category"] == "CRITICAL"
            assert sim_body["mumbai"]["tidal"]["simulated"] is True
            assert len(sim_body["alerts"]) == 1
            assert sim_body["alerts"][0]["is_simulated"] is True

            # Disable simulation -> returns to live available data
            off_res = await client.post(
                "/api/v1/environment/simulation",
                json={
                    "city": "mumbai",
                    "enabled": False,
                    "rainfall_profile": "none",
                    "mumbai_high_tide": False,
                    "simulated_boom_fill_pct": None,
                    "jaipur_heavy_runoff": False,
                },
            )
            assert off_res.status_code == 200
            off_body = off_res.json()
            assert off_body["simulation"]["enabled"] is False
            assert off_body["risk"]["overall_score"] < sim_body["risk"]["overall_score"]
            assert off_body["mumbai"]["tidal"]["available"] is False

            # Jaipur heavy runoff simulation (must NOT enable tidal fields)
            jai_sim_res = await client.post(
                "/api/v1/environment/simulation",
                json={
                    "city": "jaipur",
                    "enabled": True,
                    "rainfall_profile": "heavy_rain",
                    "mumbai_high_tide": True,  # ignored for inland Jaipur
                    "simulated_boom_fill_pct": 85,
                    "jaipur_heavy_runoff": True,
                },
            )
            assert jai_sim_res.status_code == 200
            jai_sim = jai_sim_res.json()
            assert jai_sim["simulation"]["mumbai_high_tide"] is False
            assert jai_sim["risk"]["overall_score"] >= 60
            assert jai_sim["risk"]["category"] in {"HIGH", "CRITICAL"}

            # Verify individual endpoints
            assert (await client.get("/api/v1/environment/conditions", params={"city": "mumbai"})).status_code == 200
            assert (await client.get("/api/v1/environment/forecast", params={"city": "jaipur"})).status_code == 200
            assert (await client.get("/api/v1/environment/risk", params={"city": "mumbai"})).status_code == 200
            assert (await client.get("/api/v1/environment/risk-forecast", params={"city": "jaipur"})).status_code == 200
            assert (await client.get("/api/v1/environment/alerts", params={"city": "mumbai"})).status_code == 200

    asyncio.run(_run())


def test_unavailable_weather_and_missing_inputs_handled_safely(tmp_path: Path) -> None:
    app = _make_app(tmp_path, available=False)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.get("/api/v1/environment/overview", params={"city": "mumbai"})
            assert res.status_code == 200
            body = res.json()
            assert body["weather"]["status"] == "unavailable"
            assert body["weather"]["current"] is None
            assert body["risk"]["overall_score"] == 0
            assert body["risk"]["category"] == "LOW"
            assert len(body["risk"]["missing_inputs"]) == 4

    asyncio.run(_run())

    # Direct unit test on risk classification & factor re-normalization
    assert classify_risk_score(10) == "LOW"
    assert classify_risk_score(35) == "MODERATE"
    assert classify_risk_score(65) == "HIGH"
    assert classify_risk_score(85) == "CRITICAL"

    coords = CITY_COORDINATES["jaipur"]
    snap = WeatherSnapshot(
        status="live",
        source="test",
        cache_hit=False,
        fetched_at="2026-11-28T17:00:00+00:00",
        coordinates=coords,
        current=None,
        hourly_next_3h=[],
        warnings=[],
    )
    assessment = calculate_environmental_risk(
        city="jaipur",
        weather=snap,
        tidal=None,
        boom_fill_pct=None,
        boom_fill_source="Unavailable",
        simulation=SimulationConfig(city="jaipur", enabled=False),
        effective_rainfall_mm_hr=25.0,
        effective_forecast_points=[25.0, None, None],
    )
    assert assessment.overall_score > 0
    assert "Boom Fill Level" in assessment.missing_inputs
