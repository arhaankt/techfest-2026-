"""Backend-only Google Gemini Vision waste classification client."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any

import cv2
import httpx
import numpy as np

from app.core.config import Settings
from app.modules.field.schemas import GeminiWasteAnalysis, WasteComposition

GEMINI_PROMPT = """Analyze this coastal/waterway waste photograph for SEA_CURE TideLoop OS 2.0.
Estimate the visible surface percentage breakdown across these five categories (must total 100 if the image is clear):
A. Cat I — Rigid plastics (bottles, containers, crates, hard fragments)
B. Cat II — Flexible plastics (shopping bags, sheets, soft films)
C. Cat III — Multi-layer plastic (MLP) wrappers (snack packets, laminated sachets, foil-lined pouches)
D. Mud/algae/organic fouling (silt, algal mats, wet vegetation, organic sludge coating waste)
E. Other or unclassifiable material (wood, textiles, metal, obscured/unknown debris)

Rules:
- These are visual surface area estimates ONLY, never physical weight.
- If the image is blurry, too dark, overexposed, or does not clearly show waste/waterway material, set image_unclear to true and explain why in image_quality_warnings instead of guessing.
- Only include uncertainty_note if you have genuine visual uncertainty to report (e.g., overlapping layers, glare, shadows); otherwise set it to null.

