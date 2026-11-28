"""Tests for Stage 7 Telegram Alerts, Automatic Rules, Deduplication, and Response Lifecycle."""

import asyncio
import json
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.api.routes.environment import get_weather_client
from app.core.config import Settings
from app.core.database import SessionLocal
from app.main import create_app
from app.modules.alerts.telegram_client import reset_telegram_rate_limiter
from app.modules.vision.models import CameraConfigRecord
from tests.test_environment import _MockWeatherClient


def _make_jpeg_bytes() -> bytes:
    img = np.full((160, 240, 3), (45, 95, 130), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _alert_settings(
    tmp_path: Path,
    *,
    bot_token: str = "",
    chat_id: str = "",
    gemini_key: str = "",
    cooldown_s: int = 900,
) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'alerts_test.db').as_posix()}",
        field_uploads_dir=str(tmp_path / "field_uploads"),
        telegram_bot_token=bot_token,
        telegram_chat_id=chat_id,
        gemini_api_key=gemini_key,
        alert_boom_fill_threshold_pct=80.0,
        alert_telegram_cooldown_seconds=cooldown_s,
    )


def test_telegram_status_and_test_message_with_mocks(tmp_path: Path, monkeypatch) -> None:
    reset_telegram_rate_limiter()

    # 1. Missing credentials -> NOT CONFIGURED (never leaks or invents success)
    app_unconf = create_app(_alert_settings(tmp_path))

    async def _run_unconf() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_unconf),
            base_url="http://testserver",
        ) as client:
            st = await client.get("/api/v1/alerts/telegram/status")
            assert st.status_code == 200
            assert st.json()["status"] == "NOT CONFIGURED"
            assert st.json()["token_configured"] is False

            tst = await client.post("/api/v1/alerts/telegram/test")
            assert tst.status_code == 200
            assert tst.json()["sent"] is False
            assert tst.json()["delivery_status"] == "not_configured"

    asyncio.run(_run_unconf())

    # 2. Mocked Telegram getMe + sendMessage success (token never exposed in response)
    sent_payloads: list[dict] = []

    class _MockResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode()
            self.text = json.dumps(payload)

        def json(self) -> dict:
            return self._payload

    class _MockTgClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url, *args, **kwargs):
            assert "/getMe" in str(url)
            return _MockResp(
                200,
                {"ok": True, "result": {"id": 999111, "username": "tideloop_test_bot"}},
            )

        def post(self, url, *args, **kwargs):
            assert "/sendMessage" in str(url)
            sent_payloads.append(kwargs.get("json") or {})
            return _MockResp(200, {"ok": True, "result": {"message_id": 4201}})

    monkeypatch.setattr(httpx, "Client", _MockTgClient)
    app_ok = create_app(
        _alert_settings(tmp_path, bot_token="123456:SECRET_TG_TOKEN", chat_id="-100999888")
    )

    async def _run_ok() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_ok),
            base_url="http://testserver",
        ) as client:
            st = await client.get("/api/v1/alerts/telegram/status")
            assert st.status_code == 200
            st_b = st.json()
            assert st_b["status"] == "CONNECTED"
            assert st_b["bot_username"] == "@tideloop_test_bot"
            assert "SECRET_TG_TOKEN" not in json.dumps(st_b)
            assert "-100999888" not in json.dumps(st_b)

            tst = await client.post("/api/v1/alerts/telegram/test")
            assert tst.status_code == 200
            tst_b = tst.json()
            assert tst_b["sent"] is True
            assert tst_b["delivery_status"] == "delivered"
            assert tst_b["telegram_message_id"] == 4201
            assert len(sent_payloads) == 1

    asyncio.run(_run_ok())


