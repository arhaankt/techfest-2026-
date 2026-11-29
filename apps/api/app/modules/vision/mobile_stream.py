"""Authenticated real-time mobile browser camera (LIVE TEST CAMERA) session & WebSocket manager."""

from __future__ import annotations

import hmac
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import cv2
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.vision.cv_engine import VisionEngine
from app.modules.vision.schemas import (
    DetectionAnalysisResponse,
    MobileCameraSessionView,
    RealtimeCameraState,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class MobileSessionState:
    session_id: str
    city: str
    boom_id: str | None
    label: str
    ingest_token: str
    viewer_token: str
    inference_fps: float
    inference_width: int
    roi_normalized: list[float]
    calibration_factor: float
    alert_coverage_threshold_pct: float
    created_at: str
    engine: VisionEngine

    realtime_state: RealtimeCameraState = "CONNECTING"
    stream_active: bool = True
    frames_received: int = 0
    last_frame_at: str | None = None
    last_frame_mono: float = 0.0
    last_inference_mono: float = 0.0
    measured_fps: float | None = None
    last_error: str | None = None
    latest_jpeg: bytes | None = None
    latest_analysis: DetectionAnalysisResponse | None = None
    frame_seq: int = 0
    was_connected: bool = False
    disconnect_alert_sent: bool = False
    fps_window_start: float = 0.0
    fps_window_count: int = 0


class MobileCameraManager:
    """Manages token-authenticated phone camera ingest sessions & ByteTrack isolation."""

    def __init__(self, *, settings: Settings, session_factory: sessionmaker[Session]) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._sessions: dict[str, MobileSessionState] = {}

    def create_session(
        self,
        *,
        city: str,
        boom_id: str | None,
        label: str,
        inference_fps: float,
        inference_width: int,
        roi_normalized: list[float],
        calibration_factor: float,
        alert_coverage_threshold_pct: float,
    ) -> MobileSessionState:
        with self._lock:
            active = [s for s in self._sessions.values() if s.stream_active]
            if len(active) >= max(1, self._settings.vision_max_mobile_sessions):
                # Reap oldest stopped/stale session if full, else reject cleanly
                raise OverflowError(
                    f"Maximum mobile live sessions ({self._settings.vision_max_mobile_sessions}) reached. Stop an unused session first."
                )

            sid = f"MOB-{uuid.uuid4().hex[:8].upper()}"
            ingest_tok = secrets.token_urlsafe(24)
            viewer_tok = secrets.token_urlsafe(24)
            now_iso = _utc_now_iso()
            st = MobileSessionState(
                session_id=sid,
                city=city,
                boom_id=boom_id.strip() if boom_id else None,
                label=label.strip(),
                ingest_token=ingest_tok,
                viewer_token=viewer_tok,
                inference_fps=inference_fps,
                inference_width=inference_width,
                roi_normalized=roi_normalized,
                calibration_factor=calibration_factor,
                alert_coverage_threshold_pct=alert_coverage_threshold_pct,
                created_at=now_iso,
                engine=VisionEngine(self._settings),
                fps_window_start=time.monotonic(),
            )
            self._sessions[sid] = st
            return st

    def authorize_ingest(self, session_id: str, token: str | None) -> MobileSessionState | None:
        if not token:
            return None
        with self._lock:
            st = self._sessions.get(session_id)
            if st is None or not hmac.compare_digest(st.ingest_token, token):
                return None
            return st

    def authorize_viewer(self, session_id: str, token: str | None) -> MobileSessionState | None:
        if not token:
            return None
        with self._lock:
            st = self._sessions.get(session_id)
            if st is None or not hmac.compare_digest(st.viewer_token, token):
                return None
            return st

    def process_incoming_frame(
        self,
        session_id: str,
        ingest_token: str,
        raw_bytes: bytes,
    ) -> MobileCameraSessionView:
        st = self.authorize_ingest(session_id, ingest_token)
        if st is None:
            raise PermissionError("Invalid or expired mobile ingest token.")
        if len(raw_bytes) > min(self._settings.field_max_upload_bytes, 4 * 1024 * 1024):
            raise OverflowError("Incoming mobile frame exceeds 4 MB frame limit.")

        frame = st.engine.decode_image_bytes(raw_bytes)
        now_mono = time.monotonic()
        now_iso = _utc_now_iso()

        with self._lock:
            st.stream_active = True
            st.was_connected = True
            st.disconnect_alert_sent = False
            st.realtime_state = "CONNECTED"
            st.last_frame_at = now_iso
            st.last_frame_mono = now_mono
            st.frames_received += 1
            st.last_error = None

            st.fps_window_count += 1
            elapsed = now_mono - st.fps_window_start
            if elapsed >= 1.5:
                st.measured_fps = round(st.fps_window_count / elapsed, 2)
                st.fps_window_count = 0
                st.fps_window_start = now_mono

            min_interval = 1.0 / max(0.2, min(5.0, st.inference_fps))
            should_infer = (now_mono - st.last_inference_mono) >= min_interval or st.latest_analysis is None
            if should_infer:
                st.last_inference_mono = now_mono

        analysis_schema: DetectionAnalysisResponse | None = None
        if should_infer:
            result = st.engine.analyze_frame(
                frame=frame,
                boom_id=st.boom_id,
                use_bytetrack=True,
                persist_tracks=True,
                roi_normalized=st.roi_normalized,
                calibration_factor=st.calibration_factor,
                max_inference_width=st.inference_width,
            )
            display_frame = result.annotated_frame
            analysis_schema = DetectionAnalysisResponse(
                analysis_id=f"MOBFRAME-{st.session_id}-{st.frames_received}",
                source_type="rtsp_frame",
                camera_id=st.session_id,
                boom_id=st.boom_id,
                filename=f"{st.session_id}_mobile.jpg",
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
            self._maybe_emit_mobile_alerts(st, analysis_schema)
        else:
            display_frame = frame.copy()
            h, w = display_frame.shape[:2]
            rx1, ry1, rx2, ry2 = st.roi_normalized
            cv2.rectangle(
                display_frame,
                (int(rx1 * w), int(ry1 * h)),
                (int(rx2 * w), int(ry2 * h)),
                (238, 211, 34),
                2,
            )
            cv2.putText(
                display_frame,
                f"LIVE TEST CAMERA | {st.session_id} | {now_iso[:19]}Z",
                (12, 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (45, 212, 191),
                2,
                cv2.LINE_AA,
            )

        ok, enc = cv2.imencode(".jpg", display_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self._cond:
                st.latest_jpeg = enc.tobytes()
                if analysis_schema is not None:
                    st.latest_analysis = analysis_schema
                st.frame_seq += 1
                self._cond.notify_all()

        return self.to_view(st)

    def mark_disconnected(self, session_id: str, reason: str) -> None:
        should_alert = False
        st_ref: MobileSessionState | None = None
        with self._cond:
            st = self._sessions.get(session_id)
            if st is None:
                return
            if st.was_connected and not st.disconnect_alert_sent:
                st.disconnect_alert_sent = True
                should_alert = True
                st_ref = st
            st.realtime_state = "DISCONNECTED"
            st.last_error = reason[:300]
            self._cond.notify_all()

        if should_alert and st_ref is not None:
            db = self._session_factory()
            try:
                process_alert_candidate(
                    db=db,
                    settings=self._settings,
                    dedup_key=f"mobile_cam_disconnected:{st_ref.session_id}",
                    event_type="camera_disconnected",
                    severity="WARNING",
                    city=st_ref.city,
                    asset_id=st_ref.session_id,
                    title=f"LIVE TEST CAMERA Disconnected — {st_ref.session_id}",
                    measured_or_estimated_value="CONNECTED -> DISCONNECTED",
                    data_provenance="LIVE",
                    source="Stage 10 LIVE TEST CAMERA (Android WebSocket)",
                    explanation=f"Mobile test camera '{st_ref.label}' lost connection: {reason}",
                    recommended_action="Reconnect from the mobile device browser to resume LIVE TEST CAMERA feed.",
                )
            except Exception:
                db.rollback()
            finally:
                db.close()

    def stop_session(self, session_id: str, *, viewer_or_ingest_token: str | None = None, allow_admin: bool = False) -> MobileCameraSessionView | None:
        with self._cond:
            st = self._sessions.get(session_id)
            if st is None:
                return None
            if not allow_admin:
                if not viewer_or_ingest_token or not (
                    hmac.compare_digest(st.viewer_token, viewer_or_ingest_token)
                    or hmac.compare_digest(st.ingest_token, viewer_or_ingest_token)
                ):
                    raise PermissionError("Unauthorized to stop mobile camera session.")
            st.stream_active = False
            st.realtime_state = "DISCONNECTED"
            st.latest_jpeg = None
            st.last_error = "Mobile camera session stopped by operator."
            self._cond.notify_all()
            return self.to_view(st)

    def _refresh_staleness_locked(self) -> None:
        now_mono = time.monotonic()
        for st in self._sessions.values():
            if st.stream_active and st.was_connected and (now_mono - st.last_frame_mono) > 12.0:
                if st.realtime_state == "CONNECTED":
                    st.realtime_state = "RECONNECTING"
                    st.last_error = "No mobile camera frames received in >12s; awaiting reconnect."

    def list_sessions(self) -> list[MobileCameraSessionView]:
        with self._lock:
            self._refresh_staleness_locked()
            return [self.to_view(s) for s in self._sessions.values()]

    def get_session_view(self, session_id: str, token: str | None = None) -> MobileCameraSessionView | None:
        with self._lock:
            self._refresh_staleness_locked()
            st = self._sessions.get(session_id)
            if st is None:
                return None
            if token is not None and not (
                hmac.compare_digest(st.viewer_token, token)
                or hmac.compare_digest(st.ingest_token, token)
            ):
                return None
            return self.to_view(st)

    def get_latest_jpeg(self, session_id: str, viewer_token: str) -> bytes | None:
        st = self.authorize_viewer(session_id, viewer_token)
        if st is None:
            raise PermissionError("Invalid viewer token.")
        with self._lock:
            return st.latest_jpeg

    def wait_for_next_jpeg(self, session_id: str, viewer_token: str, last_seq: int, timeout: float = 2.0) -> tuple[int, bytes | None, bool]:
        st = self.authorize_viewer(session_id, viewer_token)
        if st is None:
            raise PermissionError("Invalid viewer token.")
        with self._cond:
            if st.frame_seq == last_seq and st.stream_active:
                self._cond.wait(timeout=timeout)
            return st.frame_seq, st.latest_jpeg, st.stream_active

    def _maybe_emit_mobile_alerts(self, st: MobileSessionState, analysis: DetectionAnalysisResponse) -> None:
        cov = analysis.boom_fill_estimate.estimated_surface_coverage_pct
        trigger_cov = cov is not None and cov >= st.alert_coverage_threshold_pct
        trigger_waste = analysis.weights_available and analysis.detection_count > 0
        if not trigger_cov and not trigger_waste:
            return

        db = self._session_factory()
        try:
            if trigger_cov and cov is not None:
                process_alert_candidate(
                    db=db,
                    settings=self._settings,
                    dedup_key=f"mobile_boom_cov:{st.session_id}",
                    event_type="boom_fill_threshold",
                    severity="HIGH",
                    city=st.city,
                    asset_id=st.boom_id or st.session_id,
                    title=f"LIVE TEST CAMERA Coverage Alert — {st.session_id}",
                    measured_or_estimated_value=f"{cov:.1f}% CV ESTIMATE (not kg mass)",
                    data_provenance="AI ESTIMATE",
                    source="Stage 10 LIVE TEST CAMERA (Mobile Browser + VisionEngine)",
                    explanation=f"Mobile camera '{st.label}' estimated {cov:.1f}% calibrated ROI coverage.",
                    recommended_action="Verify physical site condition; test camera source is not municipal CCTV.",
                    event_timestamp=analysis.timestamp,
                )
            if trigger_waste:
                labels = ", ".join(sorted({d.label for d in analysis.detections})[:4])
                process_alert_candidate(
                    db=db,
                    settings=self._settings,
                    dedup_key=f"mobile_waste:{st.session_id}",
                    event_type="camera_waste_detected",
                    severity="WARNING",
                    city=st.city,
                    asset_id=st.session_id,
                    title=f"LIVE TEST CAMERA Detections — {st.session_id}",
                    measured_or_estimated_value=f"{analysis.detection_count} objects ({labels})",
                    data_provenance="AI ESTIMATE",
                    source="Stage 10 LIVE TEST CAMERA (Mobile Browser + YOLO/ByteTrack)",
                    explanation=f"Detected {analysis.detection_count} objects ({labels}) on mobile test feed.",
                    recommended_action="Inspect live annotated mobile feed in Command Centre.",
                    event_timestamp=analysis.timestamp,
                )
        except Exception:
            db.rollback()
        finally:
            db.close()

    def to_view(self, st: MobileSessionState) -> MobileCameraSessionView:
        caps = st.engine.inspect_model_capabilities()
        ready = st.engine.weights_exist() and st.engine.ultralytics_installed() and caps["model_load_verified"]
        return MobileCameraSessionView(
            session_id=st.session_id,
            source_label="LIVE TEST CAMERA",
            city=st.city,
            boom_id=st.boom_id,
            label=st.label,
            realtime_state=st.realtime_state,
            detection_label="READY" if ready else "DETECTION UNAVAILABLE",
            supported_classes=caps["supported_classes"],
            stream_active=st.stream_active,
            frames_received=st.frames_received,
            last_frame_at=st.last_frame_at,
            measured_fps=st.measured_fps,
            inference_fps=st.inference_fps,
            inference_width=st.inference_width,
            roi_box_normalized=st.roi_normalized,
            calibration_factor=st.calibration_factor,
            alert_coverage_threshold_pct=st.alert_coverage_threshold_pct,
            last_error=st.last_error,
            latest_analysis=st.latest_analysis,
            created_at=st.created_at,
        )

    def shutdown_all(self) -> None:
        with self._cond:
            for st in self._sessions.values():
                st.stream_active = False
                st.latest_jpeg = None
            self._sessions.clear()
            self._cond.notify_all()