Respond ONLY with a valid JSON object using these exact keys:
{
  "image_unclear": false,
  "detected_categories": ["Cat I — Rigid plastics", "Cat III — MLP wrappers"],
  "cat_1_rigid_plastics_pct": 0,
  "cat_2_flexible_plastics_pct": 0,
  "cat_3_mlp_wrappers_pct": 0,
  "mud_algae_fouling_pct": 0,
  "other_unclassifiable_pct": 0,
  "visual_observations": ["concise visual observation"],
  "fouling_estimate_note": "short note on mud/algae/organic fouling",
  "image_quality_warnings": [],
  "uncertainty_note": null
}"""


def _sanitize_error_message(message: str, api_key: str) -> str:
    cleaned = message
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    return cleaned[:350]


def _coerce_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value).strip()]


def _extract_api_error_detail(response: httpx.Response, api_key: str) -> str:
    try:
        err_json = response.json()
        msg = (err_json.get("error") or {}).get("message")
        if msg:
            return _sanitize_error_message(f"HTTP {response.status_code}: {msg}", api_key)
    except ValueError:
        pass
    return _sanitize_error_message(f"HTTP {response.status_code}: {response.text}", api_key)


def _prepare_inference_payload(image_bytes: bytes, mime_type: str) -> tuple[str, str]:
    """Resize oversized phone photos (>1280px) for fast Gemini inference while preserving originals on disk."""
    buf = np.frombuffer(image_bytes, dtype=np.uint8)
    frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if frame is not None and frame.size > 0:
        h, w = frame.shape[:2]
        if max(h, w) > 1280:
            scale = 1280.0 / float(max(h, w))
            resized = cv2.resize(
                frame,
                (max(1, int(w * scale)), max(1, int(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
            ok, encoded_buf = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                return base64.b64encode(encoded_buf.tobytes()).decode("ascii"), "image/jpeg"
    return base64.b64encode(image_bytes).decode("ascii"), mime_type


def analyze_waste_with_gemini(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
) -> GeminiWasteAnalysis:
    """Analyze a waste photograph via Google Gemini Vision REST API on the backend."""
    api_key = settings.gemini_api_key.strip()
    now_iso = datetime.now(timezone.utc).isoformat()

    if not api_key:
        return GeminiWasteAnalysis(
            status="unavailable",
            data_label="UNAVAILABLE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=now_iso,
            error_detail=(
                "GEMINI_API_KEY is not configured on the backend. "
                "AI analysis is unavailable; worker manual classification remains active."
            ),
        )

    encoded, send_mime = _prepare_inference_payload(image_bytes, mime_type)
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    generation_config: dict[str, Any] = {
        "temperature": 0.1,
        "responseMimeType": "application/json",
    }
    if "3.1-flash-lite" in settings.gemini_model:
        generation_config["thinkingConfig"] = {"thinkingBudget": 0}

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": GEMINI_PROMPT},
                    {
                        "inline_data": {
                            "mime_type": send_mime,
                            "data": encoded,
                        }
                    },
                ]
            }
        ],
        "generationConfig": generation_config,
    }

    try:
        with httpx.Client(timeout=float(settings.gemini_timeout_seconds)) as client:
            response = client.post(
                endpoint,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json=payload,
            )
            if response.status_code == 429:
                return GeminiWasteAnalysis(
                    status="failed",
                    data_label="UNAVAILABLE",
                    provider="google-gemini",
                    model=settings.gemini_model,
                    analyzed_at=now_iso,
                    error_detail="Gemini API rate limit reached (HTTP 429). Please retry shortly or classify manually.",
                )
            if response.status_code in {401, 403}:
                return GeminiWasteAnalysis(
                    status="failed",
                    data_label="UNAVAILABLE",
                    provider="google-gemini",
                    model=settings.gemini_model,
                    analyzed_at=now_iso,
                    error_detail=f"Gemini API authentication rejected (HTTP {response.status_code}). Check GEMINI_API_KEY.",
                )
            if response.status_code >= 400:
                return GeminiWasteAnalysis(
                    status="failed",
                    data_label="UNAVAILABLE",
                    provider="google-gemini",
                    model=settings.gemini_model,
                    analyzed_at=now_iso,
                    error_detail=_extract_api_error_detail(response, api_key),
                )
            raw = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return GeminiWasteAnalysis(
            status="failed",
            data_label="UNAVAILABLE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=now_iso,
            error_detail=f"Gemini Vision request failed: {_sanitize_error_message(str(exc), api_key)}",
        )

    try:
        candidates = raw.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text_json = parts[0]["text"]
        parsed = json.loads(text_json)
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        return GeminiWasteAnalysis(
            status="failed",
            data_label="UNAVAILABLE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=now_iso,
            error_detail=f"Gemini returned an unreadable structured response: {type(exc).__name__}",
        )

    image_unclear = bool(parsed.get("image_unclear", False))
    quality_warnings = _coerce_string_list(parsed.get("image_quality_warnings"))
    observations = _coerce_string_list(parsed.get("visual_observations"))
    uncertainty = parsed.get("uncertainty_note")

    if image_unclear:
        if not quality_warnings:
            quality_warnings.append(
                "Image unclear — please capture another photograph with clearer lighting and focus."
            )
        return GeminiWasteAnalysis(
            status="unclear_image",
            data_label="AI ESTIMATE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=now_iso,
            detected_categories=[],
            estimated_composition=None,
            visual_observations=observations,
            fouling_estimate_note=str(
                parsed.get("fouling_estimate_note") or "Unclear image — retake requested."
            ),
            confidence_or_uncertainty=str(uncertainty) if uncertainty else None,
            image_quality_warnings=quality_warnings,
            retake_recommended=True,
        )

    try:
        composition = WasteComposition(
            cat_1_rigid_plastics_pct=round(float(parsed.get("cat_1_rigid_plastics_pct", 0.0)), 1),
            cat_2_flexible_plastics_pct=round(float(parsed.get("cat_2_flexible_plastics_pct", 0.0)), 1),
            cat_3_mlp_wrappers_pct=round(float(parsed.get("cat_3_mlp_wrappers_pct", 0.0)), 1),
            mud_algae_fouling_pct=round(float(parsed.get("mud_algae_fouling_pct", 0.0)), 1),
            other_unclassifiable_pct=round(float(parsed.get("other_unclassifiable_pct", 0.0)), 1),
        )
    except (ValueError, TypeError) as exc:
        return GeminiWasteAnalysis(
            status="failed",
            data_label="UNAVAILABLE",
            provider="google-gemini",
            model=settings.gemini_model,
            analyzed_at=now_iso,
            error_detail=f"Gemini composition validation failed: {exc}",
        )

    return GeminiWasteAnalysis(
        status="completed",
        data_label="AI ESTIMATE",
        provider="google-gemini",
        model=settings.gemini_model,
        analyzed_at=now_iso,
        detected_categories=_coerce_string_list(parsed.get("detected_categories")),
        estimated_composition=composition,
        visual_observations=observations,
        fouling_estimate_note=str(parsed.get("fouling_estimate_note") or ""),
        confidence_or_uncertainty=str(uncertainty) if uncertainty else None,
        image_quality_warnings=quality_warnings,
        retake_recommended=False,
    )
