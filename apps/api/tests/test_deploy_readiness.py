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
        database_url="postgresql://user:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
    )
    assert s2.database_url == (
        "postgresql+psycopg://user:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )

    s3 = Settings(database_url="sqlite:///./data/tideloop.db")
    assert s3.database_backend == "sqlite"
    assert s3.supabase_storage_configured is False


def test_supabase_storage_backup_and_restore_roundtrip(tmp_path: Path, monkeypatch: Any) -> None:
    """Verify optional Supabase Storage upload, auto-bucket create & restore keeps files persistent."""
    stored_objects: dict[str, bytes] = {}
    bucket_created = False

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

        def post(
            self,
            url: str,
            content: bytes = b"",
            json: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
        ) -> _FakeResponse:
            nonlocal bucket_created
            assert headers and headers["apikey"] == "fake-service-role-key"
            if url.endswith("/storage/v1/bucket"):
                bucket_created = True
                return _FakeResponse(200, b'{"name":"tideloop-media"}')
            if not bucket_created:
                return _FakeResponse(404, b'{"error":"Bucket not found"}')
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


def test_yolo_disabled_low_memory_cloud_mode(tmp_path: Path) -> None:
    """Verify YOLO_ENABLED=false disables server-side YOLO cleanly while keeping OpenCV/Demo active."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    weights_path = Path(__file__).resolve().parents[1] / "models" / "tideloop_waste.pt"
    settings = Settings(
        app_env="production",
        database_url=f"sqlite:///{(tmp_path / 'render_lite.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_enabled=False,
        yolo_model_path=str(weights_path),
    )
    app = create_app(settings)

    with TestClient(app) as client:
        st = client.get("/api/v1/vision/status").json()
        assert st["detection_label"] == "DETECTION UNAVAILABLE"
        assert st["weights_available"] is False
        assert st["ultralytics_available"] is False
        assert st["model_status"] == "runtime_unavailable"
        assert "512 MB" in (st["setup_instructions"] or "")

        readiness = client.get("/api/v1/demo/readiness").json()
        assert readiness["yolo_detection_label"] == "DETECTION UNAVAILABLE"
        assert readiness["yolo_supports_waste"] is False

        # OpenCV recorded MP4 sample still runs cleanly without YOLO
        demo_vid = client.post("/api/v1/demo/run-sample-video", params={"city": "mumbai", "boom_id": "M01"})
        assert demo_vid.status_code == 200
        vid = demo_vid.json()["video_analysis"]
        assert vid["detection_label"] == "DETECTION UNAVAILABLE"
        assert vid["tracker_mode"] == "runtime_unavailable"
        assert vid["total_detections"] == 0
        assert vid["frames_processed"] >= 2