def test_automatic_alert_rules_deduplication_and_response_lifecycle(
    tmp_path: Path, monkeypatch
) -> None:
    reset_telegram_rate_limiter()
    sent_messages: list[str] = []

    class _MockResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload
            self.content = json.dumps(payload).encode()
            self.text = json.dumps(payload)

        def json(self) -> dict:
            return self._payload

    class _MockMultiClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, *args, **kwargs):
            s_url = str(url)
            if "generativelanguage.googleapis.com" in s_url:
                gemini_payload = {
                    "image_unclear": False,
                    "detected_categories": ["Cat III — MLP wrappers", "Mud/algae"],
                    "cat_1_rigid_plastics_pct": 5.0,
                    "cat_2_flexible_plastics_pct": 0.0,
                    "cat_3_mlp_wrappers_pct": 52.0,
                    "mud_algae_fouling_pct": 43.0,
                    "other_unclassifiable_pct": 0.0,
                    "visual_observations": ["Wet laminated wrappers with algae"],
                    "fouling_estimate_note": "Heavy algal fouling",
                    "image_quality_warnings": [],
                }
                return _MockResp(
                    200,
                    {"candidates": [{"content": {"parts": [{"text": json.dumps(gemini_payload)}]}}]},
                )
            if "api.telegram.org" in s_url:
                body = kwargs.get("json") or {}
                sent_messages.append(body.get("text", ""))
                return _MockResp(200, {"ok": True, "result": {"message_id": 700 + len(sent_messages)}})
            raise AssertionError(f"Unexpected POST URL: {s_url}")

    monkeypatch.setattr(httpx, "Client", _MockMultiClient)
    from app.modules.gis import routing_engine

    monkeypatch.setattr(routing_engine, "_query_osrm_route", lambda *args, **kwargs: None)

    settings = _alert_settings(
        tmp_path,
        bot_token="123:ABC_BOT",
        chat_id="-100555",
        gemini_key="fake-gemini-key",
    )
    app = create_app(settings)
    stub_weather = _MockWeatherClient(settings, available=True)
    app.dependency_overrides[get_weather_client] = lambda: stub_weather
    jpg = _make_jpeg_bytes()

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # Rule 1: Boom fill threshold exceeded
            b1 = await client.put(
                "/api/v1/gis/booms/M01",
                json={"latest_fill_estimate_pct": 86.0, "operational_status": "critical"},
            )
            assert b1.status_code == 200
            # Duplicate unchanged boom fill call should deduplicate (no extra alert/Telegram)
            b2 = await client.put(
                "/api/v1/gis/booms/M01",
                json={"latest_fill_estimate_pct": 86.0},
            )
            assert b2.status_code == 200

            # Rule 2 & 3: Gemini AI fouling >40% and Cat III >50% + Rule 4: Confirmed routing alert
            f_res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("field.jpg", jpg, "image/jpeg")},
                data={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "gps_lat": "19.0715",
                    "gps_lng": "72.8665",
                    "location_source": "LIVE",
                },
            )
            assert f_res.status_code == 200
            sub_id = f_res.json()["id"]

            conf_res = await client.post(
                f"/api/v1/field/submissions/{sub_id}/confirm",
                json={
                    "cat_1_rigid_plastics_pct": 5.0,
                    "cat_2_flexible_plastics_pct": 0.0,
                    "cat_3_mlp_wrappers_pct": 52.0,
                    "mud_algae_fouling_pct": 43.0,
                    "other_unclassifiable_pct": 0.0,
                    "correction_note": "Confirmed on site",
                },
            )
            assert conf_res.status_code == 200

            # Rule 5: Environmental simulation HIGH/CRITICAL alert (must be labelled SIMULATED)
            sim_res = await client.post(
                "/api/v1/environment/simulation",
                json={
                    "city": "mumbai",
                    "enabled": True,
                    "rainfall_profile": "extreme_rain",
                    "mumbai_high_tide": True,
                    "simulated_boom_fill_pct": 92,
                    "jaipur_heavy_runoff": False,
                },
            )
            assert sim_res.status_code == 200

            # List all alerts
            alerts_res = await client.get("/api/v1/alerts")
            assert alerts_res.status_code == 200
            alerts_body = alerts_res.json()
            event_types = {a["event_type"] for a in alerts_body["alerts"]}
            assert "boom_fill_threshold" in event_types
            assert "field_fouling" in event_types
            assert "field_cat3" in event_types
            assert "field_routing" in event_types
            assert "environmental_risk" in event_types

            # Ensure simulated env risk alert is labelled SIMULATED
            env_alert = next(a for a in alerts_body["alerts"] if a["event_type"] == "environmental_risk")
            assert env_alert["data_provenance"] == "SIMULATED"
            assert env_alert["telegram_delivery_status"] == "delivered"

            # Ensure boom_fill_threshold was deduplicated to 1 record
            boom_alerts = [a for a in alerts_body["alerts"] if a["event_type"] == "boom_fill_threshold"]
            assert len(boom_alerts) == 1

            # Acknowledge & Resolve lifecycle
            target_id = boom_alerts[0]["id"]
            ack_res = await client.post(
                f"/api/v1/alerts/{target_id}/acknowledge",
                json={"acknowledged_by": "Duty Officer A", "note": "Reviewing M01"},
            )
            assert ack_res.status_code == 200
            assert ack_res.json()["status"] == "Acknowledged"
            assert ack_res.json()["acknowledged_by"] == "Duty Officer A"

            res_res = await client.post(
                f"/api/v1/alerts/{target_id}/resolve",
                json={"resolved_by": "Duty Officer A", "resolution_notes": "Skimmer crew cleared boom"},
            )
            assert res_res.status_code == 200
            assert res_res.json()["status"] == "Resolved"
            assert res_res.json()["resolution_notes"] == "Skimmer crew cleared boom"

            hist_res = await client.get(f"/api/v1/alerts/{target_id}/history")
            assert hist_res.status_code == 200
            actions = [h["action"] for h in hist_res.json()]
            assert actions == ["created", "telegram_delivered", "acknowledged", "resolved"]

    asyncio.run(_run())


