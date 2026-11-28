"""Tests for Stage 5 GIS, Geospatial Intelligence, and Smart Waste Routing."""

import asyncio
from pathlib import Path

import httpx

from app.api.routes.environment import get_weather_client
from app.core.config import Settings
from app.main import create_app
from app.modules.gis.routing_engine import find_intersected_zones, recommend_waste_route
from app.modules.gis.schemas import (
    CollectionPointView,
    DestinationView,
    RestrictedZoneView,
)
from tests.test_environment import _MockWeatherClient


def _make_gis_app(tmp_path: Path):
    db_file = tmp_path / "gis_test.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
    )
    app = create_app(settings)
    stub_weather = _MockWeatherClient(settings, available=True)
    app.dependency_overrides[get_weather_client] = lambda: stub_weather
    return app, settings


def test_gis_workspace_mumbai_and_jaipur_endpoints(tmp_path: Path, monkeypatch) -> None:
    # Ensure route calls in tests don't rely on external OSRM network latency
    from app.modules.gis import routing_engine

    monkeypatch.setattr(routing_engine, "_query_osrm_route", lambda *args, **kwargs: None)

    app, _ = _make_gis_app(tmp_path)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Mumbai workspace
            mum_res = await client.get("/api/v1/gis/workspace", params={"city": "mumbai"})
            assert mum_res.status_code == 200
            mum = mum_res.json()
            assert [b["id"] for b in mum["booms"]] == ["M01", "M02", "M03", "M04"]
            assert all(b["is_demonstration"] for b in mum["booms"])
            assert len(mum["collection_points"]) >= 2
            assert len(mum["restricted_zones"]) >= 1
            assert len(mum["destinations"]) >= 2
            assert mum["vehicles"][0]["gps_connected"] is False
            assert mum["vehicles"][0]["is_simulated_position"] is True
            assert mum["environment_overlay"]["mumbai"] is not None
            assert mum["environment_overlay"]["jaipur"] is None

            # 2. Jaipur workspace (no tidal overlay)
            jai_res = await client.get("/api/v1/gis/workspace", params={"city": "jaipur"})
            assert jai_res.status_code == 200
            jai = jai_res.json()
            assert [b["id"] for b in jai["booms"]] == ["J01", "J02", "J03", "J04"]
            assert jai["environment_overlay"]["jaipur"] is not None
            assert jai["environment_overlay"]["mumbai"] is None

            # 3. Create new collection point & calculate route (no auto-dispatch)
            col_res = await client.post(
                "/api/v1/gis/collections",
                json={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "label": "Test Vakola Point",
                    "lat": 19.0700,
                    "lng": 72.8660,
                    "verified_quantity_kg": 450.0,
                    "waste_category": "MLP / Film",
                    "status": "awaiting_routing",
                    "is_demonstration": True,
                },
            )
            assert col_res.status_code == 200
            col_id = col_res.json()["id"]

            route_res = await client.post("/api/v1/gis/route", json={"collection_id": col_id})
            assert route_res.status_code == 200
            route = route_res.json()
            assert route["auto_dispatched"] is False
            assert route["recommended_destination"] is not None
            assert route["selected_candidate"]["distance_km"] > 0
            assert len(route["selected_candidate"]["geometry_latlng"]) >= 2
            assert route["decision_explanation"]

            # 4. Ingest live GPS ping for vehicle
            gps_res = await client.post(
                "/api/v1/gis/vehicles/TRK-MUM-01/gps",
                json={"lat": 19.072, "lng": 72.871, "status": "gps_active"},
            )
            assert gps_res.status_code == 200
            assert gps_res.json()["gps_connected"] is True
            assert gps_res.json()["is_simulated_position"] is False
            assert gps_res.json()["last_gps_update"] is not None

            # 5. Update boom location and toggle restricted zone
            boom_res = await client.put(
                "/api/v1/gis/booms/M01",
                json={"operational_status": "critical", "latest_fill_estimate_pct": 88.0},
            )
            assert boom_res.status_code == 200
            assert boom_res.json()["operational_status"] == "critical"

            zone_id = mum["restricted_zones"][0]["id"]
            zone_res = await client.patch(
                f"/api/v1/gis/restricted-zones/{zone_id}",
                json={"active": False},
            )
            assert zone_res.status_code == 200
            assert zone_res.json()["active"] is False

    asyncio.run(_run())


def test_restricted_zone_avoidance_and_missing_destinations(tmp_path: Path, monkeypatch) -> None:
    from app.modules.gis import routing_engine

    monkeypatch.setattr(routing_engine, "_query_osrm_route", lambda *args, **kwargs: None)
    settings = Settings(app_env="test", database_url=f"sqlite:///{(tmp_path / 'r.db').as_posix()}")

    collection = CollectionPointView(
        id="COL-TEST",
        city="mumbai",
        boom_id="M01",
        label="Origin",
        lat=19.0600,
        lng=72.8500,
        collected_at="2026-11-28T17:00:00+00:00",
        verified_quantity_kg=300.0,
        waste_category="MLP / Film",
        status="awaiting_routing",
        is_demonstration=True,
        notes="",
    )

    # Restricted zone placed directly along midpoint between origin (19.06, 72.85) and dest (19.06, 72.90)
    zone = RestrictedZoneView(
        id="ZONE-MID",
        city="mumbai",
        name="Midpoint Mechanical MRF Rejection Zone",
        zone_type="mechanical_mrf_rejection",
        center_lat=19.0600,
        center_lng=72.8750,
        radius_m=800.0,
        rejection_reason="Rejected wet plastics",
        active=True,
        is_demonstration=True,
        created_at="2026-11-28T17:00:00+00:00",
    )

    dest = DestinationView(
        id="DST-TEST",
        city="mumbai",
        name="Demo PWD Bitumen Plant",
        facility_type="pwd_bitumen_plant",
        accepted_categories=["MLP / Film"],
        min_batch_kg=50.0,
        max_batch_kg=5000.0,
        lat=19.0600,
        lng=72.9000,
        operational=True,
        is_demonstration=True,
        notes="",
    )

    # 1. Avoidance detour must avoid restricted zone
    res = recommend_waste_route(collection, [dest], [zone], settings)
    assert res.auto_dispatched is False
    assert res.recommended_destination is not None
    assert res.selected_candidate is not None
    assert "Midpoint Mechanical MRF Rejection Zone" in res.selected_candidate.avoided_restricted_zones
    assert find_intersected_zones(res.selected_candidate.geometry_latlng, [zone]) == []

    # 2. Missing destination data handled gracefully
    empty_res = recommend_waste_route(collection, [], [zone], settings)
    assert empty_res.recommended_destination is None
    assert empty_res.auto_dispatched is False
    assert "No processing destinations" in empty_res.decision_explanation
