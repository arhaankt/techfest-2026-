"""OpenCV, Ultralytics YOLO, ByteTrack, RTSP probing, and boom ROI pixel estimation."""

from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import cv2
import numpy as np

from app.core.config import Settings
from app.modules.vision.schemas import BoomFillEstimate, DetectedObject

DEFAULT_ROI_NORMALIZED = [0.15, 0.35, 0.85, 0.85]
BOOM_CALIBRATION_NOTE = (
    "Surface pixel-area coverage estimate inside calibrated ROI only. "
    "2D pixel area is NOT actual waste mass (kg) or submerged debris volume."
)


@dataclass
class FrameAnalysisResult:
    """Internal output of running CV + ROI estimation on a decoded BGR frame."""

    width: int
    height: int
    model_status: str
    weights_available: bool
    setup_instructions: str | None
    tracker_mode: str
    detections: list[DetectedObject]
    boom_fill_estimate: BoomFillEstimate
    annotated_frame: np.ndarray


class VisionEngine:
    """Lazy-loading OpenCV + Ultralytics YOLO + ByteTrack vision processor."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Any = None
        self._loaded_model_path: str | None = None

    @property
    def model_path(self) -> Path:
        return Path(self._settings.yolo_model_path).expanduser()

    def weights_exist(self) -> bool:
        if not self._settings.yolo_enabled:
            return False
        raw = self._settings.yolo_model_path.strip()
        if not raw:
            return False
        path = self.model_path
        return path.is_file() and path.suffix.lower() in {".pt", ".onnx", ".engine"}

    def ultralytics_installed(self) -> bool:
        if not self._settings.yolo_enabled:
            return False
        return importlib.util.find_spec("ultralytics") is not None

    def bytetrack_supported(self) -> bool:
        return self.ultralytics_installed() and importlib.util.find_spec("lap") is not None

    def setup_instructions(self) -> str | None:
        if not self._settings.yolo_enabled:
            return (
                "Server-side YOLO inference is disabled (YOLO_ENABLED=false) for low-memory cloud hosting "
                "(512 MB RAM limit). OpenCV frame decoding, Field PWA, Gemini Vision, EPR Ledger, GIS, and Alerts remain active."
            )
        if not self.ultralytics_installed():
            return (
                "Ultralytics/PyTorch runtime is not installed in this lightweight environment. "
                "Install full requirements.txt on a host with >=1 GB RAM to enable YOLO waste detection."
            )
        if self.weights_exist():
            return None
        return (
            f"No YOLO model weights found at '{self._settings.yolo_model_path}'. "
            "Download or train a YOLOv8/YOLOv11 waste detection .pt model and save it at "
            "YOLO_MODEL_PATH (apps/api/models/tideloop_waste.pt), then restart the API "
            "(the system never auto-downloads unverified weights)."
        )

    @staticmethod
    def build_category_support(classes: list[str]) -> list[dict[str, Any]]:
        """Map desired operational waste categories strictly to actual loaded model classes."""
        by_lower = {c.lower(): c for c in classes}

        def match_terms(exact_or_substr: tuple[str, ...]) -> list[str]:
            matched: list[str] = []
            for raw_lower, raw_orig in by_lower.items():
                if any(term in raw_lower for term in exact_or_substr):
                    matched.append(raw_orig)
            return matched

        has_specific_bottle = bool(match_terms(("bottle", "pet bottle")))
        has_specific_bag = bool(match_terms(("bag", "wrapper", "polythene", "single-layer", "multi-layer")))
        has_coarse_plastic = "plastic" in by_lower
        has_cardboard = bool(match_terms(("cardboard", "carton")))
        has_metal = bool(match_terms(("metal", "can", "aluminium", "foil", "pop tab")))
        has_glass = bool(match_terms(("glass",)))
        has_general = bool(match_terms(("trash", "other", "litter", "paper", "biological", "clothes", "shoes", "cigarette", "battery")))

        if has_specific_bottle:
            bottle_entry = {
                "category": "Plastic bottles",
                "support_level": "SUPPORTED",
                "mapped_classes": match_terms(("bottle", "cap")),
                "note": "Dedicated bottle classes exist (still verify visually on glass vs PET bottles).",
            }
        elif has_coarse_plastic:
            bottle_entry = {
                "category": "Plastic bottles",
                "support_level": "PARTIAL / UNCERTAIN",
                "mapped_classes": [by_lower["plastic"]],
                "note": "Model only outputs coarse 'plastic'; cannot distinguish plastic bottles from other plastic.",
            }
        else:
            bottle_entry = {
                "category": "Plastic bottles",
                "support_level": "UNSUPPORTED",
                "mapped_classes": [],
                "note": "Loaded weights contain no plastic bottle class.",
            }

        if has_specific_bag:
            bag_entry = {
                "category": "Plastic bags",
                "support_level": "SUPPORTED",
                "mapped_classes": match_terms(("bag", "wrapper", "polythene", "single-layer", "multi-layer")),
                "note": "Dedicated bag/wrapper class supported.",
            }
        else:
            bag_entry = {
                "category": "Plastic bags",
                "support_level": "UNSUPPORTED",
                "mapped_classes": [by_lower["plastic"]] if has_coarse_plastic else [],
                "note": (
                    "Not detected separately; cluttered floating plastic bags may trigger coarse 'plastic' or misclassify as 'clothes'."
                    if has_coarse_plastic
                    else "Loaded weights contain no plastic bag class."
                ),
            }

        other_plastic_classes = match_terms(("other plastic", "cup", "styrofoam", "straw", "container", "single-use", "hdpe", "squeeze-tube"))
        if other_plastic_classes or has_coarse_plastic:
            other_plastic_entry = {
                "category": "Other plastic waste",
                "support_level": "SUPPORTED" if other_plastic_classes else "PARTIAL / UNCERTAIN",
                "mapped_classes": other_plastic_classes or ([by_lower["plastic"]] if has_coarse_plastic else []),
                "note": (
                    "Coarse plastic category supported; river clutter & foam may require visual confirmation."
                ),
            }
        else:
            other_plastic_entry = {
                "category": "Other plastic waste",
                "support_level": "UNSUPPORTED",
                "mapped_classes": [],
                "note": "Loaded weights contain no plastic waste classes.",
            }

        return [
            bottle_entry,
            bag_entry,
            other_plastic_entry,
            {
                "category": "Cardboard",
                "support_level": "SUPPORTED" if has_cardboard else "UNSUPPORTED",
                "mapped_classes": match_terms(("cardboard", "carton")),
                "note": (
                    "Directly supported class."
                    if has_cardboard
                    else "No cardboard class in loaded model."
                ),
            },
            {
                "category": "Metal",
                "support_level": "SUPPORTED" if has_metal else "UNSUPPORTED",
                "mapped_classes": match_terms(("metal", "can", "aluminium", "foil", "pop tab")),
                "note": (
                    "Directly supported class."
                    if has_metal
                    else "No metal/can class in loaded model."
                ),
            },
            {
                "category": "Glass",
                "support_level": "SUPPORTED" if has_glass else "UNSUPPORTED",
                "mapped_classes": match_terms(("glass",)),
                "note": (
                    "Directly supported class(es)."
                    if has_glass
                    else "Not separated by loaded weights (glass items may match 'Bottle' or 'Other')."
                ),
            },
            {
                "category": "General/mixed waste",
                "support_level": "SUPPORTED" if has_general else "UNSUPPORTED",
                "mapped_classes": match_terms(("trash", "other", "litter", "paper", "biological", "clothes", "shoes", "cigarette", "battery")),
                "note": "Mixed trash/debris categories; 'clothes'/'shoes' are shown raw and never relabeled as plastic.",
            },
        ]

    def reset_tracker(self) -> None:
        """Reset Ultralytics ByteTrack state so tracks do not bleed across separate clips."""
        if self._model is None:
            return
        predictor = getattr(self._model, "predictor", None)
        if predictor is not None and hasattr(predictor, "trackers"):
            delattr(predictor, "trackers")

    def inspect_model_capabilities(self) -> dict[str, Any]:
        """Inspect actual installed YOLO architecture, supported classes, and plastic/waste coverage."""
        empty_categories = self.build_category_support([])
        if not self._settings.yolo_enabled:
            return {
                "model_load_verified": False,
                "model_architecture": None,
                "supported_classes": [],
                "supports_waste_detection": False,
                "category_support": empty_categories,
                "plastic_support_note": (
                    "DETECTION UNAVAILABLE: Server-side YOLO inference is disabled via YOLO_ENABLED=false "
                    "(512 MB cloud memory safeguard). Use Gemini Vision (/field) or local laptop runtime for YOLO detection."
                ),
            }
        if not self.ultralytics_installed():
            return {
                "model_load_verified": False,
                "model_architecture": None,
                "supported_classes": [],
                "supports_waste_detection": False,
                "category_support": empty_categories,
                "plastic_support_note": (
                    "DETECTION UNAVAILABLE: Ultralytics/PyTorch runtime is omitted in lightweight deployment "
                    "(requirements-render.txt) to fit 512 MB free RAM."
                ),
            }
        if not self.weights_exist():
            return {
                "model_load_verified": False,
                "model_architecture": None,
                "supported_classes": [],
                "supports_waste_detection": False,
                "category_support": empty_categories,
                "plastic_support_note": (
                    "DETECTION UNAVAILABLE: No YOLO model weights exist at YOLO_MODEL_PATH. "
                    "Neither plastic-specific nor generic object detection is active until weights are installed."
                ),
            }

        try:
            model = self._get_model()
            if model is None:
                raise RuntimeError("Model returned None.")
            raw_names = getattr(model, "names", {}) or {}
            if isinstance(raw_names, dict):
                classes = [str(raw_names[k]) for k in sorted(raw_names.keys())]
            elif isinstance(raw_names, (list, tuple)):
                classes = [str(x) for x in raw_names]
            else:
                classes = []

            task = str(getattr(model, "task", "detect"))
            inner_name = type(getattr(model, "model", model)).__name__
            arch = f"Ultralytics {task} ({inner_name})"

            lowered = {c.lower() for c in classes}
            plastic_specific_terms = {
                "plastic",
                "waste",
                "trash",
                "debris",
                "wrapper",
                "mlp",
                "polythene",
                "pet",
                "hdpe",
                "ldpe",
                "garbage",
                "litter",
                "floating_waste",
            }
            has_custom_waste = any(any(t in cls for t in plastic_specific_terms) for cls in lowered)
            has_bottle_only = "bottle" in lowered and not has_custom_waste

            device_label = self._get_inference_device().upper()
            if has_custom_waste:
                note = (
                    f"Loaded custom waste detection model ({len(classes)} classes) on {device_label}: "
                    f"{', '.join(classes[:12])}. Detects these trained waste classes only (NOT Indian EPR polymer Cat I/II/III; general waste weights may misclassify turbid river foam/reflections)."
                )
            elif has_bottle_only:
                note = (
                    "Generic COCO-style model loaded (detects classes such as 'bottle'/'cup', NOT polymer "
                    "waste categories Cat I/II/III or MLP wrappers). Do not interpret detections as polymer classification."
                )
            else:
                note = (
                    f"Model loaded ({len(classes)} classes), but class list does not contain river waste/plastic "
                    "labels. Install a custom waste-trained YOLO model for plastic detection."
                )

            return {
                "model_load_verified": True,
                "model_architecture": arch,
                "supported_classes": classes,
                "supports_waste_detection": has_custom_waste,
                "category_support": self.build_category_support(classes),
                "plastic_support_note": note,
            }
        except Exception as exc:
            return {
                "model_load_verified": False,
                "model_architecture": None,
                "supported_classes": [],
                "supports_waste_detection": False,
                "category_support": self.build_category_support([]),
                "plastic_support_note": f"Model file failed to load cleanly: {type(exc).__name__}.",
            }

    @staticmethod
    def _get_inference_device() -> str:
        """Select CUDA GPU 0 only when available; default safely to CPU inference."""
        try:
            import torch

            if torch.cuda.is_available() and torch.cuda.device_count() > 0:
                return "0"
        except Exception:
            pass
        return "cpu"

    def _get_model(self) -> Any | None:
        if not self.weights_exist() or not self.ultralytics_installed():
            return None

        resolved = str(self.model_path.resolve())
        if self._model is not None and self._loaded_model_path == resolved:
            return self._model

        from ultralytics import YOLO

        self._model = YOLO(resolved)
        self._loaded_model_path = resolved
        return self._model

    def decode_image_bytes(self, raw_bytes: bytes) -> np.ndarray:
        """Decode uploaded image bytes into an OpenCV BGR array."""
        if not raw_bytes:
            raise ValueError("Uploaded image file is empty.")
        buffer = np.frombuffer(raw_bytes, dtype=np.uint8)
        frame = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            raise ValueError("Unsupported or corrupted image file.")
        return frame

    def analyze_frame(
        self,
        frame: np.ndarray,
        boom_id: str | None = None,
        use_bytetrack: bool = False,
        persist_tracks: bool = False,
        roi_normalized: list[float] | None = None,
        calibration_factor: float = 1.0,
        max_inference_width: int | None = None,
        imgsz: int | None = None,
    ) -> FrameAnalysisResult:
        """Analyze a decoded BGR frame with OpenCV + optional YOLO/ByteTrack + ROI fill estimation."""
        proc_frame = frame
        if max_inference_width and frame.shape[1] > max_inference_width:
            scale = float(max_inference_width) / float(frame.shape[1])
            proc_frame = cv2.resize(
                frame,
                (max(1, int(round(frame.shape[1] * scale))), max(1, int(round(frame.shape[0] * scale)))),
                interpolation=cv2.INTER_AREA,
            )

        height, width = proc_frame.shape[:2]
        ultralytics_ok = self.ultralytics_installed()
        weights_ok = self.weights_exist()
        yolo_ready = ultralytics_ok and weights_ok
        infer_imgsz = max(320, int(imgsz or self._settings.yolo_inference_imgsz))

        detections: list[DetectedObject] = []
        tracker_mode = "single_frame_awaiting_weights"
        model_status = "weights_missing"

        if not ultralytics_ok:
            model_status = "runtime_unavailable"
            tracker_mode = "runtime_unavailable"
        elif weights_ok:
            model = self._get_model()
            model_status = "ready"
            if model is not None:
                device = self._get_inference_device()
                if use_bytetrack and self.bytetrack_supported():
                    results = model.track(
                        source=proc_frame,
                        conf=self._settings.yolo_confidence_threshold,
                        imgsz=infer_imgsz,
                        tracker=self._settings.vision_tracker_config,
                        persist=persist_tracks,
                        device=device,
                        verbose=False,
                    )
                    tracker_mode = "bytetrack"
                else:
                    results = model.predict(
                        source=proc_frame,
                        conf=self._settings.yolo_confidence_threshold,
                        imgsz=infer_imgsz,
                        device=device,
                        verbose=False,
                    )
                    tracker_mode = "yolo_single_frame"

                detections = self._extract_detections(results, width=width, height=height)
        elif use_bytetrack and self.bytetrack_supported():
            tracker_mode = "bytetrack_configured_awaiting_weights"

        boom_fill = self.estimate_boom_fill(
            width=width,
            height=height,
            detections=detections,
            weights_available=yolo_ready,
            boom_id=boom_id,
            roi_normalized=roi_normalized,
            calibration_factor=calibration_factor,
        )

        annotated = self._render_annotated_frame(
            frame=proc_frame,
            detections=detections,
            boom_fill=boom_fill,
            weights_available=yolo_ready,
        )

        return FrameAnalysisResult(
            width=width,
            height=height,
            model_status=model_status,
            weights_available=yolo_ready,
            setup_instructions=self.setup_instructions(),
            tracker_mode=tracker_mode,
            detections=detections,
            boom_fill_estimate=boom_fill,
            annotated_frame=annotated,
        )

    @staticmethod
    def _extract_detections(
        results: Any,
        width: int,
        height: int,
    ) -> list[DetectedObject]:
        extracted: list[DetectedObject] = []
        if not results:
            return extracted

        first = results[0]
        boxes = getattr(first, "boxes", None)
        names = getattr(first, "names", {}) or {}
        if boxes is None:
            return extracted

        xyxy_tensor = getattr(boxes, "xyxy", None)
        conf_tensor = getattr(boxes, "conf", None)
        cls_tensor = getattr(boxes, "cls", None)
        id_tensor = getattr(boxes, "id", None)
        if xyxy_tensor is None or conf_tensor is None or cls_tensor is None:
            return extracted

        xyxy_list = xyxy_tensor.tolist()
        conf_list = conf_tensor.tolist()
        cls_list = cls_tensor.tolist()
        id_list = id_tensor.tolist() if id_tensor is not None else [None] * len(xyxy_list)

        frame_area = float(max(1, width * height))
        for coords, conf, cls_idx, track_id in zip(xyxy_list, conf_list, cls_list, id_list):
            x1, y1, x2, y2 = [float(v) for v in coords]
            class_key = int(cls_idx)
            label = str(names.get(class_key, f"class_{class_key}"))
            conf_val = round(float(conf), 4)
            bw = max(0.0, x2 - x1)
            bh = max(0.0, y2 - y1)
            box_area_pct = round(min(100.0, (bw * bh / frame_area) * 100.0), 2)
            reasons: list[str] = []
            if box_area_pct >= 60.0:
                reasons.append(f"Whole-frame box ({box_area_pct:.0f}% area — unlocalized image-level guess)")
            if conf_val < 0.50:
                reasons.append(f"Low confidence ({int(round(conf_val * 100))}% < 50%)")
            tier = "uncertain" if reasons else "confirmed"
            extracted.append(
                DetectedObject(
                    label=label,
                    confidence=conf_val,
                    bbox_xyxy=[round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                    bbox_normalized=[
                        round(x1 / max(1, width), 4),
                        round(y1 / max(1, height), 4),
                        round(x2 / max(1, width), 4),
                        round(y2 / max(1, height), 4),
                    ],
                    track_id=int(track_id) if track_id is not None else None,
                    box_area_pct=box_area_pct,
                    confidence_tier=tier,  # type: ignore[arg-type]
                    uncertainty_reason="; ".join(reasons) if reasons else None,
                )
            )
        return extracted

    @staticmethod
    def estimate_boom_fill(
        width: int,
        height: int,
        detections: list[DetectedObject],
        weights_available: bool,
        boom_id: str | None = None,
        roi_normalized: list[float] | None = None,
        calibration_factor: float = 1.0,
    ) -> BoomFillEstimate:
        """Compute calibrated 2D ROI pixel-area coverage (never claiming kg mass)."""
        roi = roi_normalized or DEFAULT_ROI_NORMALIZED
        factor = max(0.1, min(3.0, float(calibration_factor)))
        rx1 = max(0, int(round(roi[0] * width)))
        ry1 = max(0, int(round(roi[1] * height)))
        rx2 = min(width, int(round(roi[2] * width)))
        ry2 = min(height, int(round(roi[3] * height)))

        roi_w = max(1, rx2 - rx1)
        roi_h = max(1, ry2 - ry1)
        roi_area = roi_w * roi_h

        if not weights_available:
            return BoomFillEstimate(
                boom_id=boom_id,
                estimated_surface_coverage_pct=None,
                roi_box_normalized=roi,
                roi_pixel_area=roi_area,
                covered_pixel_area=None,
                estimation_method="roi_calibrated_awaiting_weights",
                calibration_factor=factor,
                is_mass_estimate=False,
                calibration_note=BOOM_CALIBRATION_NOTE,
            )

        mask = np.zeros((roi_h, roi_w), dtype=bool)
        for det in detections:
            bx1, by1, bx2, by2 = [int(round(v)) for v in det.bbox_xyxy]
            ix1 = max(rx1, bx1) - rx1
            iy1 = max(ry1, by1) - ry1
            ix2 = min(rx2, bx2) - rx1
            iy2 = min(ry2, by2) - ry1
            if ix2 > ix1 and iy2 > iy1:
                mask[iy1:iy2, ix1:ix2] = True

        covered_area = int(mask.sum())
        coverage_pct = round(min(100.0, (covered_area / roi_area) * 100.0 * factor), 2)
        has_whole_frame_box = any((d.box_area_pct or 0.0) >= 60.0 for d in detections)
        cal_note = (
            f"{BOOM_CALIBRATION_NOTE} WARNING: Includes >=60% frame-spanning UNCERTAIN box(es), "
            "so coverage reflects an unlocalized classifier guess rather than discrete floating waste."
            if has_whole_frame_box
            else BOOM_CALIBRATION_NOTE
        )
        return BoomFillEstimate(
            boom_id=boom_id,
            estimated_surface_coverage_pct=coverage_pct,
            roi_box_normalized=roi,
            roi_pixel_area=roi_area,
            covered_pixel_area=covered_area,
            estimation_method="yolo_bbox_roi_pixel_area",
            calibration_factor=factor,
            is_mass_estimate=False,
            calibration_note=cal_note,
        )

    @staticmethod
    def _render_annotated_frame(
        frame: np.ndarray,
        detections: list[DetectedObject],
        boom_fill: BoomFillEstimate,
        weights_available: bool,
    ) -> np.ndarray:
        """Render ROI boundary and real detection boxes onto a copy of the frame."""
        canvas = frame.copy()
        height, width = canvas.shape[:2]
        rx1, ry1, rx2, ry2 = boom_fill.roi_box_normalized
        pt1 = (int(rx1 * width), int(ry1 * height))
        pt2 = (int(rx2 * width), int(ry2 * height))

        # Calibrated boom ROI in cyan
        cv2.rectangle(canvas, pt1, pt2, (238, 211, 34), 2)
        cv2.putText(
            canvas,
            "BOOM ROI (2D AREA EST.)",
            (pt1[0] + 6, max(20, pt1[1] - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (238, 211, 34),
            2,
            cv2.LINE_AA,
        )

        palette = [
            (212, 188, 6),    # cyan-teal
            (85, 205, 250),   # amber-gold
            (185, 240, 95),   # mint
            (245, 165, 90),   # sky
            (130, 145, 250),  # coral
            (225, 130, 210),  # violet
        ]
        for idx, det in enumerate(detections):
            x1, y1, x2, y2 = [int(round(v)) for v in det.bbox_xyxy]
            x1 = max(0, min(width - 1, x1))
            y1 = max(0, min(height - 1, y1))
            x2 = max(x1 + 1, min(width, x2))
            y2 = max(y1 + 1, min(height, y2))
            is_uncertain = det.confidence_tier == "uncertain"
            color = (
                (65, 175, 250)  # muted amber-orange for uncertain/whole-frame guesses
                if is_uncertain
                else palette[sum(ord(ch) for ch in det.label) % len(palette) if det.label else idx % len(palette)]
            )
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 1 if is_uncertain else 2)
            track_suffix = f"#{det.track_id} " if det.track_id is not None else ""
            pct = int(round(det.confidence * 100))
            caption = (
                f"{det.label}? {track_suffix}{pct}% UNCERTAIN"
                if is_uncertain
                else f"{det.label} {track_suffix}{pct}%"
            )
            (tw, th), baseline = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            pad_x, pad_y = 5, 4
            pill_h = th + baseline + pad_y * 2
            # Place pill cleanly above box, or inside top-left if box touches upper border
            pill_y2 = y1 if y1 >= pill_h + 2 else min(height, y1 + pill_h)
            pill_y1 = max(0, pill_y2 - pill_h)
            pill_x2 = min(width, x1 + tw + pad_x * 2)
            cv2.rectangle(canvas, (x1, pill_y1), (pill_x2, pill_y2), color, -1)
            cv2.putText(
                canvas,
                caption,
                (x1 + pad_x, max(th + 2, pill_y2 - baseline - pad_y + 1)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (12, 18, 28),
                1,
                cv2.LINE_AA,
            )

        if not weights_available:
            cv2.putText(
                canvas,
                "OPENCV INGEST OK | YOLO WEIGHTS NOT LOADED",
                (14, max(26, height - 16)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (180, 210, 255),
                2,
                cv2.LINE_AA,
            )

        return canvas

    def probe_rtsp_stream(self, rtsp_url: str) -> tuple[bool, str, np.ndarray | None]:
        """Connect to an RTSP stream exclusively from the backend using OpenCV."""
        timeout_ms = max(1000, self._settings.rtsp_connect_timeout_seconds * 1000)
        os.environ.setdefault(
            "OPENCV_FFMPEG_CAPTURE_OPTIONS",
            f"rtsp_transport;tcp|stimeout;{timeout_ms * 1000}",
        )
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        try:
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, float(timeout_ms))
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, float(timeout_ms))
            if not cap.isOpened():
                return False, "Backend OpenCV VideoCapture failed to open RTSP stream.", None
            ok, frame = cap.read()
            if not ok or frame is None or frame.size == 0:
                return False, "RTSP stream opened but returned no decodable frame.", None
            return True, "RTSP stream frame decoded successfully by backend.", frame
        finally:
            cap.release()


def validate_rtsp_url(rtsp_url: str | None) -> str | None:
    """Validate and normalize an optional RTSP URL."""
    if rtsp_url is None:
        return None
    cleaned = rtsp_url.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() not in {"rtsp", "rtsps"} or not parsed.netloc:
        raise ValueError("RTSP stream URL must start with rtsp:// or rtsps:// and include a host.")
    return cleaned


def mask_rtsp_url(rtsp_url: str | None) -> str | None:
    """Redact username/password credentials before returning RTSP URLs to clients."""
    if not rtsp_url:
        return None
    parsed = urlsplit(rtsp_url)
    host_port = parsed.hostname or ""
    if parsed.port:
        host_port = f"{host_port}:{parsed.port}"
    masked_netloc = f"***@{host_port}" if (parsed.username or parsed.password) else parsed.netloc
    return urlunsplit((parsed.scheme, masked_netloc, parsed.path, parsed.query, ""))


def redact_rtsp_secrets(text: str, rtsp_url: str | None) -> str:
    """Ensure raw RTSP URLs or embedded credentials never leak into error/alert strings."""
    cleaned = text
    if rtsp_url:
        masked = mask_rtsp_url(rtsp_url) or "[REDACTED_RTSP]"
        cleaned = cleaned.replace(rtsp_url, masked)
        parsed = urlsplit(rtsp_url)
        if parsed.password:
            cleaned = cleaned.replace(parsed.password, "***")
        if parsed.username:
            cleaned = cleaned.replace(f"{parsed.username}:", "***:")
    return cleaned[:400]


def collect_hardware_capabilities(
    active_stream_count: int = 0,
    max_configured_streams: int = 4,
) -> dict[str, Any]:
    """Inspect real host CPU cores, RAM, OpenCV CUDA, and PyTorch GPU readiness."""
    cpu_cores = os.cpu_count() or 1
    ram_total_mb: int | None = None
    try:
        if os.name == "nt":
            import ctypes

            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                ram_total_mb = int(stat.ullTotalPhys // (1024 * 1024))
        elif Path("/proc/meminfo").is_file():
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    ram_total_mb = kb // 1024
                    break
    except Exception:
        ram_total_mb = None

    cuda_count = 0
    try:
        if hasattr(cv2, "cuda") and hasattr(cv2.cuda, "getCudaEnabledDeviceCount"):
            cuda_count = int(cv2.cuda.getCudaEnabledDeviceCount())
    except Exception:
        cuda_count = 0

    torch_available = importlib.util.find_spec("torch") is not None
    torch_cuda = False
    gpu_name: str | None = None
    if torch_available:
        try:
            import torch

            torch_cuda = bool(torch.cuda.is_available())
            if torch_cuda and torch.cuda.device_count() > 0:
                cuda_count = max(cuda_count, int(torch.cuda.device_count()))
                gpu_name = str(torch.cuda.get_device_name(0))
        except Exception:
            torch_cuda = False

    return {
        "cpu_cores": cpu_cores,
        "ram_total_mb": ram_total_mb,
        "opencv_version": cv2.__version__,
        "cuda_available": torch_cuda or cuda_count > 0,
        "cuda_device_count": cuda_count,
        "gpu_name": gpu_name,
        "torch_available": torch_available,
        "active_stream_count": active_stream_count,
        "max_configured_streams": max_configured_streams,
    }
