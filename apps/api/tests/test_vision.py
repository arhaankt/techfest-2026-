"""Tests for Stage 3 AI Vision, CCTV RTSP management, boom fill estimation, and cleanup logs."""

import asyncio
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.core.config import Settings
from app.main import create_app
from app.modules.vision.cv_engine import VisionEngine
from app.modules.vision.schemas import DetectedObject


def _make_png_bytes(width: int = 320, height: int = 240, color: tuple[int, int, int] = (40, 90, 120)) -> bytes:
    img = np.full((height, width, 3), color, dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", img)
    assert ok
    return encoded.tobytes()


def _test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "vision_test.db"
    uploads_dir = tmp_path / "vision_uploads"
    missing_weights = tmp_path / "missing_weights.pt"
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        vision_uploads_dir=str(uploads_dir),
        yolo_model_path=str(missing_weights),
    )


async def _run_vision_flow(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Status without weights
        status_res = await client.get("/api/v1/vision/status")
        assert status_res.status_code == 200
        status_body = status_res.json()
        assert status_body["opencv_available"] is True
        assert status_body["ultralytics_available"] is True
        assert status_body["bytetrack_supported"] is True
        assert status_body["weights_available"] is False
        assert status_body["model_status"] == "weights_missing"
        assert status_body["setup_instructions"]
        assert status_body["camera_counts"]["Not Configured"] == 8
        assert status_body["camera_counts"]["Connected"] == 0

        # 2. Image upload & detection (must return zero fake detections when weights missing)
        png_bytes = _make_png_bytes()
        detect_res = await client.post(
            "/api/v1/vision/detect",
            files={"file": ("sample_canal.png", png_bytes, "image/png")},
            data={"boom_id": "M01", "camera_id": "CAM-M01", "use_bytetrack": "true"},
        )
        assert detect_res.status_code == 200
        det_body = detect_res.json()
        assert det_body["image_width"] == 320
        assert det_body["image_height"] == 240
        assert det_body["weights_available"] is False
        assert det_body["detections"] == []
        assert det_body["boom_fill_estimate"]["is_mass_estimate"] is False
        assert det_body["boom_fill_estimate"]["estimated_surface_coverage_pct"] is None
        assert det_body["annotated_image_url"]

        # Verify annotated preview serves properly
        preview_res = await client.get(det_body["annotated_image_url"])
        assert preview_res.status_code == 200

        # 3. Camera management & credential masking
        bad_cam = await client.put(
            "/api/v1/vision/cameras/CAM-M01",
            json={"rtsp_url": "http://invalid-scheme/stream"},
        )
        assert bad_cam.status_code == 400

        good_cam = await client.put(
            "/api/v1/vision/cameras/CAM-M01",
            json={"rtsp_url": "rtsp://admin:secretpass@192.0.2.10:554/h264"},
        )
        assert good_cam.status_code == 200
        cam_body = good_cam.json()
        assert cam_body["rtsp_configured"] is True
        assert "secretpass" not in (cam_body["rtsp_url_masked"] or "")
        assert cam_body["status"] == "Disconnected"

        # 4. Before-and-after cleanup image records
        before_bytes = _make_png_bytes(color=(30, 80, 110))
        after_bytes = _make_png_bytes(color=(50, 120, 100))
        cleanup_res = await client.post(
            "/api/v1/vision/cleanup-records",
            data={"boom_id": "M01", "city": "mumbai", "notes": "Manual skimmer sweep"},
            files={
                "before_image": ("before.png", before_bytes, "image/png"),
                "after_image": ("after.png", after_bytes, "image/png"),
            },
        )
        assert cleanup_res.status_code == 200
        cleanup_body = cleanup_res.json()
        assert cleanup_body["boom_id"] == "M01"
        assert cleanup_body["is_mass_estimate"] is False
        assert (await client.get(cleanup_body["before_image_url"])).status_code == 200
        assert (await client.get(cleanup_body["after_image_url"])).status_code == 200

        list_cleanup = await client.get("/api/v1/vision/cleanup-records", params={"city": "mumbai"})
        assert list_cleanup.status_code == 200
        assert len(list_cleanup.json()) == 1


def test_vision_endpoints_end_to_end(tmp_path: Path) -> None:
    asyncio.run(_run_vision_flow(tmp_path))


def test_boom_fill_roi_pixel_area_calculation() -> None:
    # Image 1000x1000, default ROI [0.15, 0.35, 0.85, 0.85] -> 700x500 = 350,000 px
    # Detection covers [150, 350, 500, 600] -> 350x250 = 87,500 px -> exactly 25.0%
    detections = [
        DetectedObject(
            label="plastic_bottle",
            confidence=0.88,
            bbox_xyxy=[150.0, 350.0, 500.0, 600.0],
            bbox_normalized=[0.15, 0.35, 0.5, 0.6],
            track_id=1,
        )
    ]
    est = VisionEngine.estimate_boom_fill(
        width=1000,
        height=1000,
        detections=detections,
        weights_available=True,
        boom_id="M01",
    )
    assert est.is_mass_estimate is False
    assert est.roi_pixel_area == 350000
    assert est.covered_pixel_area == 87500
    assert est.estimated_surface_coverage_pct == 25.0
