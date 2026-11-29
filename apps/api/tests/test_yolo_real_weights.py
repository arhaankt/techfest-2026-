"""Real YOLO CPU inference & ByteTrack verification against installed waste weights."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

_WEIGHTS_PATH = Path(__file__).resolve().parents[1] / "models" / "tideloop_waste.pt"
_UPLOADED_RIVER_MP4 = (
    Path(__file__).resolve().parents[1] / "data" / "vision_uploads" / "videos" / "VID-B0B329748C.mp4"
)

EXPECTED_CLASSES = [
    "battery",
    "biological",
    "brown-glass",
    "cardboard",
    "clothes",
    "green-glass",
    "metal",
    "paper",
    "plastic",
    "shoes",
    "trash",
    "white-glass",
]


@pytest.mark.skipif(not _WEIGHTS_PATH.is_file(), reason="tideloop_waste.pt weights not present locally")
def test_real_yolo_waste_weights_cpu_status_and_video_inference(tmp_path: Path) -> None:
    """Verify real 12-class waste weights load on CPU and run ByteTrack on uploaded river MP4."""
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'real_yolo.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(_WEIGHTS_PATH),
    )
    app = create_app(settings)

    with TestClient(app) as client:
        st = client.get("/api/v1/vision/status").json()
        assert st["weights_available"] is True
        assert st["model_load_verified"] is True
        assert st["detection_label"] == "READY"
        assert st["supports_waste_detection"] is True
        assert st["supported_classes"] == EXPECTED_CLASSES

        readiness = client.get("/api/v1/demo/readiness").json()
        assert readiness["yolo_detection_label"] == "READY"
        assert readiness["yolo_supports_waste"] is True

        if _UPLOADED_RIVER_MP4.is_file():
            mp4_bytes = _UPLOADED_RIVER_MP4.read_bytes()
            res = client.post(
                "/api/v1/vision/videos/analyze",
                files={"file": ("VID-B0B329748C.mp4", mp4_bytes, "video/mp4")},
                data={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "sample_fps": "1.0",
                    "use_bytetrack": "true",
                    "clip_role": "before_cleanup",
                    "source_context": "River Bank MP4 Verification",
                    "recorded_date": "2026-11-29",
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["detection_label"] == "READY"
            assert body["tracker_mode"] == "bytetrack"
            assert body["frames_processed"] >= 10
            assert body["total_detections"] >= 1
            assert sum(body["class_counts"].values()) == body["total_detections"]
            assert body["processing_duration_seconds"] is not None
            assert body["processing_duration_seconds"] > 0
            assert body["clip_role"] == "before_cleanup"
            assert body["source_context"] == "River Bank MP4 Verification"
            assert body["recorded_date"] == "2026-11-29"
            assert body["is_mass_estimate"] is False
            for fr in body["frame_results"]:
                for d in fr["detections"]:
                    assert d["label"] in EXPECTED_CLASSES
                    assert 0.0 <= d["confidence"] <= 1.0
            csv_res = client.get(f"/api/v1/vision/videos/{body['id']}/report?format=csv")
            assert csv_res.status_code == 200
            assert "processing_duration_seconds" in csv_res.text
            assert "River Bank MP4 Verification" in csv_res.text
