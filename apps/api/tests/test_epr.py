"""Tests for Stage 8 EPR Digital Ledger, Weighbridge Separation, SHA-256 Chain, and CSV Export."""

import asyncio
import json
from pathlib import Path

import cv2
import httpx
import numpy as np
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app


def _make_jpeg_bytes() -> bytes:
    img = np.full((120, 160, 3), (40, 100, 130), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _epr_settings(tmp_path: Path, gemini_key: str = "") -> Settings:
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'epr_test.db').as_posix()}",
        field_uploads_dir=str(tmp_path / "field_uploads"),
        gemini_api_key=gemini_key,
    )


def test_epr_batch_lifecycle_field_integration_and_csv(tmp_path: Path, monkeypatch) -> None:
    app = create_app(_epr_settings(tmp_path, gemini_key="fake-gemini"))
    jpg = _make_jpeg_bytes()

    class _MockResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            payload = {
                "image_unclear": False,
                "detected_categories": ["Cat I — Rigid", "Cat III — MLP"],
                "cat_1_rigid_plastics_pct": 30.0,
                "cat_2_flexible_plastics_pct": 10.0,
                "cat_3_mlp_wrappers_pct": 40.0,
                "mud_algae_fouling_pct": 15.0,
                "other_unclassifiable_pct": 5.0,
                "visual_observations": ["Sample bottles and wrappers"],
                "fouling_estimate_note": "Light silt",
                "image_quality_warnings": [],
            }
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}

    class _MockClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, *args, **kwargs):
            return _MockResp()

    monkeypatch.setattr(httpx, "Client", _MockClient)

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Field submission unconfirmed -> cannot create batch yet
            sub_res = await client.post(
                "/api/v1/field/submissions",
                files={"image": ("waste.jpg", jpg, "image/jpeg")},
                data={"city": "mumbai", "location_source": "UNAVAILABLE"},
            )
            assert sub_res.status_code == 200
            sub_id = sub_res.json()["id"]

            blocked = await client.post(f"/api/v1/epr/batches/from-field/{sub_id}", json={})
            assert blocked.status_code == 400

            # 2. Worker confirms classification -> batch creation succeeds (NOT WEIGHED, missing GPS)
            conf = await client.post(
                f"/api/v1/field/submissions/{sub_id}/confirm",
                json={
                    "cat_1_rigid_plastics_pct": 40.0,
                    "cat_2_flexible_plastics_pct": 10.0,
                    "cat_3_mlp_wrappers_pct": 40.0,
                    "mud_algae_fouling_pct": 10.0,
                    "other_unclassifiable_pct": 0.0,
                    "correction_note": "Verified by field worker",
                },
            )
            assert conf.status_code == 200

            batch_res = await client.post(
                f"/api/v1/epr/batches/from-field/{sub_id}",
                json={"notes": "Initial confirmed field batch"},
            )
            assert batch_res.status_code == 200
            batch = batch_res.json()
            batch_id = batch["id"]
            assert batch["measurement_status"] == "NOT WEIGHED"
            assert batch["measured_weight_kg"] is None
            assert batch["gps_lat"] is None
            assert batch["ai_estimates"]["data_label"] == "AI ESTIMATE"
            assert batch["material_categories"]["cat_1_rigid_pct"] == 40.0

            # Duplicate batch from same field submission prevented (409)
            dup_field = await client.post(f"/api/v1/epr/batches/from-field/{sub_id}", json={})
            assert dup_field.status_code == 409

            # 3. Duplicate token prevention on manual batch creation + invalid weight validation
            bad_weight = await client.post(
                "/api/v1/epr/batches",
                json={
                    "city": "jaipur",
                    "collection_location": "Amanishah Weir",
                    "material_categories": {
                        "cat_1_rigid_pct": 50,
                        "cat_2_flexible_pct": 20,
                        "cat_3_multilayer_pct": 20,
                        "contaminated_pct": 10,
                        "other_unclassified_pct": 0,
                    },
                    "initial_weight": {"weight_kg": -10, "measurement_method": "weighbridge"},
                },
            )
            assert bad_weight.status_code == 422

            man_res = await client.post(
                "/api/v1/epr/batches",
                json={
                    "client_batch_token": "man-tok-1",
                    "city": "jaipur",
                    "collection_location": "Amanishah Weir",
                    "destination_id": "DST-JAI-BIT-01",
                    "material_categories": {
                        "cat_1_rigid_pct": 50,
                        "cat_2_flexible_pct": 20,
                        "cat_3_multilayer_pct": 20,
                        "contaminated_pct": 10,
                        "other_unclassified_pct": 0,
                    },
                },
            )
            assert man_res.status_code == 200
            man_batch = man_res.json()
            # Demo destination from Stage 5 must be marked UNVERIFIED
            assert man_batch["facility_verification_status"] == "UNVERIFIED"

            dup_man = await client.post(
                "/api/v1/epr/batches",
                json={
                    "client_batch_token": "man-tok-1",
                    "city": "jaipur",
                    "collection_location": "Amanishah Weir",
                    "material_categories": {
                        "cat_1_rigid_pct": 50,
                        "cat_2_flexible_pct": 20,
                        "cat_3_multilayer_pct": 20,
                        "contaminated_pct": 10,
                        "other_unclassified_pct": 0,
                    },
                },
            )
            assert dup_man.status_code == 200
            assert dup_man.json()["duplicate_prevented"] is True

            # 4. Unweighed batch contributes 0 to measured tonnage; add actual weighbridge record
            ov0 = (await client.get("/api/v1/epr/overview")).json()
            assert ov0["stats"]["total_batches"] == 2
            assert ov0["stats"]["unweighed_batches"] == 2
            assert ov0["stats"]["total_actually_weighed_kg"] == 0.0

            w_res = await client.post(
                f"/api/v1/epr/batches/{batch_id}/weight",
                json={
                    "weight_kg": 250.0,
                    "measurement_method": "weighbridge",
                    "operator_confirmation": "Scale Operator 1",
                },
            )
            assert w_res.status_code == 200
            assert w_res.json()["measurement_status"] == "WEIGHED"
            assert w_res.json()["measured_weight_kg"] == 250.0

            ov1 = (await client.get("/api/v1/epr/overview")).json()
            assert ov1["stats"]["total_actually_weighed_kg"] == 250.0
            assert ov1["stats"]["cat_1_weighed_kg"] == 100.0  # 40% of 250kg
            assert ov1["stats"]["cat_3_weighed_kg"] == 100.0  # 40% of 250kg
            assert ov1["stats"]["unweighed_batches"] == 1
            assert ov1["stats"]["ledger_integrity"]["integrity_status"] == "VALID"

            # 5. Append correction event without altering history + advance processing
            corr = await client.post(
                f"/api/v1/epr/batches/{batch_id}/correct",
                json={
                    "correction_reason": "Tare weight recalibration (-10 kg)",
                    "weight_correction": {
                        "weight_kg": 240.0,
                        "measurement_method": "weighbridge",
                    },
                },
            )
            assert corr.status_code == 200
            assert corr.json()["measured_weight_kg"] == 240.0
            assert any(
                ev["event_type"] == "CORRECTION_RECORDED"
                for ev in corr.json()["ledger_events"]
            )

            # Processing requires destination + receipt confirmation + processed weight
            bad_proc = await client.post(
                f"/api/v1/epr/batches/{batch_id}/processing",
                json={"processing_status": "RECEIVED"},
            )
            assert bad_proc.status_code == 400

            good_proc = await client.post(
                f"/api/v1/epr/batches/{batch_id}/processing",
                json={
                    "processing_status": "PROCESSED",
                    "destination_id": "DST-MUM-BIT-01",
                    "dispatch_timestamp": "2026-11-29T00:10:00+00:00",
                    "receipt_confirmed_at": "2026-11-29T01:00:00+00:00",
                    "processed_weight_kg": 232.0,
                    "processing_notes": "Shredded for demo bitumen mix",
                },
            )
            assert good_proc.status_code == 200
            assert good_proc.json()["processing_status"] == "PROCESSED"
            assert good_proc.json()["facility_verification_status"] == "UNVERIFIED"

            # 6. CSV exports
            for scope in (
                "all_batches",
                "weighed_batches",
                "unweighed_batches",
                "category_breakdown",
                "processing_status",
                "audit_history",
            ):
                csv_res = await client.get("/api/v1/epr/export", params={"scope": scope})
                assert csv_res.status_code == 200
                assert "text/csv" in csv_res.headers["content-type"]
                assert len(csv_res.text.splitlines()) >= 2

    asyncio.run(_run())


