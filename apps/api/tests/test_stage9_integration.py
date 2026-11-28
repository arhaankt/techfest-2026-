"""Stage 9 Full-System End-to-End Integration & Security Tests."""

import asyncio
import json
from pathlib import Path

import cv2
import httpx
import numpy as np

from app.api.routes.environment import get_weather_client
from app.core.config import Settings
from app.main import create_app
from app.modules.alerts.telegram_client import reset_telegram_rate_limiter
from tests.test_environment import _MockWeatherClient


def _make_jpeg_bytes() -> bytes:
    img = np.full((180, 260, 3), (50, 115, 140), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _integration_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'stage9_e2e.db').as_posix()}",
        field_uploads_dir=str(tmp_path / "field_uploads"),
        vision_uploads_dir=str(tmp_path / "vision_uploads"),
        gemini_api_key="test-secret-gemini-xyz",
        telegram_bot_token="000000:TEST-FAKE-TOKEN",
        telegram_chat_id="-100999888",
        field_max_upload_bytes=1024 * 1024,
    )


def test_stage9_full_field_to_epr_ledger_e2e_workflow(tmp_path: Path, monkeypatch) -> None:
    """Verify Field upload -> Gemini -> Confirm -> Alert -> EPR Batch -> Weight -> Processing -> SHA-256 -> CSV."""
    reset_telegram_rate_limiter()
    settings = _integration_settings(tmp_path)
    app = create_app(settings)
    app.dependency_overrides[get_weather_client] = lambda: _MockWeatherClient(settings, available=True)
    jpg = _make_jpeg_bytes()

    class _MockClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, *args, **kwargs):  # type: ignore[no-untyped-def]
            url_str = str(url)

            class _Resp:
                status_code = 200
                content = b"{}"

                def raise_for_status(self) -> None:
                    return None

                def json(self) -> dict:
                    if "generativelanguage.googleapis.com" in url_str:
                        payload = {
                            "image_unclear": False,
                            "detected_categories": ["Cat III — MLP wrappers"],
                            "cat_1_rigid_plastics_pct": 15.0,
                            "cat_2_flexible_plastics_pct": 15.0,
                            "cat_3_mlp_wrappers_pct": 55.0,
                            "mud_algae_fouling_pct": 10.0,
                            "other_unclassifiable_pct": 5.0,
                            "visual_observations": ["Laminated wrappers near weir"],
                            "fouling_estimate_note": "Low silt",
                            "image_quality_warnings": [],
                        }
                        return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}
                    if "api.telegram.org" in url_str:
                        return {"ok": True, "result": {"message_id": 7001}}
                    return {}

            return _Resp()

        def get(self, url, *args, **kwargs):  # type: ignore[no-untyped-def]
            url_str = str(url)

            class _GetResp:
                status_code = 200

                def raise_for_status(self) -> None:
                    return None

                def json(self) -> dict:
                    if "router.project-osrm.org" in url_str:
                        return {
                            "code": "Ok",
                            "routes": [
                                {
                                    "distance": 5200.0,
                                    "duration": 900.0,
                                    "geometry": {
                                        "type": "LineString",
                                        "coordinates": [[72.8665, 19.0715], [72.9055, 19.049]],
                                    },
                                }
                            ],
                        }
                    return {"ok": True, "result": {"username": "tideloop_test_bot", "first_name": "TideLoop"}}

            return _GetResp()

    monkeypatch.setattr(httpx, "Client", _MockClient)

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Cross-module health, Command Centre, Environment, GIS, and Vision baselines
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            cc = await client.get("/api/v1/command-centre", params={"city": "mumbai"})
            assert cc.status_code == 200

            env_jaipur = await client.get("/api/v1/environment/overview", params={"city": "jaipur"})
            assert env_jaipur.status_code == 200
            assert "tidal" not in env_jaipur.json()["jaipur"]

            gis_mum = await client.get("/api/v1/gis/workspace", params={"city": "mumbai"})
            assert gis_mum.status_code == 200
            assert len(gis_mum.json()["booms"]) == 4

            # 2. Field upload -> Gemini analysis (AI ESTIMATE) -> Confirm (MANUALLY CONFIRMED)
            sub_res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("e2e_waste.jpg", jpg, "image/jpeg")},
                data={
                    "city": "mumbai",
                    "boom_id": "M01",
                    "gps_lat": "19.0715",
                    "gps_lng": "72.8665",
                    "location_source": "LIVE",
                    "worker_note": "E2E field bag near weir",
                    "client_submission_token": "stage9-e2e-token-1",
                },
            )
            assert sub_res.status_code == 200
            sub = sub_res.json()
            sub_id = sub["id"]
            assert sub["ai_analysis"]["data_label"] == "AI ESTIMATE"
            assert sub["location"]["location_source"] == "LIVE"

            conf_res = await client.post(
                f"/api/v1/field/submissions/{sub_id}/confirm",
                json={
                    "cat_1_rigid_plastics_pct": 18.0,
                    "cat_2_flexible_plastics_pct": 12.0,
                    "cat_3_mlp_wrappers_pct": 55.0,
                    "mud_algae_fouling_pct": 10.0,
                    "other_unclassifiable_pct": 5.0,
                    "correction_note": "Confirmed Cat III dominant load",
                },
            )
            assert conf_res.status_code == 200
            assert conf_res.json()["worker_confirmed"] is True
            assert conf_res.json()["cat3_alert"] is True

            # Automatic Cat III Telegram alert triggered cleanly without leaking token
            alerts_res = await client.get("/api/v1/alerts")
            assert alerts_res.status_code == 200
            alerts = alerts_res.json()
            assert alerts["total"] >= 1
            assert len(alerts["alerts"]) >= 1
            assert "TEST-FAKE-TOKEN" not in json.dumps(alerts)

            # 3. Create unique EPR waste batch from confirmed field submission
            batch_res = await client.post(
                f"/api/v1/epr/batches/from-field/{sub_id}",
                json={
                    "collection_location": "Mithi River Weir M01",
                    "actor": "Supervisor A",
                },
            )
            assert batch_res.status_code == 200
            batch = batch_res.json()
            batch_id = batch["id"]
            assert batch_id.startswith("EPR-MUM-")
            assert batch["field_submission_id"] == sub_id
            assert batch["ai_estimates"]["data_label"] == "AI ESTIMATE"
            assert batch["material_categories"]["classification_provenance"] == "MANUALLY CONFIRMED"
            assert batch["measurement_status"] == "NOT WEIGHED"
            assert batch["measured_weight_kg"] is None

            # 4. Weighbridge entry -> Measured tonnage updated in EPR overview
            weight_res = await client.post(
                f"/api/v1/epr/batches/{batch_id}/weight",
                json={
                    "weight_kg": 185.5,
                    "measurement_method": "calibrated_weighbridge",
                    "operator_confirmation": "Scale Operator B",
                    "evidence_attachment": "WB-2026-0091",
                },
            )
            assert weight_res.status_code == 200
            assert weight_res.json()["measurement_status"] == "WEIGHED"
            assert weight_res.json()["measured_weight_kg"] == 185.5

            # 5. Register explicitly VERIFIED facility and complete processing journey
            fac_res = await client.post(
                "/api/v1/epr/facilities",
                json={
                    "name": "Verified Mumbai Co-Processing Plant",
                    "city": "mumbai",
                    "facility_type": "cement_coprocessing",
                    "accepted_categories": ["Cat I", "Cat II", "Cat III"],
                    "lat": 19.12,
                    "lng": 72.91,
                    "is_verified": True,
                },
            )
            assert fac_res.status_code == 200
            fac_id = fac_res.json()["id"]
            assert fac_res.json()["verification_status"] == "VERIFIED"

            for st_payload in [
                {"processing_status": "ROUTED", "destination_id": fac_id, "actor": "Dispatcher"},
                {
                    "processing_status": "RECEIVED",
                    "receipt_confirmed_at": "2026-11-28T19:30:00+00:00",
                    "evidence_document": "GRN-01",
                    "actor": "Receiver",
                },
                {"processing_status": "PROCESSED", "processed_weight_kg": 182.0, "actor": "Plant Mgr"},
            ]:
                p_res = await client.post(f"/api/v1/epr/batches/{batch_id}/processing", json=st_payload)
                assert p_res.status_code == 200

            # 6. Verify entire SHA-256 ledger & same batch ID preserved across detail + overview + CSV
            detail = (await client.get(f"/api/v1/epr/batches/{batch_id}")).json()
            assert detail["id"] == batch_id
            assert detail["processing_status"] == "PROCESSED"
            assert detail["facility_verification_status"] == "VERIFIED"
            assert len(detail["ledger_events"]) == 5

            verify = (await client.get("/api/v1/epr/ledger/verify")).json()
            assert verify["integrity_status"] == "VALID"
            assert verify["valid_records"] == 5

            overview = (await client.get("/api/v1/epr/overview", params={"search": batch_id})).json()
            assert overview["stats"]["total_actually_weighed_kg"] == 185.5
            assert len(overview["batches"]) == 1

            csv_res = await client.get("/api/v1/epr/export", params={"scope": "all_batches"})
            assert csv_res.status_code == 200
            assert batch_id in csv_res.text

    asyncio.run(_run())


