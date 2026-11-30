"""Recorded MP4 River/Pollution Video Analysis service (Part A & Part E)."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.service import process_alert_candidate
from app.modules.vision.cv_engine import BOOM_CALIBRATION_NOTE, VisionEngine
from app.modules.vision.models import RecordedVideoAnalysisRecord
from app.modules.vision.schemas import (
    DetectedObject,
    RecordedVideoAnalysisResponse,
    RecordedVideoFrameResult,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def analyze_recorded_mp4(
    *,
    db: Session,
    settings: Settings,
    raw_bytes: bytes,
    filename: str,
    city: str,
    boom_id: str | None,
    sample_fps: float = 1.0,
    roi_normalized: list[float] | None = None,
    calibration_factor: float = 1.0,
    use_bytetrack: bool = True,
    emit_alert: bool = False,
    clip_role: str = "general",
    source_context: str | None = None,
    recorded_date: str | None = None,
) -> RecordedVideoAnalysisResponse:
    """Validate an uploaded MP4, sample frames at sample_fps, run YOLO+ByteTrack, and persist results."""
    t_proc_start = time.perf_counter()
    normalized_role = (
        clip_role if clip_role in {"general", "before_cleanup", "after_cleanup"} else "general"
    )
    cleaned_source = (source_context or "").strip()[:160] or None
    cleaned_date = (recorded_date or "").strip()[:64] or None
    if not raw_bytes:
        raise ValueError("Uploaded MP4 file is empty.")
    if len(raw_bytes) > settings.vision_max_video_bytes:
        raise OverflowError(
            f"Video exceeds max upload limit ({settings.vision_max_video_bytes // (1024 * 1024)} MB)."
        )
    if Path(filename or "").suffix.lower() != ".mp4":
        raise ValueError("Only .mp4 recorded video files are supported.")

    sample_fps_clamped = max(0.2, min(5.0, float(sample_fps)))
    roi = roi_normalized or [0.15, 0.35, 0.85, 0.85]
    cal = max(0.1, min(3.0, float(calibration_factor)))

    vid_id = f"VID-{uuid.uuid4().hex[:10].upper()}"
    videos_dir = settings.resolve_uploads_dir() / "videos"
    analyses_dir = settings.resolve_uploads_dir() / "analyses"
    videos_dir.mkdir(parents=True, exist_ok=True)
    analyses_dir.mkdir(parents=True, exist_ok=True)

    video_filename = f"{vid_id}.mp4"
    video_path = videos_dir / video_filename
    video_path.write_bytes(raw_bytes)

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError("Unable to decode uploaded MP4 video stream.")
        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        video_fps = raw_fps if raw_fps > 0.1 else 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

        if width <= 0 or height <= 0:
            raise ValueError("MP4 container reports invalid video dimensions.")

        # Some MP4 writers omit frame count header; count during decode if needed
        duration_sec = (total_frames / video_fps) if total_frames > 0 else 0.0
        if duration_sec > settings.vision_max_video_seconds:
            raise ValueError(
                f"Video duration ({duration_sec:.1f}s) exceeds max limit ({settings.vision_max_video_seconds:.0f}s)."
            )

        engine = VisionEngine(settings)
        engine.reset_tracker()
        model_caps = engine.inspect_model_capabilities()
        weights_ok = engine.weights_exist() and bool(model_caps["model_load_verified"])
        ultralytics_ok = engine.ultralytics_installed()
        model_status = (
            "runtime_unavailable"
            if not ultralytics_ok
            else ("ready" if weights_ok else "weights_missing")
        )

        step = max(1, int(round(video_fps / sample_fps_clamped)))
        max_sampled = 120
        frame_results: list[RecordedVideoFrameResult] = []
        unique_tracks: set[int] = set()
        coverages: list[float] = []
        total_detections = 0
        tracker_mode_used = "single_frame_awaiting_weights"
        frame_idx = 0
        decoded_any = False

        while len(frame_results) < max_sampled:
            ok, frame = cap.read()
            if not ok or frame is None or frame.size == 0:
                break
            decoded_any = True
            if frame_idx % step == 0:
                ts_sec = round(frame_idx / video_fps, 2)
                if (ts_sec) > settings.vision_max_video_seconds:
                    raise ValueError(
                        f"Video exceeds max duration limit ({settings.vision_max_video_seconds:.0f}s)."
                    )
                sparse_fps_guard = use_bytetrack and sample_fps_clamped < 3.0
                res = engine.analyze_frame(
                    frame=frame,
                    boom_id=boom_id,
                    use_bytetrack=use_bytetrack and not sparse_fps_guard,
                    persist_tracks=True,
                    roi_normalized=roi,
                    calibration_factor=cal,
                    max_inference_width=settings.vision_default_inference_width,
                    imgsz=settings.yolo_inference_imgsz,
                )
                tracker_mode_used = (
                    "yolo_single_frame_sparse_fps"
                    if (sparse_fps_guard and res.tracker_mode == "yolo_single_frame")
                    else res.tracker_mode
                )
                ann_name = f"{vid_id}_f{frame_idx}.jpg"
                ann_path = analyses_dir / ann_name
                cv2.imwrite(str(ann_path), res.annotated_frame)
                from app.core.media_storage import backup_file_to_cloud

                backup_file_to_cloud(
                    settings,
                    object_path=f"vision_uploads/analyses/{ann_name}",
                    local_file_path=ann_path,
                    content_type="image/jpeg",
                )

                total_detections += len(res.detections)
                for d in res.detections:
                    if d.track_id is not None:
                        unique_tracks.add(d.track_id)
                cov = res.boom_fill_estimate.estimated_surface_coverage_pct
                if cov is not None:
                    coverages.append(cov)

                frame_results.append(
                    RecordedVideoFrameResult(
                        frame_index=frame_idx,
                        video_timestamp_sec=ts_sec,
                        tracker_mode=tracker_mode_used,
                        detection_count=len(res.detections),
                        detections=res.detections,
                        boom_coverage_pct=cov,
                        annotated_image_url=f"/api/v1/vision/uploads/analyses/{ann_name}",
                    )
                )
            frame_idx += 1

        if not decoded_any or not frame_results:
            raise ValueError("Uploaded MP4 contained zero decodable video frames.")
        if total_frames <= 0:
            total_frames = frame_idx
            duration_sec = round(total_frames / video_fps, 2)
        else:
            duration_sec = round(duration_sec, 2)
    except Exception:
        cap.release()
        video_path.unlink(missing_ok=True)
        raise
    else:
        cap.release()

    from app.core.media_storage import backup_file_to_cloud

    backup_file_to_cloud(
        settings,
        object_path=f"vision_uploads/videos/{video_filename}",
        local_file_path=video_path,
        content_type="video/mp4",
    )

    max_cov = round(max(coverages), 2) if coverages else None
    avg_cov = round(sum(coverages) / len(coverages), 2) if coverages else None
    proc_duration = round(max(0.001, time.perf_counter() - t_proc_start), 3)
    now_iso = _utc_now_iso()

    record = RecordedVideoAnalysisRecord(
        id=vid_id,
        city=city.strip().lower(),
        boom_id=boom_id.strip() if boom_id else None,
        filename=Path(filename).name,
        video_filename=video_filename,
        file_size_bytes=len(raw_bytes),
        duration_seconds=duration_sec,
        video_fps=round(video_fps, 2),
        total_frames=total_frames,
        width=width,
        height=height,
        sample_fps=sample_fps_clamped,
        frames_processed=len(frame_results),
        roi_json=json.dumps(roi),
        roi_calibration_factor=cal,
        model_status=model_status,
        tracker_mode=tracker_mode_used,
        supported_classes_json=json.dumps(model_caps["supported_classes"]),
        total_detections=total_detections,
        unique_track_ids_json=json.dumps(sorted(unique_tracks)),
        max_boom_coverage_pct=max_cov,
        avg_boom_coverage_pct=avg_cov,
        processing_duration_seconds=proc_duration,
        clip_role=normalized_role,
        source_context=cleaned_source,
        recorded_date=cleaned_date,
        frame_results_json=json.dumps([f.model_dump() for f in frame_results]),
        created_at=now_iso,
    )
    db.add(record)
    db.commit()

    if emit_alert and max_cov is not None and max_cov >= settings.alert_boom_fill_threshold_pct:
        process_alert_candidate(
            db=db,
            settings=settings,
            dedup_key=f"recorded_video_cov:{vid_id}",
            event_type="boom_fill_threshold",
            severity="WARNING",
            city=record.city,
            asset_id=record.boom_id or vid_id,
            title=f"RECORDED VIDEO ANALYSIS Coverage Flag — {record.filename}",
            measured_or_estimated_value=f"Max {max_cov:.1f}% CV ESTIMATE (prerecorded clip)",
            data_provenance="AI ESTIMATE",
            source="Stage 10 RECORDED VIDEO ANALYSIS (Prerecorded MP4 + VisionEngine)",
            explanation=(
                f"Prerecorded video '{record.filename}' ({duration_sec:.1f}s) reached max {max_cov:.1f}% "
                "calibrated ROI coverage. Historical footage is NOT a live real-time camera event."
            ),
            recommended_action="Review frame timestamps in Recorded Video Analysis report before dispatch.",
            event_timestamp=now_iso,
        )

    return _video_record_to_schema(record)


def _video_record_to_schema(record: RecordedVideoAnalysisRecord) -> RecordedVideoAnalysisResponse:
    raw_frames = json.loads(record.frame_results_json or "[]")
    frames = [
        RecordedVideoFrameResult(
            frame_index=item["frame_index"],
            video_timestamp_sec=item["video_timestamp_sec"],
            tracker_mode=item["tracker_mode"],
            detection_count=item["detection_count"],
            detections=[DetectedObject(**d) for d in item.get("detections", [])],
            boom_coverage_pct=item.get("boom_coverage_pct"),
            annotated_image_url=item.get("annotated_image_url"),
        )
        for item in raw_frames
    ]
    counts: Counter[str] = Counter()
    confirmed_count = 0
    uncertain_count = 0
    for fr in frames:
        for det in fr.detections:
            counts[det.label] += 1
            if det.confidence_tier == "uncertain":
                uncertain_count += 1
            else:
                confirmed_count += 1
    sorted_class_counts = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    raw_role = getattr(record, "clip_role", None) or "general"
    role = raw_role if raw_role in {"general", "before_cleanup", "after_cleanup"} else "general"
    has_oversized = any(
        (det.box_area_pct or 0.0) >= 60.0 for fr in frames for det in fr.detections
    )
    cal_note = (
        f"{BOOM_CALIBRATION_NOTE} WARNING: Includes >=60% frame-spanning UNCERTAIN box(es), "
        "so coverage reflects an unlocalized classifier guess rather than discrete floating waste."
        if has_oversized
        else BOOM_CALIBRATION_NOTE
    )
    return RecordedVideoAnalysisResponse(
        id=record.id,
        source_label="RECORDED VIDEO ANALYSIS",
        city=record.city,
        boom_id=record.boom_id,
        filename=record.filename,
        video_url=f"/api/v1/vision/uploads/videos/{record.video_filename}",
        file_size_bytes=record.file_size_bytes,
        duration_seconds=record.duration_seconds,
        video_fps=record.video_fps,
        total_frames=record.total_frames,
        width=record.width,
        height=record.height,
        sample_fps=record.sample_fps,
        frames_processed=record.frames_processed,
        roi_box_normalized=json.loads(record.roi_json),
        roi_calibration_factor=record.roi_calibration_factor,
        model_status=record.model_status,  # type: ignore[arg-type]
        detection_label="READY" if record.model_status == "ready" else "DETECTION UNAVAILABLE",
        tracker_mode=record.tracker_mode,
        supported_classes=json.loads(record.supported_classes_json or "[]"),
        total_detections=record.total_detections,
        confirmed_detections=confirmed_count,
        uncertain_detections=uncertain_count,
        class_counts=sorted_class_counts,
        unique_track_ids=json.loads(record.unique_track_ids_json or "[]"),
        max_boom_coverage_pct=record.max_boom_coverage_pct,
        avg_boom_coverage_pct=record.avg_boom_coverage_pct,
        processing_duration_seconds=getattr(record, "processing_duration_seconds", None),
        clip_role=role,  # type: ignore[arg-type]
        source_context=getattr(record, "source_context", None),
        recorded_date=getattr(record, "recorded_date", None),
        is_mass_estimate=False,
        calibration_note=cal_note,
        frame_results=frames,
        created_at=record.created_at,
    )


def list_recorded_videos(db: Session, city: str | None = None, limit: int = 20) -> list[RecordedVideoAnalysisResponse]:
    stmt = select(RecordedVideoAnalysisRecord).order_by(RecordedVideoAnalysisRecord.created_at.desc()).limit(limit)
    if city:
        stmt = stmt.where(RecordedVideoAnalysisRecord.city == city.strip().lower())
    rows = db.scalars(stmt).all()
    return [_video_record_to_schema(r) for r in rows]


def get_recorded_video_detail(db: Session, video_id: str) -> RecordedVideoAnalysisResponse | None:
    row = db.get(RecordedVideoAnalysisRecord, video_id)
    return _video_record_to_schema(row) if row is not None else None


def export_recorded_video_csv(view: RecordedVideoAnalysisResponse) -> str:
    """Serialize recorded video frame detections, class counts, timing, and CV ROI coverage to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "video_id",
            "source_label",
            "clip_role",
            "source_context",
            "recorded_date",
            "processing_duration_seconds",
            "class_counts_json",
            "filename",
            "city",
            "boom_id",
            "frame_index",
            "video_timestamp_sec",
            "tracker_mode",
            "detection_count",
            "detections_summary",
            "boom_coverage_pct_cv_estimate",
            "is_mass_estimate",
        ]
    )
    class_counts_str = json.dumps(view.class_counts)
    for fr in view.frame_results:
        summary = "; ".join(
            f"{d.label}({d.confidence:.2f},{d.confidence_tier}"
            + (f",area={d.box_area_pct:.0f}%" if d.box_area_pct is not None else "")
            + (f",track#{d.track_id}" if d.track_id is not None else "")
            + ")"
            for d in fr.detections
        )
        writer.writerow(
            [
                view.id,
                view.source_label,
                view.clip_role,
                view.source_context or "",
                view.recorded_date or view.created_at,
                view.processing_duration_seconds if view.processing_duration_seconds is not None else "",
                class_counts_str,
                view.filename,
                view.city,
                view.boom_id or "",
                fr.frame_index,
                fr.video_timestamp_sec,
                fr.tracker_mode,
                fr.detection_count,
                summary,
                fr.boom_coverage_pct if fr.boom_coverage_pct is not None else "",
                "FALSE",
            ]
        )
    return buf.getvalue()
