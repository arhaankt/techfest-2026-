"""Tests for the TideLoop OS 2.0 FastAPI health endpoints."""

import asyncio
from pathlib import Path

import httpx

from app.core.config import Settings
from app.main import create_app


async def _get_health(tmp_path: Path, path: str) -> httpx.Response:
    db_file = tmp_path / "test_tideloop.db"
    test_settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
    )
    app = create_app(test_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(path)


def test_root_health_endpoint(tmp_path: Path) -> None:
    response = asyncio.run(_get_health(tmp_path, "/health"))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["organization"] == "SEA_CURE"
    assert body["service"] == "TideLoop OS 2.0 API"
    assert body["database"]["backend"] == "sqlite"
    assert body["database"]["status"] == "connected"
    assert "timestamp" in body


def test_v1_health_endpoint(tmp_path: Path) -> None:
    response = asyncio.run(_get_health(tmp_path, "/api/v1/health"))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"]["status"] == "connected"