def test_stage9_security_rtsp_masking_and_upload_size_limits(tmp_path: Path) -> None:
    """Ensure RTSP passwords are masked, oversized uploads rejected, and keys never leak."""
    app = create_app(_integration_settings(tmp_path))

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Configure RTSP camera with embedded credentials -> password redacted on response
            cam_res = await client.post(
                "/api/v1/vision/cameras",
                json={
                    "id": "CAM-M01",
                    "label": "Mithi Test Cam",
                    "sector": "Sector M01",
                    "city": "mumbai",
                    "boom_id": "M01",
                    "rtsp_url": "rtsp://operator:TopSecretPass99@10.20.30.40:554/live",
                    "enabled": True,
                },
            )
            assert cam_res.status_code == 200
            body_txt = cam_res.text
            assert "TopSecretPass99" not in body_txt
            assert "***@10.20.30.40:554/live" in body_txt

            # 2. Enforce max upload byte limit (1 MB in test settings) on Vision & Field routes
            oversized = b"X" * (1024 * 1024 + 128)
            vis_over = await client.post(
                "/api/v1/vision/detect",
                files={"file": ("huge.jpg", oversized, "image/jpeg")},
            )
            assert vis_over.status_code == 413

            fld_over = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("huge.jpg", oversized, "image/jpeg")},
                data={"city": "mumbai", "location_source": "UNAVAILABLE"},
            )
            assert fld_over.status_code == 413

    asyncio.run(_run())
