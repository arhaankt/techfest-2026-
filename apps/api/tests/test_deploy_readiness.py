"""Tests for public cloud deployment configuration, CORS normalization, and object storage sync."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.core.media_storage import backup_file_to_cloud, restore_file_from_cloud


def test_database_url_and_cors_origin_normalization() -> None:
    """Verify Supabase/Neon Postgres URLs use psycopg v3 driver and trailing slashes are stripped."""
    s1 = Settings(
        database_url="postgres://user:pass@db.example.supabase.co:5432/postgres?sslmode=require",
        cors_origins="https://tideloop.vercel.app/, http://localhost:3000/ ",
    )
    assert s1.database_url.startswith("postgresql+psycopg://user:pass@")
    assert s1.database_backend == "postgresql"
    assert s1.cors_origin_list == ["https://tideloop.vercel.app", "http://localhost:3000"]

    s2 = Settings(
        database_url="postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require",
    )
    assert s2.database_url.startswith("postgresql+psycopg://")

    s3 = Settings(database_url="sqlite:///./data/tideloop.db")
    assert s3.database_backend == "sqlite"
    assert s3.supabase_storage_configured is False


def test_supabase_storage_backup_and_restore_roundtrip(tmp_path: Path, monkeypatch: Any) -> None:
    """Verify optional Supabase Storage upload & restore keeps local files persistent across restarts."""
    stored_objects: dict[str, bytes] = {}

    class _FakeResponse:
        def __init__(self, status_code: int, content: bytes = b"") -> None:
            self.status_code = status_code
            self.content = content

    class _FakeClient:
        def __init__(self, timeout: float = 10.0) -> None:
            self.timeout = timeout

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, content: bytes, headers: dict[str, str]) -> _FakeResponse:
            assert headers["apikey"] == "fake-service-role-key"
            stored_objects[url] = content
            return _FakeResponse(200, b'{"Key":"ok"}')

        def get(self, url: str, headers: dict[str, str]) -> _FakeResponse:
            assert headers["apikey"] == "fake-service-role-key"
            data = stored_objects.get(url)
            return _FakeResponse(200, data) if data is not None else _FakeResponse(404)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    settings = Settings(
        supabase_url="https://demo-proj.supabase.co",
        supabase_service_role_key="fake-service-role-key",
        supabase_storage_bucket="tideloop-media",
    )
    assert settings.supabase_storage_configured is True

    sample_file = tmp_path / "field_uploads" / "FLD-TEST123.jpg"
    sample_file.parent.mkdir(parents=True, exist_ok=True)
    sample_file.write_bytes(b"fake-jpeg-binary-payload")

    uploaded = backup_file_to_cloud(
        settings,
        object_path="field_uploads/FLD-TEST123.jpg",
        local_file_path=sample_file,
        content_type="image/jpeg",
    )
    assert uploaded is True

    # Simulate container restart clearing ephemeral local disk
    sample_file.unlink()
    assert not sample_file.exists()

    restored = restore_file_from_cloud(
        settings,
        object_path="field_uploads/FLD-TEST123.jpg",
        local_file_path=sample_file,
    )
    assert restored is True
    assert sample_file.read_bytes() == b"fake-jpeg-binary-payload"
