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
        raw = self._settings.yolo_model_path.strip()
        if not raw:
            return False
        path = self.model_path
        return path.is_file() and path.suffix.lower() in {".pt", ".onnx", ".engine"}

    def ultralytics_installed(self) -> bool:
        return importlib.util.find_spec("ultralytics") is not None

    def bytetrack_supported(self) -> bool:
        return self.ultralytics_installed() and importlib.util.find_spec("lap") is not None

    def setup_instructions(self) -> str | None:
        if self.weights_exist():
            return None
        return (
            f"No YOLO model weights found at '{self._settings.yolo_model_path}'. "
            "Place a trained Ultralytics .pt model file at YOLO_MODEL_PATH (without "
            "auto-downloading unverified weights) to enable bounding-box waste detections."
        )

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
    ) -> FrameAnalysisResult:
        """Analyze a decoded BGR frame with OpenCV + optional YOLO/ByteTrack + ROI fill estimation."""
        height, width = frame.shape[:2]
        weights_ok = self.weights_exist()
        ultralytics_ok = self.ultralytics_installed()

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
                if use_bytetrack and self.bytetrack_supported():
                    results = model.track(
                        source=frame,
                        conf=self._settings.yolo_confidence_threshold,
                        tracker=self._settings.vision_tracker_config,
                        persist=persist_tracks,
                        verbose=False,
                    )
                    tracker_mode = "bytetrack"
                else:
                    results = model.predict(
                        source=frame,
                        conf=self._settings.yolo_confidence_threshold,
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
            weights_available=weights_ok,
            boom_id=boom_id,
        )

        annotated = self._render_annotated_frame(
            frame=frame,
            detections=detections,
            boom_fill=boom_fill,
            weights_available=weights_ok,
        )

        return FrameAnalysisResult(
            width=width,
            height=height,
            model_status=model_status,
            weights_available=weights_ok,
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

        for coords, conf, cls_idx, track_id in zip(xyxy_list, conf_list, cls_list, id_list):
            x1, y1, x2, y2 = [float(v) for v in coords]
            class_key = int(cls_idx)
            label = str(names.get(class_key, f"class_{class_key}"))
            extracted.append(
                DetectedObject(
                    label=label,
                    confidence=round(float(conf), 4),
                    bbox_xyxy=[round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                    bbox_normalized=[
                        round(x1 / max(1, width), 4),
                        round(y1 / max(1, height), 4),
                        round(x2 / max(1, width), 4),
                        round(y2 / max(1, height), 4),
                    ],
                    track_id=int(track_id) if track_id is not None else None,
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
    ) -> BoomFillEstimate:
        """Compute calibrated 2D ROI pixel-area coverage (never claiming kg mass)."""
        roi = roi_normalized or DEFAULT_ROI_NORMALIZED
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
        coverage_pct = round((covered_area / roi_area) * 100.0, 2)
        return BoomFillEstimate(
            boom_id=boom_id,
            estimated_surface_coverage_pct=coverage_pct,
            roi_box_normalized=roi,
            roi_pixel_area=roi_area,
            covered_pixel_area=covered_area,
            estimation_method="yolo_bbox_roi_pixel_area",
            is_mass_estimate=False,
            calibration_note=BOOM_CALIBRATION_NOTE,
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

        for det in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in det.bbox_xyxy]
            cv2.rectangle(canvas, (x1, y1), (x2, y2), (191, 212, 45), 2)
            track_suffix = f" #{det.track_id}" if det.track_id is not None else ""
            caption = f"{det.label}{track_suffix} {det.confidence:.2f}"
            cv2.putText(
                canvas,
                caption,
                (x1, max(18, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (191, 212, 45),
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