def test_camera_disconnect_alert_only_when_previously_connected(
    tmp_path: Path, monkeypatch
) -> None:
    reset_telegram_rate_limiter()
    settings = _alert_settings(tmp_path)
    app = create_app(settings)

    # Mock OpenCV VideoCapture probe to fail
    from app.modules.vision.cv_engine import VisionEngine

    monkeypatch.setattr(
        VisionEngine,
        "probe_rtsp_stream",
        lambda self, url: (False, "RTSP connection timed out", None),
    )

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # Unconfigured camera probe -> Not Configured, NO alert
            p0 = await client.post("/api/v1/vision/cameras/CAM-M01/probe")
            assert p0.status_code == 200
            assert p0.json()["status"] == "Not Configured"
            assert (await client.get("/api/v1/alerts")).json()["total"] == 0

            # Configure RTSP URL -> initial state Disconnected -> probe failure does NOT fire alert
            await client.put(
                "/api/v1/vision/cameras/CAM-M01",
                json={"rtsp_url": "rtsp://192.0.2.55:554/stream"},
            )
            p1 = await client.post("/api/v1/vision/cameras/CAM-M01/probe")
            assert p1.json()["status"] == "Disconnected"
            assert (await client.get("/api/v1/alerts")).json()["total"] == 0

            # Simulate camera previously Connected, then probe fails -> MUST fire camera_disconnected alert
            override_get_db = app.dependency_overrides
            from app.core.database import get_db

            gen = override_get_db[get_db]()
            db = next(gen)
            try:
                cam = db.get(CameraConfigRecord, "CAM-M01")
                assert cam is not None
                cam.last_status = "Connected"
                db.commit()
            finally:
                try:
                    next(gen)
                except StopIteration:
                    pass

            p2 = await client.post("/api/v1/vision/cameras/CAM-M01/probe")
            assert p2.json()["status"] == "Disconnected"
            alerts = (await client.get("/api/v1/alerts")).json()["alerts"]
            assert len(alerts) == 1
            assert alerts[0]["event_type"] == "camera_disconnected"
            assert alerts[0]["data_provenance"] == "LIVE"

    asyncio.run(_run())