def test_sha256_ledger_tampering_detection(tmp_path: Path) -> None:
    app = create_app(_epr_settings(tmp_path))

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            res = await client.post(
                "/api/v1/epr/batches",
                json={
                    "city": "mumbai",
                    "collection_location": "Mithi M01 Staging",
                    "material_categories": {
                        "cat_1_rigid_pct": 100,
                        "cat_2_flexible_pct": 0,
                        "cat_3_multilayer_pct": 0,
                        "contaminated_pct": 0,
                        "other_unclassified_pct": 0,
                    },
                    "initial_weight": {"weight_kg": 120.0, "measurement_method": "floor_scale"},
                },
            )
            assert res.status_code == 200

            v1 = (await client.get("/api/v1/epr/ledger/verify")).json()
            assert v1["integrity_status"] == "VALID"
            assert v1["total_records_checked"] == 2
            assert v1["invalid_records"] == 0

            # Simulate unauthorized tampering of historical row payload directly in DB
            gen = app.dependency_overrides[get_db]()
            db = next(gen)
            try:
                db.execute(
                    text(
                        "UPDATE epr_ledger_events SET payload_json = :tampered WHERE seq = 2"
                    ),
                    {"tampered": '{"tampered":true}'},
                )
                db.commit()
            finally:
                try:
                    next(gen)
                except StopIteration:
                    pass

            v2 = (await client.get("/api/v1/epr/ledger/verify")).json()
            assert v2["integrity_status"] == "TAMPER_DETECTED"
            assert v2["invalid_records"] == 1
            assert len(v2["corrupted_event_ids"]) == 1

    asyncio.run(_run())
