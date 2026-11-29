"""Thread-safe backend RTSP stream manager with OpenCV capture, auto-reconnect, YOLO/ByteTrack loop, and MJPEG delivery."""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

import cv2
import numpy as np
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.vision.cv_engine import VisionEngine, redact_rtsp_secrets
from app.modules.vision.models import CameraConfigRecord
from app.modules.vision.schemas import (
    DetectionAnalysisResponse,
    FeedTruthLabel,
    RealtimeCameraState,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_roi(raw_json: str | None) -> list[float]:
    try:
        vals = json.loads(raw_json or "[]")
        if isinstance(vals, list) and len(vals) == 4:
            x1, y1, x2, y2 = [float(v) for v in vals]
            if 0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0:
                return [x1, y1, x2, y2]
    except Exception:
        pass
    return [0.15, 0.35, 0.85, 0.85]


@dataclass
class CameraRuntimeSnapshot:
    """Thread-safe snapshot of a camera worker's live stream & CV state."""

    camera_id: str
    realtime_state: RealtimeCameraState
    stream_active: bool
    analysis_active: bool
    reconnect_attempts: int
    last_frame_at: str | None
    last_error: str | None
    measured_stream_fps: float | None
    latest_analysis: DetectionAnalysisResponse | None


@dataclass
class _WorkerConfig:
    camera_id: str
    city: str
    boom_id: str | None
    label: str
    sector: str
    rtsp_url: str
    inference_fps: float
    inference_width: int
    roi_normalized: list[float]
    roi_calibration_factor: float
    alert_coverage_threshold_pct: float
    waste_alert_enabled: bool
    is_test_stream: bool
    analysis_active: bool = False


class CameraStreamWorker:
    """Dedicated background capture + inference worker for a single RTSP camera."""

    def __init__(
        self,
        *,
        config: _WorkerConfig,
        settings: Settings,
        session_factory: sessionmaker[Session],
        capture_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.config = config
        self._settings = settings
        self._session_factory = session_factory
        self._capture_factory = capture_factory
        self._engine = VisionEngine(settings)

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._frame_event = threading.Condition(self._lock)
        self._thread: threading.Thread | None = None

        self.realtime_state: RealtimeCameraState = "CONNECTING"
        self.stream_active: bool = True
        self.analysis_active: bool = config.analysis_active
        self.reconnect_attempts: int = 0
        self.last_frame_at: str | None = None
        self.last_error: str | None = None
        self.measured_stream_fps: float | None = None
        self.latest_jpeg: bytes | None = None
        self.latest_raw_frame: np.ndarray | None = None
        self.latest_analysis: DetectionAnalysisResponse | None = None
        self.frame_seq: int = 0

        self._was_ever_connected: bool = False
        self._disconnect_alert_sent: bool = False
        self._last_inference_mono: float = 0.0
        self._fps_window_start: float = time.monotonic()
        self._fps_window_frames: int = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"rtsp-{self.config.camera_id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 4.0) -> None:
        self._stop_event.set()
        with self._lock:
            self.stream_active = False
            self.analysis_active = False
            self._frame_event.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def set_analysis_active(self, active: bool) -> None:
        with self._lock:
            self.analysis_active = active
            self.config.analysis_active = active

    def update_config(self, new_config: _WorkerConfig) -> None:
        with self._lock:
            self.config = new_config

    def snapshot(self) -> CameraRuntimeSnapshot:
        with self._lock:
            return CameraRuntimeSnapshot(
                camera_id=self.config.camera_id,
                realtime_state=self.realtime_state,
                stream_active=self.stream_active,
                analysis_active=self.analysis_active,
                reconnect_attempts=self.reconnect_attempts,
                last_frame_at=self.last_frame_at,
                last_error=self.last_error,
                measured_stream_fps=self.measured_stream_fps,
                latest_analysis=self.latest_analysis,
            )

    def get_latest_jpeg(self) -> tuple[int, bytes | None]:
        with self._lock:
            return self.frame_seq, self.latest_jpeg

    def wait_for_next_jpeg(self, last_seq: int, timeout: float = 2.5) -> tuple[int, bytes | None, bool]:
        with self._frame_event:
            if self.frame_seq == last_seq and self.stream_active and not self._stop_event.is_set():
                self._frame_event.wait(timeout=timeout)
            return self.frame_seq, self.latest_jpeg, self.stream_active and not self._stop_event.is_set()

    def _open_capture(self) -> Any:
        if self._capture_factory is not None:
            return self._capture_factory(self.config.rtsp_url)
        timeout_ms = max(1000, self._settings.rtsp_connect_timeout_seconds * 1000)
        os.environ.setdefault(
            "OPENCV_FFMPEG_CAPTURE_OPTIONS",
            f"rtsp_transport;tcp|stimeout;{timeout_ms * 1000}",
        )
        cap = cv2.VideoCapture(self.config.rtsp_url, cv2.CAP_FFMPEG)
        try:
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, float(timeout_ms))
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, float(timeout_ms))
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        return cap

    def _sync_db_status(
        self,
        *,
        realtime_state: RealtimeCameraState,
        last_error: str | None,
        last_frame_at: str | None = None,
    ) -> None:
        safe_err = redact_rtsp_secrets(last_error, self.config.rtsp_url) if last_error else None
        db = self._session_factory()
        try:
            row = db.get(CameraConfigRecord, self.config.camera_id)
            if row is not None:
                row.realtime_state = realtime_state
                row.last_status = "Connected" if realtime_state == "CONNECTED" else "Disconnected"
                row.last_error = safe_err
                row.last_checked_at = _utc_now_iso()
                if last_frame_at:
                    row.last_frame_at = last_frame_at
                row.updated_at = row.last_checked_at
                db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    def _emit_disconnect_alert_if_needed(self, reason: str) -> None:
        if not self._was_ever_connected or self._disconnect_alert_sent:
            return
        self._disconnect_alert_sent = True
        safe_reason = redact_rtsp_secrets(reason, self.config.rtsp_url)
        db = self._session_factory()
        try:
            process_alert_candidate(
                db=db,
                settings=self._settings,
                dedup_key=f"camera_disconnected:{self.config.camera_id}",
                event_type="camera_disconnected",
                severity="HIGH",
                city=self.config.city,
                asset_id=self.config.camera_id,
                title=f"Live Camera Stream Interrupted — {self.config.camera_id}",
                measured_or_estimated_value="CONNECTED -> RECONNECTING/DISCONNECTED",
                data_provenance="LIVE",
                source="Stage 10 Backend RTSP Stream Manager",
                explanation=f"Active RTSP camera {self.config.label} ({self.config.sector}) lost video frames: {safe_reason}",
                recommended_action="Inspect camera power, network link, NVR stream, and RTSP credentials.",
            )
        except Exception:
            db.rollback()
        finally:
            db.close()

    def _process_frame(self, frame: np.ndarray) -> None:
        now_iso = _utc_now_iso()
        now_mono = time.monotonic()

        with self._lock:
            self._was_ever_connected = True
            self._disconnect_alert_sent = False
            self.reconnect_attempts = 0
            self.realtime_state = "CONNECTED"
            self.last_frame_at = now_iso
            self.last_error = None
            self.latest_raw_frame = frame

            self._fps_window_frames += 1
            elapsed = now_mono - self._fps_window_start
            if elapsed >= 1.5:
                self.measured_stream_fps = round(self._fps_window_frames / elapsed, 2)
                self._fps_window_frames = 0
                self._fps_window_start = now_mono

            run_cv = False
            cfg = self.config
            if self.analysis_active:
                min_interval = 1.0 / max(0.2, min(5.0, cfg.inference_fps))
                if (now_mono - self._last_inference_mono) >= min_interval:
                    self._last_inference_mono = now_mono
                    run_cv = True

        display_frame = frame
        analysis_schema: DetectionAnalysisResponse | None = None

        if run_cv:
            try:
                result = self._engine.analyze_frame(
                    frame=frame,
                    boom_id=cfg.boom_id,
                    use_bytetrack=True,
                    persist_tracks=True,
                    roi_normalized=cfg.roi_normalized,
                    calibration_factor=cfg.roi_calibration_factor,
                    max_inference_width=cfg.inference_width,
                )
                display_frame = result.annotated_frame
                analysis_schema = DetectionAnalysisResponse(
                    analysis_id=f"LIVE-{cfg.camera_id}",
                    source_type="rtsp_frame",
                    camera_id=cfg.camera_id,
                    boom_id=cfg.boom_id,
                    filename=f"{cfg.camera_id}_live.jpg",
                    image_width=result.width,
                    image_height=result.height,
                    model_status=result.model_status,  # type: ignore[arg-type]
                    weights_available=result.weights_available,
                    setup_instructions=result.setup_instructions,
                    tracker_mode=result.tracker_mode,
                    detection_count=len(result.detections),
                    detections=result.detections,
                    boom_fill_estimate=result.boom_fill_estimate,
                    annotated_image_url=None,
                    timestamp=now_iso,
                )
                self._maybe_emit_cv_alerts(analysis_schema, cfg)
            except Exception as exc:
                safe_err = redact_rtsp_secrets(f"YOLO inference error: {exc}", cfg.rtsp_url)
                with self._lock:
                    self.last_error = safe_err
        else:
            # Lightweight live ROI guide overlay (even when YOLO analysis is paused)
            display_frame = self._render_live_guide(frame, cfg, now_iso)

        ok_enc, buf = cv2.imencode(".jpg", display_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok_enc:
            with self._frame_event:
                self.latest_jpeg = buf.tobytes()
                if analysis_schema is not None:
                    self.latest_analysis = analysis_schema
                self.frame_seq += 1
                self._frame_event.notify_all()

    @staticmethod
    def _render_live_guide(frame: np.ndarray, cfg: _WorkerConfig, ts_iso: str) -> np.ndarray:
        canvas = frame.copy()
        h, w = canvas.shape[:2]
        rx1, ry1, rx2, ry2 = cfg.roi_normalized
        pt1 = (int(rx1 * w), int(ry1 * h))
        pt2 = (int(rx2 * w), int(ry2 * h))
        cv2.rectangle(canvas, pt1, pt2, (238, 211, 34), 2)
        badge = "TEST STREAM" if cfg.is_test_stream else "LIVE CAMERA"
        cv2.putText(
            canvas,
            f"{cfg.camera_id} | {badge} | {ts_iso[:19]}Z",
            (12, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (45, 212, 191),
            2,
            cv2.LINE_AA,
        )
        return canvas

    def _maybe_emit_cv_alerts(self, analysis: DetectionAnalysisResponse, cfg: _WorkerConfig) -> None:
        cov = analysis.boom_fill_estimate.estimated_surface_coverage_pct
        threshold = cfg.alert_coverage_threshold_pct
        trigger_cov = cov is not None and cov >= threshold
        trigger_waste = (
            cfg.waste_alert_enabled
            and analysis.weights_available
            and analysis.detection_count > 0
        )
        if not trigger_cov and not trigger_waste:
            return

        db = self._session_factory()
        try:
            if trigger_cov and cov is not None:
                process_alert_candidate(
                    db=db,
                    settings=self._settings,
                    dedup_key=f"boom_fill_cv:{cfg.boom_id or cfg.camera_id}",
                    event_type="boom_fill_threshold",
                    severity="CRITICAL" if cov >= 90.0 else "HIGH",
                    city=cfg.city,
                    asset_id=cfg.boom_id or cfg.camera_id,
                    title=f"Live Camera Boom Coverage Threshold — {cfg.boom_id or cfg.camera_id}",
                    measured_or_estimated_value=f"{cov:.1f}% CV ROI coverage (not kg mass)",
                    data_provenance="AI ESTIMATE",
                    source="Stage 10 Live RTSP + OpenCV ROI Estimator",
                    explanation=f"Camera {cfg.camera_id} estimated {cov:.1f}% surface coverage inside calibrated boom ROI (threshold {threshold:.0f}%).",
                    recommended_action="Inspect physical boom fill on site and dispatch collection crew.",
                    event_timestamp=analysis.timestamp,
                )
            if trigger_waste:
                labels = ", ".join(sorted({d.label for d in analysis.detections})[:4])
                process_alert_candidate(
                    db=db,
                    settings=self._settings,
                    dedup_key=f"camera_waste_detected:{cfg.camera_id}",
                    event_type="camera_waste_detected",
                    severity="WARNING",
                    city=cfg.city,
                    asset_id=cfg.camera_id,
                    title=f"Live Camera Detections Active — {cfg.camera_id}",
                    measured_or_estimated_value=f"{analysis.detection_count} objects ({labels})",
                    data_provenance="AI ESTIMATE",
                    source="Stage 10 Live RTSP + YOLO + ByteTrack",
                    explanation=f"YOLO detected {analysis.detection_count} objects ({labels}) in camera {cfg.camera_id}.",
                    recommended_action="Review live CCTV stream and ByteTrack IDs in Command Centre.",
                    event_timestamp=analysis.timestamp,
                )
        except Exception:
            db.rollback()
        finally:
            db.close()

    def _run_loop(self) -> None:
        max_retries = max(1, self._settings.rtsp_reconnect_max_attempts)
        base_backoff = max(0.5, float(self._settings.rtsp_reconnect_backoff_seconds))

        attempt = 0
        db_synced_connected = False

        while not self._stop_event.is_set():
            cap = None
            try:
                with self._lock:
                    self.realtime_state = "RECONNECTING" if self._was_ever_connected else "CONNECTING"
                    self.reconnect_attempts = attempt

                cap = self._open_capture()
                if cap is None or not cap.isOpened():
                    raise ConnectionError("Backend OpenCV VideoCapture failed to open RTSP stream.")

                ok, first_frame = cap.read()
                if not ok or first_frame is None or first_frame.size == 0:
                    raise ConnectionError("RTSP stream opened but returned no valid video frame.")

                # Only mark CONNECTED once a valid decoded frame arrives!
                attempt = 0
                self._process_frame(first_frame)
                self._sync_db_status(
                    realtime_state="CONNECTED",
                    last_error=None,
                    last_frame_at=self.last_frame_at,
                )
                db_synced_connected = True

                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None or frame.size == 0:
                        raise ConnectionError("RTSP frame read interrupted or empty.")
                    self._process_frame(frame)
                    time.sleep(0.03)

            except Exception as exc:
                safe_err = redact_rtsp_secrets(str(exc), self.config.rtsp_url)
                if db_synced_connected:
                    self._emit_disconnect_alert_if_needed(safe_err)
                    db_synced_connected = False

                attempt += 1
                with self._lock:
                    self.last_error = safe_err
                    self.reconnect_attempts = attempt

                if attempt > max_retries:
                    final_state: RealtimeCameraState = "ERROR" if not self._was_ever_connected else "DISCONNECTED"
                    with self._lock:
                        self.realtime_state = final_state
                        self.stream_active = False
                    self._sync_db_status(realtime_state=final_state, last_error=safe_err)
                    break

                with self._lock:
                    self.realtime_state = "RECONNECTING"
                self._sync_db_status(realtime_state="RECONNECTING", last_error=safe_err)
                sleep_s = min(15.0, base_backoff * attempt)
                if self._stop_event.wait(sleep_s):
                    break
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass

        with self._frame_event:
            self.stream_active = False
            self._frame_event.notify_all()


class RtspStreamManager:
    """Registry managing all active RTSP camera stream workers safely."""

    def __init__(
        self,
        *,
        settings: Settings,
        session_factory: sessionmaker[Session],
        capture_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._capture_factory = capture_factory
        self._lock = threading.RLock()
        self._workers: dict[str, CameraStreamWorker] = {}

    def connect_camera(self, record: CameraConfigRecord, *, start_analysis: bool = False) -> CameraRuntimeSnapshot:
        """Start or reuse a live RTSP stream worker without spawning duplicate connections."""
        if not record.rtsp_url:
            raise ValueError("Camera RTSP URL is NOT CONFIGURED.")

        with self._lock:
            existing = self._workers.get(record.id)
            if existing is not None and existing.stream_active:
                if start_analysis:
                    existing.set_analysis_active(True)
                return existing.snapshot()

            active_count = sum(1 for w in self._workers.values() if w.stream_active)
            if active_count >= max(1, self._settings.vision_max_active_streams):
                raise OverflowError(
                    f"Maximum active camera streams limit ({self._settings.vision_max_active_streams}) reached. "
                    "Disconnect an idle camera first."
                )

            cfg = _WorkerConfig(
                camera_id=record.id,
                city=record.city,
                boom_id=record.boom_id,
                label=record.label,
                sector=record.sector,
                rtsp_url=record.rtsp_url,
                inference_fps=record.inference_fps,
                inference_width=record.inference_width,
                roi_normalized=_parse_roi(record.roi_json),
                roi_calibration_factor=record.roi_calibration_factor,
                alert_coverage_threshold_pct=record.alert_coverage_threshold_pct,
                waste_alert_enabled=record.waste_alert_enabled,
                is_test_stream=record.is_test_stream,
                analysis_active=start_analysis,
            )
            worker = CameraStreamWorker(
                config=cfg,
                settings=self._settings,
                session_factory=self._session_factory,
                capture_factory=self._capture_factory,
            )
            self._workers[record.id] = worker
            worker.start()
            return worker.snapshot()

    def disconnect_camera(self, camera_id: str) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker is not None:
            worker.stop()

        db = self._session_factory()
        try:
            row = db.get(CameraConfigRecord, camera_id)
            if row is not None:
                row.realtime_state = "DISCONNECTED" if row.rtsp_url else "NOT CONFIGURED"
                row.last_status = "Disconnected" if row.rtsp_url else "Not Configured"
                row.last_error = "Stream disconnected by operator." if row.rtsp_url else None
                row.updated_at = _utc_now_iso()
                db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    def set_analysis(self, record: CameraConfigRecord, active: bool) -> CameraRuntimeSnapshot:
        with self._lock:
            worker = self._workers.get(record.id)
        if worker is None or not worker.stream_active:
            if not active:
                raise ValueError("Camera stream is not connected.")
            return self.connect_camera(record, start_analysis=True)
        worker.set_analysis_active(active)
        return worker.snapshot()

    def refresh_worker_config(self, record: CameraConfigRecord) -> None:
        with self._lock:
            worker = self._workers.get(record.id)
        if worker is None:
            return
        snap = worker.snapshot()
        worker.update_config(
            _WorkerConfig(
                camera_id=record.id,
                city=record.city,
                boom_id=record.boom_id,
                label=record.label,
                sector=record.sector,
                rtsp_url=record.rtsp_url or "",
                inference_fps=record.inference_fps,
                inference_width=record.inference_width,
                roi_normalized=_parse_roi(record.roi_json),
                roi_calibration_factor=record.roi_calibration_factor,
                alert_coverage_threshold_pct=record.alert_coverage_threshold_pct,
                waste_alert_enabled=record.waste_alert_enabled,
                is_test_stream=record.is_test_stream,
                analysis_active=snap.analysis_active,
            )
        )

    def get_snapshot(self, camera_id: str) -> CameraRuntimeSnapshot | None:
        with self._lock:
            worker = self._workers.get(camera_id)
        return worker.snapshot() if worker is not None else None

    def get_worker(self, camera_id: str) -> CameraStreamWorker | None:
        with self._lock:
            return self._workers.get(camera_id)

    def active_stream_count(self) -> int:
        with self._lock:
            return sum(1 for w in self._workers.values() if w.stream_active)

    def shutdown_all(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for worker in workers:
            worker.stop()
