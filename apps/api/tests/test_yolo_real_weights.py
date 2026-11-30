"""Real YOLO CPU inference, TACO-yolo11s active verification, ByteTrack & rollback checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

_TACO_WEIGHTS_PATH = Path(__file__).resolve().parents[1] / "models" / "taco_yolo11s.pt"
_LEGACY_WEIGHTS_PATH = Path(__file__).resolve().parents[1] / "models" / "tideloop_waste.pt"
_UPLOADED_RIVER_MP4 = (
    Path(__file__).resolve().parents[1] / "data" / "vision_uploads" / "videos" / "VID-B0B329748C.mp4"
)

EXPECTED_TACO_CLASSES = [
    "Plastic bag & wrapper",
    "Cigarette",
    "Bottle",
    "Bottle cap",
    "Can",
    "Other plastic",
    "Carton",
    "Cup",
    "Other",
]

EXPECTED_LEGACY_CLASSES = [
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


@pytest.mark.skipif(not _TACO_WEIGHTS_PATH.is_file(), reason="taco_yolo11s.pt weights not present locally")
def test_real_yolo_waste_weights_cpu_status_and_video_inference(tmp_path: Path) -> None:
    """Verify active taco_yolo11s.pt loads on CPU and runs both sparse-FPS & dense ByteTrack inference."""
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'real_yolo.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(_TACO_WEIGHTS_PATH),
    )
    app = create_app(settings)

    with TestClient(app) as client:
        st = client.get("/api/v1/vision/status").json()
        assert st["weights_available"] is True
        assert st["model_load_verified"] is True
        assert st["detection_label"] == "READY"
        assert st["supports_waste_detection"] is True
        assert st["supported_classes"] == EXPECTED_TACO_CLASSES

        cat_map = {item["category"]: item for item in st["category_support"]}
        assert cat_map["Plastic bottles"]["support_level"] == "SUPPORTED"
        assert cat_map["Plastic bags"]["support_level"] == "SUPPORTED"
        assert cat_map["Glass"]["support_level"] == "UNSUPPORTED"

        readiness = client.get("/api/v1/demo/readiness").json()
        assert readiness["yolo_detection_label"] == "READY"
        assert readiness["yolo_supports_waste"] is True

        if _UPLOADED_RIVER_MP4.is_file():
            mp4_bytes = _UPLOADED_RIVER_MP4.read_bytes()
            # 1. Sparse FPS mode (1.0 fps) avoids ByteTrack suppression of Frame 0 floating debris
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
            assert body["tracker_mode"] == "yolo_single_frame_sparse_fps"
            assert body["frames_processed"] >= 10
            assert body["confirmed_detections"] >= 1
            assert (body["confirmed_detections"] + body["uncertain_detections"]) == body["total_detections"]
            assert sum(body["class_counts"].values()) == body["total_detections"]
            assert body["processing_duration_seconds"] > 0
            assert body["is_mass_estimate"] is False
            for fr in body["frame_results"]:
                for d in fr["detections"]:
                    assert d["label"] in EXPECTED_TACO_CLASSES
                    assert 0.0 <= d["confidence"] <= 1.0
                    assert d["confidence_tier"] in {"confirmed", "uncertain"}
                    assert d["box_area_pct"] is not None
                    if d["confidence"] < 0.50:
                        assert d["confidence_tier"] == "uncertain"

            # 2. Dense FPS mode (3.0 fps) activates multi-frame ByteTrack IDs
            res_bt = client.post(
                "/api/v1/vision/videos/analyze",
                files={"file": ("VID-B0B329748C.mp4", mp4_bytes, "video/mp4")},
                data={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "sample_fps": "3.0",
                    "use_bytetrack": "true",
                },
            )
            assert res_bt.status_code == 200
            bt_body = res_bt.json()
            assert bt_body["tracker_mode"] == "bytetrack"
            assert len(bt_body["unique_track_ids"]) >= 1

            csv_res = client.get(f"/api/v1/vision/videos/{body['id']}/report?format=csv")
            assert csv_res.status_code == 200
            assert "processing_duration_seconds" in csv_res.text
            assert "River Bank MP4 Verification" in csv_res.text


@pytest.mark.skipif(not _LEGACY_WEIGHTS_PATH.is_file(), reason="Legacy tideloop_waste.pt not present locally")
def test_legacy_weights_rollback_preserved(tmp_path: Path) -> None:
    """Verify original tideloop_waste.pt remains untouched for instant rollback."""
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'legacy_yolo.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(_LEGACY_WEIGHTS_PATH),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        st = client.get("/api/v1/vision/status").json()
        assert st["weights_available"] is True
        assert st["supported_classes"] == EXPECTED_LEGACY_CLASSES
