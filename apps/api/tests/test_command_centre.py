"""Tests for the simulated Command Centre endpoint."""

import asyncio
from pathlib import Path

import httpx

from app.core.config import Settings
from app.main import create_app


async def _get_command_centre(tmp_path: Path, city: str, monsoon: bool) -> httpx.Response:
    db_file = tmp_path / "test_cc.db"
    settings = Settings(app_env="test", database_url=f"sqlite:///{db_file.as_posix()}")
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get("/api/v1/command-centre", params={"city": city, "monsoon": str(monsoon).lower()})


def test_mumbai_baseline_and_monsoon(tmp_path: Path) -> None:
    baseline_res = asyncio.run(_get_command_centre(tmp_path, "mumbai", False))
    monsoon_res = asyncio.run(_get_command_centre(tmp_path, "mumbai", True))

    assert baseline_res.status_code == 200
    assert monsoon_res.status_code == 200

    base = baseline_res.json()
    storm = monsoon_res.json()

    assert base["simulated"] is True
    assert base["region_type"] == "coastal"
    assert base["tidal"] is not None
    assert [b["id"] for b in base["booms"]] == ["M01", "M02", "M03", "M04"]
    assert len(base["cameras"]) == 4
    assert len(base["risk_forecast"]) == 3

    assert storm["monsoon_active"] is True
    assert storm["rainfall_mm_hr"] > base["rainfall_mm_hr"]
    assert storm["kpis"]["environmental_risk_score"] > base["kpis"]["environmental_risk_score"]
    assert storm["kpis"]["average_boom_fill_pct"] > base["kpis"]["average_boom_fill_pct"]


def test_jaipur_excludes_tidal_information(tmp_path: Path) -> None:
    res = asyncio.run(_get_command_centre(tmp_path, "jaipur", False))
    assert res.status_code == 200

    body = res.json()
    assert body["simulated"] is True
    assert body["city"] == "jaipur"
    assert body["region_type"] == "inland"
    assert body["tidal"] is None
    assert len(body["booms"]) == 4
    assert len(body["cameras"]) == 4
