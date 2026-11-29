"""Tests for Stage 10 Final Refinement: Recorded MP4 Analysis, Mobile Live Camera WS, Model Inspection."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import httpx
import numpy as np
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.alerts.telegram_client import reset_telegram_rate_limiter


def _dual_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'dual_source.db').as_posix()}",
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        yolo_model_path=str(tmp_path / "missing_weights.pt"),
        vision_max_video_bytes=5 * 1024 * 1024,
        vision_max_video_seconds=60.0,
        telegram_bot_token="",
        telegram_chat_id="",
    )


def _make_sample_mp4_bytes(tmp_path: Path) -> bytes:
    mp4_path = tmp_path / "sample_river.mp4"
    writer = cv2.VideoWriter(
        str(mp4_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (320, 240),
    )
    assert writer.isOpened()
    for idx in range(15):  # 1.5 seconds at 10 fps
        frame = np.full((240, 320, 3), (30 + idx * 4, 80, 130), dtype=np.uint8)
        cv2.putText(frame, f"MP4-{idx}", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        writer.write(frame)
    writer.release()
    data = mp4_path.read_bytes()
    assert len(data) > 500
    return data


def _make_jpeg_bytes(idx: int = 1) -> bytes:
    frame = np.full((240, 320, 3), (40, 100 + idx * 5, 140), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", frame)
    assert ok
    return buf.tobytes()


def test_part_a_recorded_mp4_analysis_and_reports(tmp_path: Path) -> None:
    """Verify MP4 validation, frame extraction, timestamps, ROI metadata, video playback, and CSV/JSON export."""
    app = create_app(_dual_settings(tmp_path))
    mp4_bytes = _make_sample_mp4_bytes(tmp_path)

    with TestClient(app) as client:
        # 1. Reject non-MP4 file
        bad = client.post(
            "/api/v1/vision/videos/analyze",
            files={"file": ("clip.avi", mp4_bytes, "video/x-msvideo")},
            data={"city": "mumbai"},
        )
        assert bad.status_code == 400

        # 2. Upload valid MP4 and sample at 2.0 fps
        res = client.post(
            "/api/v1/vision/videos/analyze",
            files={"file": ("mithi_sample.mp4", mp4_bytes, "video/mp4")},
            data={
                "city": "mumbai",
                "boom_id": "M01",
                "sample_fps": "2.0",
                "roi_json": json.dumps([0.1, 0.2, 0.9, 0.8]),
                "calibration_factor": "1.1",
                "use_bytetrack": "true",
            },
        )
        assert res.status_code == 200
        body = res.json()
        vid_id = body["id"]
        assert body["source_label"] == "RECORDED VIDEO ANALYSIS"
        assert body["detection_label"] == "DETECTION UNAVAILABLE"
        assert body["frames_processed"] >= 2
        assert body["is_mass_estimate"] is False
        assert body["roi_box_normalized"] == [0.1, 0.2, 0.9, 0.8]
        assert body["frame_results"][0]["video_timestamp_sec"] == 0.0
        assert body["frame_results"][0]["annotated_image_url"]

        # Verify uploaded video & annotated frame serve cleanly
        assert client.get(body["video_url"]).status_code == 200
        assert client.get(body["frame_results"][0]["annotated_image_url"]).status_code == 200

        # Verify persisted history list & detail lookup
        hist = client.get("/api/v1/vision/videos", params={"city": "mumbai"})
        assert hist.status_code == 200
        assert any(v["id"] == vid_id for v in hist.json())

        # Verify CSV & JSON downloadable reports
        csv_rep = client.get(f"/api/v1/vision/videos/{vid_id}/report", params={"format": "csv"})
        assert csv_rep.status_code == 200
        assert "RECORDED VIDEO ANALYSIS" in csv_rep.text
        assert vid_id in csv_rep.text

        json_rep = client.get(f"/api/v1/vision/videos/{vid_id}/report", params={"format": "json"})
        assert json_rep.status_code == 200
        assert json_rep.json()["id"] == vid_id


def test_part_b_and_e_mobile_live_camera_ws_auth_and_model_inspection(tmp_path: Path) -> None:
    """Verify LIVE TEST CAMERA auth, WS frame ingest, alerts, disconnect cleanup, and Part E model status."""
    reset_telegram_rate_limiter()
    app = create_app(_dual_settings(tmp_path))

    with TestClient(app) as client:
        # 1. Part E honest model inspection when no .pt weights exist
        st = client.get("/api/v1/vision/status").json()
        assert st["detection_label"] == "DETECTION UNAVAILABLE"
        assert st["model_load_verified"] is False
        assert st["model_architecture"] is None
        assert st["supported_classes"] == []
        assert st["supports_waste_detection"] is False
        assert "no yolo model weights" in st["plastic_support_note"].lower()

        # 2. Create authenticated mobile session
        pair_res = client.post(
            "/api/v1/vision/mobile-sessions",
            json={
                "city": "mumbai",
                "boom_id": "M01",
                "label": "Arhaan Android S24",
                "inference_fps": 2.0,
                "inference_width": 320,
            },
        )
        assert pair_res.status_code == 200
        pair = pair_res.json()
        sid = pair["session"]["session_id"]
        ingest_tok = pair["ingest_token"]
        viewer_tok = pair["viewer_token"]
        assert pair["session"]["source_label"] == "LIVE TEST CAMERA"
        assert pair["session"]["realtime_state"] == "CONNECTING"

        # Public listing never leaks tokens
        public_list = client.get("/api/v1/vision/mobile-sessions").text
        assert ingest_tok not in public_list
        assert viewer_tok not in public_list

        # Unauthorized access blocked
        assert client.get(f"/api/v1/vision/mobile-sessions/{sid}").status_code == 401
        assert client.get(f"/api/v1/vision/mobile-sessions/{sid}/snapshot?token=wrong").status_code == 403
        assert client.get(f"/api/v1/vision/mobile-sessions/{sid}/stream?token=wrong").status_code == 403
        assert (
            client.post(
                f"/api/v1/vision/mobile-sessions/{sid}/frame?token=wrong",
                files={"file": ("f.jpg", _make_jpeg_bytes(1), "image/jpeg")},
            ).status_code
            == 403
        )

        # 3. Real WebSocket live JPEG transmission from mobile browser
        with client.websocket_connect(pair["ingest_ws_path"]) as ws:
            ws.send_bytes(_make_jpeg_bytes(1))
            ack1 = ws.receive_json()
            assert ack1["ok"] is True
            assert ack1["realtime_state"] == "CONNECTED"
            assert ack1["frames_received"] == 1
            assert ack1["detection_label"] == "DETECTION UNAVAILABLE"

            ws.send_bytes(_make_jpeg_bytes(2))
            ack2 = ws.receive_json()
            assert ack2["frames_received"] == 2

            # Authorized viewer retrieves real JPEG frame from backend
            snap = client.get(pair["snapshot_path"])
            assert snap.status_code == 200
            assert snap.headers["content-type"].startswith("image/jpeg")
            assert len(snap.content) > 500

        # Closing WS unexpectedly marks DISCONNECTED and logs LIVE TEST CAMERA alert
        detail = client.get(f"/api/v1/vision/mobile-sessions/{sid}?token={viewer_tok}").json()
        assert detail["realtime_state"] == "DISCONNECTED"

        alerts = client.get("/api/v1/alerts").json()
        assert alerts["total"] >= 1
        assert any("LIVE TEST CAMERA" in a["title"] for a in alerts["alerts"])

        # 4. Stop session releases resources and clears frame buffer
        stopped = client.post(f"/api/v1/vision/mobile-sessions/{sid}/stop?token={viewer_tok}")
        assert stopped.status_code == 200
        assert stopped.json()["stream_active"] is False
        assert client.get(pair["snapshot_path"]).status_code == 503
