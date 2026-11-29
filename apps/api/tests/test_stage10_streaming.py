"""Stage 10 Automated Tests: Real-Time RTSP StreamManager, Reconnect, MJPEG, ROI, Alerts & Credentials."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.core.config import Settings
from app.main import create_app
from app.modules.alerts.telegram_client import reset_telegram_rate_limiter
from app.modules.vision.cv_engine import VisionEngine
from app.modules.vision.stream_manager import RtspStreamManager


def _make_frame(seed: int = 1) -> np.ndarray:
    img = np.full((240, 320, 3), (35, 95, 130), dtype=np.uint8)
    cv2.putText(img, f"F{seed}", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    return img


def _stage10_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'stage10.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(tmp_path / "missing_yolo.pt"),
        rtsp_connect_timeout_seconds=1,
        rtsp_reconnect_max_attempts=2,
        rtsp_reconnect_backoff_seconds=0.1,
        vision_default_inference_fps=2.0,
        vision_max_active_streams=3,
        telegram_bot_token="",
        telegram_chat_id="",
    )


def test_stage10_rtsp_validation_unreachable_and_invalid_frames(tmp_path: Path) -> None:
    """Verify invalid RTSP URLs, unreachable streams, invalid frames, and hardware reporting."""
    settings = _stage10_settings(tmp_path)
    app = create_app(settings)

    class _BadCapture:
        def __init__(self, fail_open: bool = False) -> None:
            self.fail_open = fail_open
            self.released = False

        def isOpened(self) -> bool:
            return not self.fail_open

        def read(self):
            return False, None

        def release(self) -> None:
            self.released = True

    caps: list[_BadCapture] = []

    def _unreachable_factory(_url: str):
        cap = _BadCapture(fail_open=True)
        caps.append(cap)
        return cap

    app.state.stream_manager = RtspStreamManager(
        settings=settings,
        session_factory=app.state.session_factory,
        capture_factory=_unreachable_factory,
    )

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Hardware capabilities & DETECTION UNAVAILABLE when weights absent
            st = (await client.get("/api/v1/vision/status")).json()
            assert st["detection_label"] == "DETECTION UNAVAILABLE"
            assert st["hardware"]["cpu_cores"] >= 1
            assert "no fixed camera throughput" in st["hardware"]["benchmark_note"].lower()

            # 2. Invalid RTSP URL rejected; valid URL with credentials redacted & NOT auto-connected
            bad = await client.post(
                "/api/v1/vision/cameras",
                json={
                    "id": "CAM-TST1",
                    "label": "Bad URL",
                    "sector": "Test",
                    "city": "mumbai",
                    "rtsp_url": "http://not-rtsp/stream",
                },
            )
            assert bad.status_code == 400

            good = await client.post(
                "/api/v1/vision/cameras",
                json={
                    "id": "CAM-TST1",
                    "label": "Test Dock Cam",
                    "sector": "Dock Sector",
                    "city": "mumbai",
                    "boom_id": "M01",
                    "rtsp_url": "rtsp://camuser:VerySecretPass!@10.99.0.10:554/stream1",
                },
            )
            assert good.status_code == 200
            cam = good.json()
            assert cam["realtime_state"] == "DISCONNECTED"
            assert cam["status"] == "Disconnected"
            assert cam["feed_label"] == "DISCONNECTED"
            assert "VerySecretPass!" not in good.text
            assert "***@10.99.0.10:554/stream1" in good.text

            # 3. Connect to unreachable camera -> fails after retries -> ERROR (never CONNECTED), resources released
            conn = await client.post("/api/v1/vision/cameras/CAM-TST1/connect")
            assert conn.status_code == 200

            deadline = time.time() + 3.0
            final_cam = None
            while time.time() < deadline:
                cams = (await client.get("/api/v1/vision/cameras")).json()
                final_cam = next(c for c in cams if c["id"] == "CAM-TST1")
                if final_cam["realtime_state"] == "ERROR":
                    break
                await asyncio.sleep(0.05)

            assert final_cam is not None
            assert final_cam["realtime_state"] == "ERROR"
            assert final_cam["status"] == "Disconnected"
            assert final_cam["live_stream_url"] is None
            assert "VerySecretPass!" not in (final_cam["last_error"] or "")
            assert len(caps) >= 1 and all(c.released for c in caps)

            # 4. Invalid / empty frames returned by opened capture -> never marked CONNECTED
            invalid_caps: list[_BadCapture] = []

            def _empty_frame_factory(_url: str):
                cap = _BadCapture(fail_open=False)
                invalid_caps.append(cap)
                return cap

            app.state.stream_manager = RtspStreamManager(
                settings=settings,
                session_factory=app.state.session_factory,
                capture_factory=_empty_frame_factory,
            )
            await client.post("/api/v1/vision/cameras/CAM-TST1/connect")
            await asyncio.sleep(0.45)
            cams2 = (await client.get("/api/v1/vision/cameras")).json()
            cam2 = next(c for c in cams2 if c["id"] == "CAM-TST1")
            assert cam2["realtime_state"] in {"CONNECTING", "RECONNECTING", "DISCONNECTED", "ERROR"}
            assert cam2["realtime_state"] != "CONNECTED"

            # 5. Cleanup worker & remove camera
            del_res = await client.delete("/api/v1/vision/cameras/CAM-TST1")
            assert del_res.status_code == 200
            assert del_res.json()["deleted"] is True

    try:
        asyncio.run(_run())
    finally:
        app.state.stream_manager.shutdown_all()


def test_stage10_live_stream_dedup_reconnect_alerts_and_analysis(tmp_path: Path) -> None:
    """Verify duplicate connect prevention, live JPEG/MJPEG frame delivery, stream interruption alerts, reconnection, and ROI analysis."""
    reset_telegram_rate_limiter()
    settings = _stage10_settings(tmp_path)
    app = create_app(settings)

    state = {"open_count": 0, "fail_after": 999, "reads": 0, "released_count": 0}

    class _MockStreamCapture:
        def isOpened(self) -> bool:
            return True

        def read(self):
            state["reads"] += 1
            if state["reads"] > state["fail_after"]:
                return False, None
            return True, _make_frame(state["reads"])

        def release(self) -> None:
            state["released_count"] += 1

    def _stream_factory(_url: str):
        state["open_count"] += 1
        return _MockStreamCapture()

    app.state.stream_manager = RtspStreamManager(
        settings=settings,
        session_factory=app.state.session_factory,
        capture_factory=_stream_factory,
    )

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Configure camera with custom ROI, FPS, calibration, and test-stream label
            reg = await client.post(
                "/api/v1/vision/cameras",
                json={
                    "id": "CAM-M01",
                    "label": "Mithi Live Bench",
                    "sector": "Sector M01",
                    "city": "mumbai",
                    "boom_id": "M01",
                    "rtsp_url": "rtsp://op:Secret123@127.0.0.1:8554/test",
                    "inference_fps": 2.0,
                    "inference_width": 320,
                    "roi_box_normalized": [0.1, 0.2, 0.9, 0.8],
                    "roi_calibration_factor": 1.1,
                    "is_test_stream": True,
                },
            )
            assert reg.status_code == 200
            assert reg.json()["roi_box_normalized"] == [0.1, 0.2, 0.9, 0.8]

            # 2. Connect -> duplicate /connect must NOT open a second capture!
            c1 = await client.post("/api/v1/vision/cameras/CAM-M01/connect")
            c2 = await client.post("/api/v1/vision/cameras/CAM-M01/connect")
            assert c1.status_code == 200 and c2.status_code == 200

            deadline = time.time() + 2.0
            cam_live = None
            while time.time() < deadline:
                cams = (await client.get("/api/v1/vision/cameras")).json()
                cam_live = next(c for c in cams if c["id"] == "CAM-M01")
                if cam_live["realtime_state"] == "CONNECTED" and cam_live["last_frame_at"]:
                    break
                await asyncio.sleep(0.05)

            assert cam_live is not None
            assert cam_live["realtime_state"] == "CONNECTED"
            assert cam_live["status"] == "Connected"
            assert cam_live["feed_label"] == "TEST STREAM"
            assert cam_live["live_stream_url"] == "/api/v1/vision/cameras/CAM-M01/stream"
            assert state["open_count"] == 1

            # 3. Real live snapshot serves JPEG
            snap = await client.get("/api/v1/vision/cameras/CAM-M01/snapshot")
            assert snap.status_code == 200
            assert snap.headers["content-type"].startswith("image/jpeg")
            assert len(snap.content) > 500

            # 4. Toggle analysis on missing YOLO weights -> gracefully runs & reports DETECTION UNAVAILABLE
            an = await client.post("/api/v1/vision/cameras/CAM-M01/analysis/start")
            assert an.status_code == 200
            assert an.json()["analysis_active"] is True
            assert an.json()["detection_label"] == "DETECTION UNAVAILABLE"
            await asyncio.sleep(0.6)

            # 5. Simulate sudden stream interruption followed by recovery
            state["fail_after"] = state["reads"]  # interrupt next read
            await asyncio.sleep(0.25)
            # Recover stream immediately so retry succeeds
            state["fail_after"] = 999999

            deadline = time.time() + 2.5
            recovered = None
            while time.time() < deadline:
                cams = (await client.get("/api/v1/vision/cameras")).json()
                recovered = next(c for c in cams if c["id"] == "CAM-M01")
                if recovered["realtime_state"] == "CONNECTED" and state["open_count"] >= 2:
                    break
                await asyncio.sleep(0.05)

            assert recovered is not None
            assert recovered["realtime_state"] == "CONNECTED"
            assert state["open_count"] >= 2  # reconnected cleanly

            # Disconnect alert created automatically & deduplicated without exposing Secret123
            alerts_res = await client.get("/api/v1/alerts")
            assert alerts_res.status_code == 200
            alerts_json = alerts_res.json()
            assert alerts_json["total"] >= 1
            assert "Secret123" not in json.dumps(alerts_json)

            # 6. Explicit operator disconnect releases resources cleanly
            disc = await client.post("/api/v1/vision/cameras/CAM-M01/disconnect")
            assert disc.status_code == 200
            assert disc.json()["realtime_state"] == "DISCONNECTED"
            assert disc.json()["stream_active"] is False
            assert state["released_count"] >= 1

    try:
        asyncio.run(_run())
    finally:
        app.state.stream_manager.shutdown_all()


def test_stage10_roi_calibration_never_outputs_mass() -> None:
    """Verify ROI calibration factor scales 2D surface coverage while never claiming kg mass."""
    from app.modules.vision.schemas import DetectedObject

    det = DetectedObject(
        label="floating_waste",
        confidence=0.91,
        bbox_xyxy=[0.0, 0.0, 500.0, 500.0],
        bbox_normalized=[0.0, 0.0, 0.5, 0.5],
        track_id=7,
    )
    est = VisionEngine.estimate_boom_fill(
        width=1000,
        height=1000,
        detections=[det],
        weights_available=True,
        boom_id="M01",
        roi_normalized=[0.0, 0.0, 1.0, 1.0],
        calibration_factor=1.2,
    )
    # 500x500 / 1000x1000 = 25% * 1.2 = 30.0%
    assert est.estimated_surface_coverage_pct == 30.0
    assert est.calibration_factor == 1.2
    assert est.is_mass_estimate is False
