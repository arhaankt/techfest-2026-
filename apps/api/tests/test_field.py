"""Tests for Stage 6 Field Operations PWA backend, Gemini Vision, GPS, and routing rules."""

import asyncio
import json
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.core.config import Settings
from app.main import create_app


def _make_jpeg_bytes() -> bytes:
    img = np.full((200, 300, 3), (35, 110, 145), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _field_settings(tmp_path: Path, gemini_key: str = "") -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'field_test.db').as_posix()}",
        field_uploads_dir=str(tmp_path / "field_uploads"),
        gemini_api_key=gemini_key,
    )


def test_missing_gemini_key_and_invalid_gps_and_duplicate_prevention(tmp_path: Path) -> None:
    app = create_app(_field_settings(tmp_path, gemini_key=""))
    jpg = _make_jpeg_bytes()

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Invalid GPS rejected (lat > 90)
            bad_gps = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("capture.jpg", jpg, "image/jpeg")},
                data={
                    "city": "mumbai",
                    "gps_lat": "120.0",
                    "gps_lng": "72.8",
                    "location_source": "LIVE",
                },
            )
            assert bad_gps.status_code == 400

            # 2. Missing GEMINI_API_KEY -> AI unavailable, no fake results, submission persisted
            res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("capture.jpg", jpg, "image/jpeg")},
                data={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "gps_lat": "19.0715",
                    "gps_lng": "72.8665",
                    "gps_accuracy_m": "12.5",
                    "location_source": "LIVE",
                    "worker_note": "Offline retry check",
                    "client_submission_token": "tok-dedup-123",
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["ai_analysis"]["status"] == "unavailable"
            assert body["ai_analysis"]["data_label"] == "UNAVAILABLE"
            assert body["ai_analysis"]["estimated_composition"] is None
            assert body["location"]["location_source"] == "LIVE"
            assert body["location"]["accuracy_m"] == 12.5
            assert body["duplicate_submission_prevented"] is False

            # Image persisted and served
            img_res = await client.get(body["image_url"])
            assert img_res.status_code == 200

            # 3. Duplicate submission prevention via client_submission_token
            dup_res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("capture.jpg", jpg, "image/jpeg")},
                data={
                    "city": "mumbai",
                    "location_source": "UNAVAILABLE",
                    "client_submission_token": "tok-dedup-123",
                },
            )
            assert dup_res.status_code == 200
            dup_body = dup_res.json()
            assert dup_body["id"] == body["id"]
            assert dup_body["duplicate_submission_prevented"] is True

            # 4. Worker manual confirmation triggering fouling (>40%) & Cat III (>50%) routing rules
            # Wait: 42% fouling + 52% Cat III + 6% other = 100%
            conf_res = await client.post(
                f"/api/v1/field/submissions/{body['id']}/confirm",
                json={
                    "cat_1_rigid_plastics_pct": 0.0,
                    "cat_2_flexible_plastics_pct": 0.0,
                    "cat_3_mlp_wrappers_pct": 52.0,
                    "mud_algae_fouling_pct": 42.0,
                    "other_unclassifiable_pct": 6.0,
                    "correction_note": "Heavy wet MLP wrappers observed",
                },
            )
            assert conf_res.status_code == 200
            conf_body = conf_res.json()
            assert conf_body["worker_confirmed"] is True
            assert conf_body["worker_classification"]["data_label"] == "MANUALLY CONFIRMED"
            assert conf_body["fouling_alert"] is True
            assert conf_body["cat3_alert"] is True
            assert conf_body["routing_recommendation"]["auto_dispatched"] is False
            assert conf_body["routing_recommendation"]["fouling_review_required"] is True
            assert conf_body["routing_recommendation"]["cat3_specialist_required"] is True

            # 5. Desktop Command Centre stats reflect real submission cleanly
            stats_res = await client.get("/api/v1/field/stats", params={"city": "mumbai"})
            assert stats_res.status_code == 200
            stats = stats_res.json()
            assert stats["total_submissions"] == 1
            assert stats["pending_confirmations"] == 0
            assert stats["ai_unavailable_or_failed"] == 1
            assert stats["location_enabled"] == 1
            assert stats["fouling_alerts"] == 1
            assert stats["cat3_alerts"] == 1

    asyncio.run(_run())


def test_gemini_vision_success_and_failure_handling(tmp_path: Path, monkeypatch) -> None:
    from app.modules.gis import routing_engine

    monkeypatch.setattr(routing_engine, "_query_osrm_route", lambda *args, **kwargs: None)
    app = create_app(_field_settings(tmp_path, gemini_key="fake-test-key-xyz"))
    jpg = _make_jpeg_bytes()

    # Case 1: Gemini returns structured waste estimate (Cat III > 50%)
    class _OkResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            payload = {
                "image_unclear": False,
                "detected_categories": ["Cat III — MLP Wrappers", "Cat I — Rigid"],
                "cat_1_rigid_plastics_pct": 15.0,
                "cat_2_flexible_plastics_pct": 15.0,
                "cat_3_mlp_wrappers_pct": 55.0,
                "mud_algae_fouling_pct": 10.0,
                "other_unclassifiable_pct": 5.0,
                "visual_observations": ["Numerous laminated snack wrappers visible"],
                "fouling_estimate_note": "Light surface silt (~10% visible coverage)",
                "image_quality_warnings": [],
                "uncertainty_note": "Overlapping layers may obscure lower fragments",
            }
            return {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(payload)}]}}
                ]
            }

    class _MockClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, *args, **kwargs) -> _OkResp:
            return _OkResp()

    monkeypatch.setattr(httpx, "Client", _MockClient)

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("mlp.jpg", jpg, "image/jpeg")},
                data={
                    "city": "jaipur",
                    "gps_lat": "26.9535",
                    "gps_lng": "75.7745",
                    "location_source": "LIVE",
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["ai_analysis"]["status"] == "completed"
            assert body["ai_analysis"]["data_label"] == "AI ESTIMATE"
            assert body["ai_analysis"]["estimated_composition"]["cat_3_mlp_wrappers_pct"] == 55.0
            assert body["cat3_alert"] is True
            assert body["fouling_alert"] is False
            assert body["routing_recommendation"]["recommended_destination_name"] is not None

            # Case 2: Gemini API rate limit failure (HTTP 429) -> no fake detections, key never leaked
            class _RateLimitResp:
                status_code = 429

            class _RateLimitClient(_MockClient):
                def post(self, *args, **kwargs):
                    return _RateLimitResp()

            monkeypatch.setattr(httpx, "Client", _RateLimitClient)
            retry_res = await client.post(f"/api/v1/field/submissions/{body['id']}/analyze")
            assert retry_res.status_code == 200
            retry_body = retry_res.json()
            assert retry_body["ai_analysis"]["status"] == "failed"
            assert retry_body["ai_analysis"]["data_label"] == "UNAVAILABLE"
            assert "fake-test-key-xyz" not in (retry_body["ai_analysis"]["error_detail"] or "")

    asyncio.run(_run())
