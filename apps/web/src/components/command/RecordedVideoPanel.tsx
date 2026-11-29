/* eslint-disable @next/next/no-img-element */
"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { BoomLocation, CityId } from "@/services/api/commandCentre";
import {
  analyzeRecordedVideo,
  fetchRecordedVideos,
  getRecordedVideoReportUrl,
  resolveVisionMediaUrl,
  type RecordedVideoAnalysisResponse,
} from "@/services/api/vision";

interface RecordedVideoPanelProps {
  city: CityId;
  booms: BoomLocation[];
}

export function RecordedVideoPanel({ city, booms }: RecordedVideoPanelProps) {
  const [history, setHistory] = useState<RecordedVideoAnalysisResponse[]>([]);
  const [selected, setSelected] = useState<RecordedVideoAnalysisResponse | null>(null);
  const [activeFrameIdx, setActiveFrameIdx] = useState(0);

  const [file, setFile] = useState<File | null>(null);
  const [boomId, setBoomId] = useState(booms[0]?.id ?? "");
  const [sampleFps, setSampleFps] = useState("1.0");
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
      });
      setSelected(res);
      setActiveFrameIdx(0);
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
              Enable ByteTrack Multi-Frame Tracking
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
              {history.map((item) => (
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
                  <div className="flex items-center justify-between gap-2 font-mono text-[10px]">
                    <span className="font-semibold text-cyan-200">{item.id}</span>
                    <span className="text-slate-400">{item.duration_seconds}s · {item.frames_processed} frames</span>
                  </div>
                  <p className="mt-1 truncate font-medium text-slate-100">{item.filename}</p>
                  <p className="mt-1 font-mono text-[10px] text-slate-400">
                    Detections: {item.total_detections} · Tracks: {item.unique_track_ids.length} ·{" "}
                    {item.detection_label}
                  </p>
                </button>
              ))}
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
                    <span className="font-mono font-bold text-slate-100">{selected.filename}</span>
                    <span className="rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 font-mono text-[10px] text-amber-200">
                      YOLO: {selected.detection_label}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-400">
                    Duration: {selected.duration_seconds}s @ {selected.video_fps} fps · Sampled{" "}
                    {selected.frames_processed} frames ({selected.sample_fps} fps) · Tracker:{" "}
                    {selected.tracker_mode}
                  </p>
                </div>

                <div className="flex gap-2">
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
                    <span>Sampled Frame Preview</span>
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

              {/* Summary Strip */}
              <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Total Detections</p>
                  <p className="font-mono text-base font-semibold text-slate-100">
                    {selected.total_detections}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#0B1120] p-2.5">
                  <p className="text-[10px] text-slate-400">Unique ByteTrack IDs</p>
                  <p className="font-mono text-base font-semibold text-cyan-300">
                    {selected.unique_track_ids.length}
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

              {/* Sampled Frame Detection Timeline */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-3">
                <div className="flex items-center justify-between">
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
                              .join(", ")}]`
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
    </div>
  );
}
