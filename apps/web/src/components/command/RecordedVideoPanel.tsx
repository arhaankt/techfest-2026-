/* eslint-disable @next/next/no-img-element */
"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import type { BoomLocation, CityId } from "@/services/api/commandCentre";
import {
  analyzeRecordedVideo,
  fetchRecordedVideos,
  getRecordedVideoReportUrl,
  resolveVisionMediaUrl,
  type RecordedVideoAnalysisResponse,
  type VideoClipRole,
} from "@/services/api/vision";

interface RecordedVideoPanelProps {
  city: CityId;
  booms: BoomLocation[];
}

interface ClassReportRow {
  label: string;
  count: number;
  confirmedCount: number;
  uncertainCount: number;
  avgConfidence: number;
  trackIds: number[];
  timestamps: number[];
}

function buildClassReport(video: RecordedVideoAnalysisResponse): ClassReportRow[] {
  const map = new Map<
    string,
    {
      count: number;
      confirmed: number;
      uncertain: number;
      confSum: number;
      tracks: Set<number>;
      timestamps: Set<number>;
    }
  >();
  for (const fr of video.frame_results) {
    for (const det of fr.detections) {
      let entry = map.get(det.label);
      if (!entry) {
        entry = { count: 0, confirmed: 0, uncertain: 0, confSum: 0, tracks: new Set(), timestamps: new Set() };
        map.set(det.label, entry);
      }
      entry.count += 1;
      if (det.confidence_tier === "uncertain") {
        entry.uncertain += 1;
      } else {
        entry.confirmed += 1;
      }
      entry.confSum += det.confidence;
      if (det.track_id !== null && det.track_id !== undefined) {
        entry.tracks.add(det.track_id);
      }
      entry.timestamps.add(fr.video_timestamp_sec);
    }
  }
  return Array.from(map.entries())
    .map(([label, v]) => ({
      label,
      count: v.count,
      confirmedCount: v.confirmed,
      uncertainCount: v.uncertain,
      avgConfidence: v.count > 0 ? v.confSum / v.count : 0,
      trackIds: Array.from(v.tracks).sort((a, b) => a - b),
      timestamps: Array.from(v.timestamps).sort((a, b) => a - b),
    }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
}

function formatClipSourceAndDate(video: RecordedVideoAnalysisResponse): {
  sourceText: string;
  dateText: string;
} {
  const sourceText = video.source_context
    ? `${video.source_label} · ${video.source_context}`
    : `${video.source_label} · User Uploaded MP4`;
  const analyzedStr = new Date(video.created_at).toLocaleString();
  const dateText = video.recorded_date
    ? `Recorded Date: ${video.recorded_date} (Analyzed: ${analyzedStr})`
    : `Recorded Date Unspecified · Analyzed: ${analyzedStr}`;
  return { sourceText, dateText };
}

export function RecordedVideoPanel({ city, booms }: RecordedVideoPanelProps) {
  const [history, setHistory] = useState<RecordedVideoAnalysisResponse[]>([]);
  const [selected, setSelected] = useState<RecordedVideoAnalysisResponse | null>(null);
  const [activeFrameIdx, setActiveFrameIdx] = useState(0);

  const [beforeVideoId, setBeforeVideoId] = useState<string>("");
  const [afterVideoId, setAfterVideoId] = useState<string>("");

  const [file, setFile] = useState<File | null>(null);
  const [boomId, setBoomId] = useState(booms[0]?.id ?? "");
  const [sampleFps, setSampleFps] = useState("1.0");
  const [clipRole, setClipRole] = useState<VideoClipRole>("general");
  const [sourceContext, setSourceContext] = useState("");
  const [recordedDate, setRecordedDate] = useState("");
  const [roiX1, setRoiX1] = useState("0.15");
  const [roiY1, setRoiY1] = useState("0.35");
  const [roiX2, setRoiX2] = useState("0.85");
  const [roiY2, setRoiY2] = useState("0.85");
  const [calFactor, setCalFactor] = useState("1.0");
  const [useBytetrack, setUseBytetrack] = useState(true);
  const [emitAlert, setEmitAlert] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      const list = await fetchRecordedVideos(city);
      setHistory(list);
      setSelected((prev) => {
        if (prev) {
          const match = list.find((v) => v.id === prev.id);
          if (match) return match;
        }
        return list[0] ?? null;
      });
      setBeforeVideoId((prev) => {
        if (prev && list.some((v) => v.id === prev)) return prev;
        const taggedBefore = list.find((v) => v.clip_role === "before_cleanup");
        return taggedBefore?.id ?? list[1]?.id ?? list[0]?.id ?? "";
      });
      setAfterVideoId((prev) => {
        if (prev && list.some((v) => v.id === prev)) return prev;
        const taggedAfter = list.find((v) => v.clip_role === "after_cleanup");
        return taggedAfter?.id ?? list[0]?.id ?? "";
      });
    } catch {
      // ignore transient list failure
    }
  }, [city]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await analyzeRecordedVideo({
        file,
        city,
        boomId: boomId || undefined,
        sampleFps: Number(sampleFps) || 1.0,
        roiBox: [Number(roiX1), Number(roiY1), Number(roiX2), Number(roiY2)],
        calibrationFactor: Number(calFactor) || 1.0,
        useBytetrack,
        emitAlert,
        clipRole,
        sourceContext: sourceContext.trim() || undefined,
        recordedDate: recordedDate.trim() || undefined,
      });
      setSelected(res);
      setActiveFrameIdx(0);
      if (res.clip_role === "before_cleanup") setBeforeVideoId(res.id);
      if (res.clip_role === "after_cleanup") setAfterVideoId(res.id);
      setFile(null);
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze uploaded MP4.");
    } finally {
      setSubmitting(false);
    }
  };

  const activeFrame = selected?.frame_results[activeFrameIdx] ?? selected?.frame_results[0] ?? null;
  const videoPlayUrl = selected ? resolveVisionMediaUrl(selected.video_url) : null;
  const frameImgUrl = activeFrame ? resolveVisionMediaUrl(activeFrame.annotated_image_url) : null;
  const classReport = useMemo(() => (selected ? buildClassReport(selected) : []), [selected]);
  const beforeClip = history.find((v) => v.id === beforeVideoId) ?? null;
  const afterClip = history.find((v) => v.id === afterVideoId) ?? null;

  return (
    <div className="space-y-4 text-xs">
      {/* Upload & Config Form */}
      <form
        onSubmit={handleAnalyze}
        className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-cyan-400/40 bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-cyan-200">
                RECORDED VIDEO ANALYSIS
              </span>
              <h3 className="text-sm font-semibold text-slate-100">
                Upload Prerecorded River / Boom MP4 Footage
              </h3>
            </div>
            <p className="mt-1 text-slate-400">
              Extracts real video frames at your configured sample FPS and runs VisionEngine +
              ByteTrack. Prerecorded clips always show video clip timestamps, never live wall-clock time.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <label className="space-y-1 md:col-span-2">
            <span className="text-[11px] text-slate-400">MP4 Video File (max 50 MB / 180s) *</span>
            <input
              type="file"
              accept=".mp4,video/mp4"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-200"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Monitoring Boom</span>
            <select
              value={boomId}
              onChange={(e) => setBoomId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            >
              <option value="">Unassigned</option>
              {booms.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.id} — {b.name}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Sample Processing FPS (0.2–5)</span>
            <input
              type="number"
              step="0.2"
              min="0.2"
              max="5"
              value={sampleFps}
              onChange={(e) => setSampleFps(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
        </div>

        {/* Clip Source, Role & Date Provenance Metadata */}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Clip Stage / Comparison Role</span>
            <select
              value={clipRole}
              onChange={(e) => setClipRole(e.target.value as VideoClipRole)}
              className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            >
              <option value="general">General Analysis</option>
              <option value="before_cleanup">Before Cleanup</option>
              <option value="after_cleanup">After Cleanup</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Source Context Label (Optional)</span>
            <input
              type="text"
              maxLength={160}
              value={sourceContext}
              onChange={(e) => setSourceContext(e.target.value)}
              placeholder="e.g. Mithi River Bank Handheld MP4"
              className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100 placeholder:text-slate-500"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Actual Recording Date (Optional)</span>
            <input
              type="date"
              value={recordedDate}
              onChange={(e) => setRecordedDate(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
        </div>

        {/* Boom ROI Calibration */}
        <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
          <label className="text-[10px] text-slate-400">
            ROI x1
            <input
              type="number"
              step="0.05"
              min="0"
              max="0.95"
              value={roiX1}
              onChange={(e) => setRoiX1(e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
            />
          </label>
          <label className="text-[10px] text-slate-400">
            ROI y1
            <input
              type="number"
              step="0.05"
              min="0"
              max="0.95"
              value={roiY1}
              onChange={(e) => setRoiY1(e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
            />
          </label>
          <label className="text-[10px] text-slate-400">
            ROI x2
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="1"
              value={roiX2}
              onChange={(e) => setRoiX2(e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
            />
          </label>
          <label className="text-[10px] text-slate-400">
            ROI y2
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="1"
              value={roiY2}
              onChange={(e) => setRoiY2(e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
            />
          </label>
          <label className="text-[10px] text-slate-400">
            ROI Calibration Factor
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="3"
              value={calFactor}
              onChange={(e) => setCalFactor(e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-4 text-[11px] text-slate-300">
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={useBytetrack}
                onChange={(e) => setUseBytetrack(e.target.checked)}
              />
              Enable ByteTrack Multi-Frame Tracking (active at &ge;3 fps; sparse &lt;3 fps uses single-frame detection)
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={emitAlert}
                onChange={(e) => setEmitAlert(e.target.checked)}
              />
              Flag Threshold to Alert Centre (labeled RECORDED VIDEO ANALYSIS)
            </label>
          </div>
          <button
            type="submit"
            disabled={!file || submitting}
            className="rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 py-2 font-semibold text-teal-100 hover:bg-teal-500/30 disabled:opacity-45"
          >
            {submitting ? "Extracting & Analyzing Frames..." : "Analyze Recorded MP4"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/35 px-3 py-2 text-rose-200">
            {error}
          </div>
        )}
      </form>

      {/* Active Selected Recorded Video Results + History */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Left: Analysis History */}
        <section className="space-y-2 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4 xl:col-span-4">
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-cyan-300">
            Recorded Video History ({history.length})
          </p>
          {history.length === 0 ? (
            <p className="py-6 text-center text-slate-500">
              No recorded MP4 videos analyzed yet for {city.toUpperCase()}.
            </p>
          ) : (
            <div className="max-h-[540px] space-y-2 overflow-y-auto pr-1">
              {history.map((item) => {
                const roleLabel =
                  item.clip_role === "before_cleanup"
                    ? "BEFORE CLEANUP"
                    : item.clip_role === "after_cleanup"
                      ? "AFTER CLEANUP"
                      : null;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setSelected(item);
                      setActiveFrameIdx(0);
                    }}
                    className={`w-full rounded-xl border p-3 text-left transition ${
                      selected?.id === item.id
                        ? "border-cyan-400/60 bg-cyan-950/25"
                        : "border-slate-800 bg-[#0B1120] hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px]">
                      <div className="flex items-center gap-1.5">
                        <span className="font-semibold text-cyan-200">{item.id}</span>
                        {roleLabel && (
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[9px] font-bold ${
                              item.clip_role === "before_cleanup"
                                ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
                                : "border-teal-400/45 bg-teal-500/15 text-teal-200"
                            }`}
                          >
                            {roleLabel}
                          </span>
                        )}
                      </div>
                      <span className="text-slate-400">
                        {item.duration_seconds}s · {item.frames_processed} frames
                      </span>
                    </div>
                    <p className="mt-1 truncate font-medium text-slate-100">{item.filename}</p>
                    <p className="mt-0.5 truncate font-mono text-[10px] text-slate-400">
                      {item.source_context ?? item.source_label} ·{" "}
                      {item.recorded_date ?? new Date(item.created_at).toLocaleDateString()}
                    </p>
                    <p className="mt-1 font-mono text-[10px] text-slate-400">
                      Detections: {item.total_detections} · Tracks: {item.unique_track_ids.length}
                      {item.processing_duration_seconds !== null
                        ? ` · ${item.processing_duration_seconds.toFixed(2)}s CPU`
                        : ""}{" "}
                      · {item.detection_label}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Right: Video Playback + Frame Scrubber + Report */}
        <section className="space-y-4 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4 xl:col-span-8">
          {!selected ? (
            <div className="flex h-64 items-center justify-center text-slate-400">
              Upload an MP4 clip or select a past run on the left to inspect video playback and frame detections.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded border border-cyan-400/40 bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
                      {selected.source_label}
                    </span>
                    {selected.clip_role !== "general" && (
                      <span
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${
                          selected.clip_role === "before_cleanup"
                            ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
                            : "border-teal-400/45 bg-teal-500/15 text-teal-200"
                        }`}
                      >
                        {selected.clip_role === "before_cleanup" ? "Before Cleanup" : "After Cleanup"}
                      </span>
                    )}
                    <span className="font-mono font-bold text-slate-100">{selected.filename}</span>
                    <span className="rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 font-mono text-[10px] text-amber-200">
                      YOLO: {selected.detection_label}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-400">
                    Duration: {selected.duration_seconds}s @ {selected.video_fps} fps · Sampled{" "}
                    {selected.frames_processed} frames ({selected.sample_fps} fps) · Tracker:{" "}
                    {selected.tracker_mode}
                    {selected.processing_duration_seconds !== null
                      ? ` · Processed in ${selected.processing_duration_seconds.toFixed(2)}s`
                      : ""}
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-slate-400">
                    Source: {formatClipSourceAndDate(selected).sourceText} ·{" "}
                    {formatClipSourceAndDate(selected).dateText}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-1.5 font-mono text-[11px] text-slate-200 hover:border-cyan-400/40"
                  >
                    Print Report
                  </button>
                  <a
                    href={getRecordedVideoReportUrl(selected.id, "csv")}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-lg border border-teal-400/40 bg-teal-500/15 px-3 py-1.5 font-mono text-[11px] text-teal-100"
                  >
                    Download CSV Report
                  </a>
                  <a
                    href={getRecordedVideoReportUrl(selected.id, "json")}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-1.5 font-mono text-[11px] text-slate-200"
                  >
                    JSON Report
                  </a>
                </div>
              </div>

              {/* Dual Previews: Actual Video Playback + Annotated Sampled Frame */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="space-y-1.5 rounded-xl border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="font-mono text-[10px] uppercase text-slate-400">
                    Uploaded MP4 Video Playback
                  </p>
                  {videoPlayUrl && (
                    <video
                      key={selected.id}
                      controls
                      preload="metadata"
                      src={videoPlayUrl}
                      className="aspect-video w-full rounded-lg bg-black"
                    />
                  )}
                </div>

                <div className="space-y-1.5 rounded-xl border border-slate-800 bg-[#0B1120] p-2.5">
                  <div className="flex items-center justify-between font-mono text-[10px] text-slate-400">
                    <span>Annotated Bounding-Box Frame</span>
                    {activeFrame && (
                      <span className="text-cyan-300">
                        Clip Time: {activeFrame.video_timestamp_sec}s (Frame #{activeFrame.frame_index})
                      </span>
                    )}
                  </div>
                  {frameImgUrl ? (
                    <img
                      src={frameImgUrl}
                      alt={`Sampled frame ${activeFrame?.frame_index ?? 0}`}
                      className="aspect-video w-full rounded-lg bg-black object-contain"
                    />
                  ) : (
                    <div className="flex aspect-video items-center justify-center text-slate-500">
                      No frame preview available
                    </div>
                  )}
                </div>
              </div>

              {/* Active Frame Bounding-Box Inspector (Actual YOLO Class + Confidence) */}
              {activeFrame && (
                <div className="space-y-2 rounded-xl border border-cyan-400/25 bg-[#0B1120] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-cyan-200">
                      Active Frame Detections (t={activeFrame.video_timestamp_sec.toFixed(2)}s · Frame #
                      {activeFrame.frame_index})
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">
                      {activeFrame.detections.length} bounding box
                      {activeFrame.detections.length === 1 ? "" : "es"} · Actual YOLO Class &amp; Confidence
                    </span>
                  </div>
                  {activeFrame.detections.length === 0 ? (
                    <p className="font-mono text-[11px] text-slate-400">
                      0 detections in this sampled frame (no synthetic boxes injected).
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {activeFrame.detections.map((det, idx) => {
                        const isUncertain = det.confidence_tier === "uncertain";
                        return (
                          <div
                            key={`${det.label}-${idx}-${det.track_id ?? "none"}`}
                            className={`flex flex-col justify-between gap-1.5 rounded-lg border px-2.5 py-2 font-mono text-[11px] ${
                              isUncertain
                                ? "border-amber-400/45 bg-amber-950/20"
                                : "border-teal-400/35 bg-slate-950/80"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div>
                                <p className="font-bold text-slate-100">
                                  {det.label}{" "}
                                  <span className="text-cyan-300">
                                    {det.track_id !== null ? `#${det.track_id}` : ""}
                                  </span>
                                </p>
                                <p className="text-[10px] text-slate-500">
                                  bbox [{det.bbox_xyxy.map((v) => Math.round(v)).join(", ")}]
                                  {det.box_area_pct !== null && det.box_area_pct !== undefined
                                    ? ` · ${det.box_area_pct.toFixed(1)}% frame`
                                    : ""}
                                </p>
                              </div>
                              <div className="flex flex-col items-end gap-1">
                                <span
                                  className={`rounded-md border px-2 py-0.5 font-bold ${
                                    isUncertain
                                      ? "border-amber-400/50 bg-amber-500/15 text-amber-100"
                                      : "border-teal-400/40 bg-teal-500/15 text-teal-100"
                                  }`}
                                >
                                  {(det.confidence * 100).toFixed(1)}%
                                </span>
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${
                                    isUncertain
                                      ? "bg-amber-500/20 text-amber-200"
                                      : "bg-emerald-500/20 text-emerald-200"
                                  }`}
                                >
                                  {isUncertain ? "UNCERTAIN" : "CONFIRMED"}
                                </span>
                              </div>
                            </div>
                            {det.uncertainty_reason && (
                              <p className="text-[10px] text-amber-200/90">
                                Note: {det.uncertainty_reason}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {/* Summary Strip */}
              <div className="grid grid-cols-2 gap-2.5 md:grid-cols-5">
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Detections (Confirmed / Uncertain)</p>
                  <p className="font-mono text-base font-semibold text-slate-100">
                    {selected.total_detections}{" "}
                    <span className="text-xs text-slate-400">
                      ({selected.confirmed_detections ?? 0}✓ / {selected.uncertain_detections ?? 0}?)
                    </span>
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Unique ByteTrack IDs</p>
                  <p className="font-mono text-base font-semibold text-cyan-300">
                    {selected.unique_track_ids.length}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Processing Duration</p>
                  <p className="font-mono text-base font-semibold text-amber-300">
                    {selected.processing_duration_seconds !== null
                      ? `${selected.processing_duration_seconds.toFixed(2)}s`
                      : "—"}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Max Boom Coverage (CV ESTIMATE)</p>
                  <p className="font-mono text-base font-semibold text-teal-300">
                    {selected.max_boom_coverage_pct !== null
                      ? `${selected.max_boom_coverage_pct}%`
                      : "N/A"}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Avg Coverage (Not Weight)</p>
                  <p className="font-mono text-base font-semibold text-slate-200">
                    {selected.avg_boom_coverage_pct !== null
                      ? `${selected.avg_boom_coverage_pct}%`
                      : "N/A"}
                  </p>
                </div>
              </div>

              {/* #3 Pollution Analysis Report */}
              <div className="space-y-3 rounded-xl border border-teal-400/25 bg-[#0B1120] p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded border border-teal-400/40 bg-teal-500/15 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-teal-200">
                        POLLUTION ANALYSIS REPORT
                      </span>
                      <span className="font-semibold text-slate-100">
                        Actual Detection Counts by YOLO Class, Certainty, Timestamps &amp; Duration
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[10px] text-slate-400">
                      Video {selected.id} · {selected.frames_processed} sampled frames in{" "}
                      {selected.processing_duration_seconds !== null
                        ? `${selected.processing_duration_seconds.toFixed(2)}s`
                        : "recorded run"}{" "}
                      · Tracker: {selected.tracker_mode}
                    </p>
                  </div>
                  <span className="rounded border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-200">
                    NO WEIGHT INVENTED (Weighbridge Required for kg)
                  </span>
                </div>

                {(selected.uncertain_detections ?? 0) > 0 && (
                  <p className="rounded-lg border border-amber-400/35 bg-amber-950/25 px-3 py-2 text-[11px] text-amber-100">
                    Accuracy notice: {selected.uncertain_detections} detection(s) are marked{" "}
                    <strong className="font-mono">UNCERTAIN</strong> (low confidence &lt;50% or oversized whole-frame box &ge;60% area). They are shown raw as returned by the model and never relabeled as plastic.
                  </p>
                )}

                {classReport.length === 0 ? (
                  <p className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2.5 font-mono text-[11px] text-slate-400">
                    0 waste objects detected across {selected.frames_processed} sampled frames. No
                    class counts or weights fabricated.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-slate-800">
                    <table className="w-full text-left font-mono text-[11px]">
                      <thead className="bg-slate-950 text-slate-400">
                        <tr>
                          <th className="px-3 py-2">Raw YOLO Class</th>
                          <th className="px-3 py-2">Detections (Conf / Unc)</th>
                          <th className="px-3 py-2">Avg Confidence</th>
                          <th className="px-3 py-2">ByteTrack IDs</th>
                          <th className="px-3 py-2">Observed Clip Timestamps</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800 text-slate-200">
                        {classReport.map((row) => (
                          <tr key={row.label}>
                            <td className="px-3 py-2 font-semibold text-teal-300">{row.label}</td>
                            <td className="px-3 py-2">
                              {row.count}{" "}
                              <span className="text-slate-400">
                                ({row.confirmedCount}✓ / {row.uncertainCount}?)
                              </span>
                            </td>
                            <td className="px-3 py-2">{(row.avgConfidence * 100).toFixed(1)}%</td>
                            <td className="px-3 py-2 text-cyan-300">
                              {row.trackIds.length > 0
                                ? row.trackIds.map((t) => `#${t}`).join(", ")
                                : "Single-frame"}
                            </td>
                            <td className="px-3 py-2 text-slate-300">
                              {row.timestamps.map((t) => `${t.toFixed(2)}s`).join(", ")}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Sampled Frame Detection Timeline */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-200">
                    Sampled Frame Timeline &amp; Detections (Click to Inspect Frame)
                  </span>
                  <span className="text-[10px] text-slate-500">{selected.calibration_note}</span>
                </div>
                <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                  {selected.frame_results.map((fr, idx) => (
                    <button
                      key={fr.frame_index}
                      type="button"
                      onClick={() => setActiveFrameIdx(idx)}
                      className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left font-mono text-[10px] ${
                        idx === activeFrameIdx
                          ? "border-cyan-400/55 bg-cyan-950/30 text-cyan-100"
                          : "border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700"
                      }`}
                    >
                      <span>
                        t={fr.video_timestamp_sec.toFixed(2)}s (#{fr.frame_index}) ·{" "}
                        {fr.detection_count} detections
                        {fr.detections.length > 0
                          ? ` [${fr.detections
                              .slice(0, 3)
                              .map(
                                (d) =>
                                  `${d.track_id !== null ? `#${d.track_id} ` : ""}${d.label} ${Math.round(d.confidence * 100)}%`,
                              )
                              .join(", ")}${fr.detections.length > 3 ? ` +${fr.detections.length - 3} more` : ""}]`
                          : ""}
                      </span>
                      <span className="text-teal-300">
                        {fr.boom_coverage_pct !== null
                          ? `${fr.boom_coverage_pct}% CV ESTIMATE`
                          : "DETECTION UNAVAILABLE"}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}
        </section>
      </div>

      {/* #2 Before & After Cleanup Video Comparison */}
      <section className="space-y-4 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-amber-400/45 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-amber-200">
                BEFORE vs AFTER VIDEO COMPARISON
              </span>
              <h3 className="text-sm font-semibold text-slate-100">
                Cleanup Video Comparison (Strict Source, Date &amp; Non-Claim Safeguards)
              </h3>
            </div>
            <p className="mt-1 text-slate-400">
              Select two analyzed recorded clips from history to compare observed frame detections and 2D ROI coverage side-by-side. No weights or unverified pollution reduction % are ever invented.
            </p>
          </div>
        </div>

        {history.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-4 text-center text-slate-400">
            Analyze at least two MP4 clips (or tag one as Before Cleanup and one as After Cleanup) to enable side-by-side comparison.
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="space-y-1">
                <span className="font-mono text-[10px] uppercase text-amber-300">
                  Before Cleanup Clip
                </span>
                <select
                  value={beforeVideoId}
                  onChange={(e) => setBeforeVideoId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                >
                  {history.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.id} — {item.filename} ({item.clip_role}) · {item.total_detections} det
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="font-mono text-[10px] uppercase text-teal-300">
                  After Cleanup Clip
                </span>
                <select
                  value={afterVideoId}
                  onChange={(e) => setAfterVideoId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                >
                  {history.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.id} — {item.filename} ({item.clip_role}) · {item.total_detections} det
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {beforeClip && afterClip && (
              <>
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {[
                    { title: "BEFORE CLEANUP CLIP", tone: "amber", clip: beforeClip },
                    { title: "AFTER CLEANUP CLIP", tone: "teal", clip: afterClip },
                  ].map(({ title, tone, clip }) => {
                    const meta = formatClipSourceAndDate(clip);
                    const playUrl = resolveVisionMediaUrl(clip.video_url);
                    return (
                      <article
                        key={`${title}-${clip.id}`}
                        className="space-y-2.5 rounded-xl border border-slate-800 bg-[#0B1120] p-3.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold ${
                              tone === "amber"
                                ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
                                : "border-teal-400/45 bg-teal-500/15 text-teal-200"
                            }`}
                          >
                            {title}
                          </span>
                          <span className="font-mono text-[10px] text-slate-400">
                            {clip.id} · Boom {clip.boom_id ?? "Unassigned"}
                          </span>
                        </div>
                        <p className="font-medium text-slate-100">{clip.filename}</p>
                        <div className="space-y-0.5 font-mono text-[10px] text-slate-400">
                          <p>Source: {meta.sourceText}</p>
                          <p>Date: {meta.dateText}</p>
                        </div>
                        {playUrl && (
                          <video
                            key={`${title}-${clip.id}`}
                            controls
                            preload="metadata"
                            src={playUrl}
                            className="aspect-video w-full rounded-lg bg-black"
                          />
                        )}
                        <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
                          <div className="rounded border border-slate-800 bg-slate-950/70 p-2">
                            <span className="text-slate-400">Detections</span>
                            <p className="text-sm font-semibold text-slate-100">
                              {clip.total_detections}
                            </p>
                          </div>
                          <div className="rounded border border-slate-800 bg-slate-950/70 p-2">
                            <span className="text-slate-400">Avg ROI (CV)</span>
                            <p className="text-sm font-semibold text-cyan-300">
                              {clip.avg_boom_coverage_pct !== null
                                ? `${clip.avg_boom_coverage_pct}%`
                                : "N/A"}
                            </p>
                          </div>
                          <div className="rounded border border-slate-800 bg-slate-950/70 p-2">
                            <span className="text-slate-400">CPU Time</span>
                            <p className="text-sm font-semibold text-slate-200">
                              {clip.processing_duration_seconds !== null
                                ? `${clip.processing_duration_seconds.toFixed(2)}s`
                                : "—"}
                            </p>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>

                {/* Truthfulness & Comparable Measurement Guardrail */}
                <div className="rounded-xl border border-amber-400/35 bg-amber-950/20 px-4 py-3 text-[11px] text-amber-100">
                  {beforeClip.id === afterClip.id ? (
                    <p>
                      <strong className="font-mono uppercase">Single Clip Selected:</strong> Select two distinct clips (Before vs After) to compare observed counts and ROI coverage.
                    </p>
                  ) : (
                    <div className="space-y-1">
                      <p className="font-mono font-semibold text-amber-200">
                        Observed Clip Difference (Visual CV Only — Not Verified Tonnage Reduction):{" "}
                        Detections {beforeClip.total_detections} → {afterClip.total_detections}
                        {beforeClip.avg_boom_coverage_pct !== null &&
                        afterClip.avg_boom_coverage_pct !== null
                          ? ` · Avg ROI CV ESTIMATE ${beforeClip.avg_boom_coverage_pct}% → ${afterClip.avg_boom_coverage_pct}%`
                          : ""}
                      </p>
                      <p className="text-amber-100/85">
                        Truthfulness notice: Observed detection counts and 2D pixel coverage depend on camera angle, distance, water turbidity, and sample rate. Confirmed pollution reduction requires identical calibrated site geometry and weighbridge EPR mass logs.
                      </p>
                    </div>
                  )}
                </div>
              </>
            )}
          </>
        )}
      </section>
    </div>
  );
}
