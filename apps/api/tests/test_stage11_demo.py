"""Tests for Stage 11 Techfest Demonstration Mode & System Readiness API."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _demo_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'stage11_demo.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(tmp_path / "missing_weights.pt"),
        gemini_api_key="demo-fake-gemini-key-never-leak",
        telegram_bot_token="000000:DEMO-FAKE-TELEGRAM-TOKEN",
        telegram_chat_id="-100123",
    )


def test_stage11_readiness_honesty_and_no_secret_leaks(tmp_path: Path) -> None:
    """Verify /demo/readiness accurately reports missing hardware/weights and never exposes secrets."""
    app = create_app(_demo_settings(tmp_path))

    with TestClient(app) as client:
        res = client.get("/api/v1/demo/readiness")
        assert res.status_code == 200
        body = res.json()

        assert body["overall_demo_status"] == "TECHFEST DEMO READY"
        assert body["yolo_detection_label"] == "DETECTION UNAVAILABLE"
        assert body["yolo_supports_waste"] is False
        assert body["gemini_configured"] is True
        assert body["telegram_configured"] is True
        assert body["connected_rtsp_count"] == 0
        assert body["not_configured_rtsp_count"] == 8

        raw_text = json.dumps(body)
        assert "demo-fake-gemini-key-never-leak" not in raw_text
        assert "DEMO-FAKE-TELEGRAM-TOKEN" not in raw_text

        by_key = {c["key"]: c for c in body["components"]}
        assert by_key["rtsp_cameras"]["status"] == "PENDING HARDWARE"
        assert by_key["rtsp_cameras"]["health_status_tag"] == "PENDING HARDWARE"
        assert by_key["yolo_model"]["status"] == "PENDING HARDWARE"
        assert by_key["yolo_model"]["health_status_tag"] == "UNAVAILABLE"
        assert by_key["recorded_video"]["status"] == "AVAILABLE"
        assert by_key["recorded_video"]["health_status_tag"] == "RECORDED"
        assert by_key["gis_routing"]["status"] == "SIMULATED"
        assert by_key["gis_routing"]["health_status_tag"] == "SIMULATED"
        assert by_key["environment_weather"]["health_status_tag"] == "LIVE"
        assert by_key["field_gemini"]["health_status_tag"] == "AI ESTIMATE"
        assert set(body["health_status_counts"].keys()) == {
            "LIVE",
            "RECORDED",
            "AI ESTIMATE",
            "SIMULATED",
            "UNAVAILABLE",
            "PENDING HARDWARE",
        }


def test_stage11_sample_video_generation_and_real_cv_pipeline(tmp_path: Path) -> None:
    """Verify built-in sample MP4 demo generates a clip and executes real Video Analysis honestly."""
    app = create_app(_demo_settings(tmp_path))

    with TestClient(app) as client:
        res = client.post("/api/v1/demo/run-sample-video", params={"city": "mumbai", "boom_id": "M01"})
        assert res.status_code == 200
        body = res.json()
        assert body["sample_label"] == "RECORDED VIDEO ANALYSIS"
        vid = body["video_analysis"]
        assert vid["source_label"] == "RECORDED VIDEO ANALYSIS"
        assert vid["detection_label"] == "DETECTION UNAVAILABLE"
        assert vid["frames_processed"] >= 2
        assert vid["total_detections"] == 0
        assert vid["is_mass_estimate"] is False

        # Playback file and readiness count updated in SQLite
        assert client.get(vid["video_url"]).status_code == 200
        readiness = client.get("/api/v1/demo/readiness").json()
        assert readiness["total_recorded_videos"] == 1
