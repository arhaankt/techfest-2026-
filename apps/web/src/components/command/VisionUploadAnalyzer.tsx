/* eslint-disable @next/next/no-img-element */
"use client";

import { useState, type FormEvent } from "react";
import type { BoomLocation } from "@/services/api/commandCentre";
import {
  resolveVisionMediaUrl,
  type CameraView,
  type DetectionAnalysisResponse,
  type VisionSystemStatus,
} from "@/services/api/vision";
import { CameraIcon, PulseIcon } from "@/components/ui/Icons";

interface VisionUploadAnalyzerProps {
  visionStatus: VisionSystemStatus | null;
  cameras: CameraView[];
  booms: BoomLocation[];
  latestAnalysis: DetectionAnalysisResponse | null;
  backendAvailable: boolean;
  onAnalyzeUpload: (
    file: File,
    options: { cameraId?: string; boomId?: string; useBytetrack?: boolean },
  ) => Promise<DetectionAnalysisResponse>;
}

export function VisionUploadAnalyzer({
  visionStatus,
  cameras,
  booms,
  latestAnalysis,
  backendAvailable,
  onAnalyzeUpload,
}: VisionUploadAnalyzerProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedBoomId, setSelectedBoomId] = useState<string>(booms[0]?.id ?? "M01");
  const [selectedCameraId, setSelectedCameraId] = useState<string>(cameras[0]?.id ?? "");
  const [useBytetrack, setUseBytetrack] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedFile) {
      setError("Select a PNG, JPEG, or WebP frame image to analyze.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await onAnalyzeUpload(selectedFile, {
        boomId: selectedBoomId || undefined,
        cameraId: selectedCameraId || undefined,
        useBytetrack,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image analysis failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const previewUrl = resolveVisionMediaUrl(latestAnalysis?.annotated_image_url ?? null);

  return (
    <section
      aria-label="AI Vision image upload and detection demonstration"
      className="rounded-2xl border border-cyan-400/20 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/25"
    >
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <PulseIcon className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              AI Vision Upload & Waste Analysis
            </h2>
            <span className="rounded-full border border-teal-400/30 bg-teal-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-teal-200">
              OpenCV + Ultralytics YOLO
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Upload a waterway/boom frame to run backend OpenCV decoding, YOLO object detection (when weights are present), ByteTrack configuration, and 2D ROI boom fill estimation.
          </p>
        </div>

        {visionStatus && (
          <div className="flex flex-wrap gap-2 font-mono text-[11px]">
            <span className="rounded-lg border border-slate-800 bg-[#0B1120] px-2.5 py-1 text-slate-300">
              OpenCV {visionStatus.opencv_version ?? "N/A"}
            </span>
            <span
              className={`rounded-lg border px-2.5 py-1 ${
                visionStatus.weights_available
                  ? "border-teal-400/35 bg-teal-950/40 text-teal-200"
                  : "border-amber-400/35 bg-amber-950/40 text-amber-200"
              }`}
            >
              {visionStatus.weights_available ? "YOLO Weights Loaded" : "Weights Missing"}
            </span>
          </div>
        )}
      </div>

      {/* Honest Weight Setup Instructions Banner */}
      {visionStatus && !visionStatus.weights_available && (
        <div className="mb-4 rounded-xl border border-amber-400/30 bg-amber-950/25 p-3.5 text-xs text-amber-100">
          <p className="font-semibold text-amber-200">
            YOLO Weights Not Loaded — Running OpenCV Ingest & Calibration Mode Only
          </p>
          <p className="mt-1 leading-relaxed text-amber-100/90">
            {visionStatus.setup_instructions} Upload testing remains active without generating fake detections.
          </p>
        </div>
      )}

      {!backendAvailable && (
        <div className="mb-4 rounded-xl border border-rose-500/35 bg-rose-950/30 p-3.5 text-xs text-rose-200">
          FastAPI vision endpoints are unreachable. Start the backend server at{" "}
          <span className="font-mono">http://localhost:8000</span> to run image analysis.
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_1.15fr]">
        {/* Upload Form */}
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4"
        >
          <div>
            <label
              htmlFor="vision-file-input"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Waterway / Boom Image
            </label>
            <input
              id="vision-file-input"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="mt-2 block w-full cursor-pointer rounded-xl border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-200 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/20 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-cyan-200 hover:file:bg-cyan-500/30"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="vision-boom-select"
                className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
              >
                Target Boom
              </label>
              <select
                id="vision-boom-select"
                value={selectedBoomId}
                onChange={(e) => setSelectedBoomId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-100"
              >
                {booms.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.id} — {b.waterway}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="vision-camera-select"
                className="block text-[11px] font-medium uppercase tracking-wider text-slate-400"
              >
                Associate Camera ID
              </label>
              <select
                id="vision-camera-select"
                value={selectedCameraId}
                onChange={(e) => setSelectedCameraId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-100"
              >
                <option value="">Ad-hoc Upload (No Camera)</option>
                {cameras.map((cam) => (
                  <option key={cam.id} value={cam.id}>
                    {cam.id} ({cam.status})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-800 bg-[#0F172A]/80 px-3.5 py-2.5 text-xs">
            <div>
              <p className="font-medium text-slate-200">
                Enable ByteTrack Configuration
              </p>
              <p className="text-[11px] text-slate-400">
                Multi-object tracking (`bytetrack.yaml`) for stream/frame tracking
              </p>
            </div>
            <input
              type="checkbox"
              checked={useBytetrack}
              onChange={(e) => setUseBytetrack(e.target.checked)}
              className="h-4 w-4 accent-cyan-400"
            />
          </label>

          {error && (
            <p className="rounded-xl border border-rose-500/35 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting || !backendAvailable}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 py-2.5 text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/25 disabled:opacity-50"
          >
            <CameraIcon className="h-4 w-4 text-cyan-300" />
            <span>
              {submitting ? "Analyzing with OpenCV / YOLO..." : "Run Backend Vision Analysis"}
            </span>
          </button>
        </form>

        {/* Analysis Output */}
        <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4">
          {!latestAnalysis ? (
            <div className="flex h-full min-h-[220px] flex-col items-center justify-center text-center">
              <p className="text-sm font-medium text-slate-300">
                No analysis executed in this session yet
              </p>
              <p className="mt-1 max-w-sm text-xs text-slate-500">
                Upload an image on the left or probe a configured RTSP camera to inspect real OpenCV dimensions, YOLO bounding boxes, and ROI surface coverage estimates.
              </p>
            </div>
          ) : (
            <div className="space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                <div>
                  <p className="font-mono text-xs font-semibold text-cyan-300">
                    {latestAnalysis.analysis_id} · {latestAnalysis.filename}
                  </p>
                  <p className="font-mono text-[11px] text-slate-400">
                    {latestAnalysis.image_width}×{latestAnalysis.image_height}px · Mode:{" "}
                    {latestAnalysis.tracker_mode}
                  </p>
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  {new Date(latestAnalysis.timestamp).toLocaleTimeString()}
                </span>
              </div>

              {previewUrl && (
                <div className="overflow-hidden rounded-xl border border-slate-800 bg-black/40">
                  <img
                    src={previewUrl}
                    alt={`Annotated vision analysis for ${latestAnalysis.filename}`}
                    className="max-h-56 w-full object-contain"
                  />
                </div>
              )}

              {/* Boom Fill Estimation Infrastructure */}
              <div className="rounded-xl border border-cyan-400/25 bg-[#0F172A] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-cyan-200">
                    Boom Fill Estimation (2D ROI Pixel Area)
                  </span>
                  <span className="font-mono text-sm font-semibold text-teal-300">
                    {latestAnalysis.boom_fill_estimate.estimated_surface_coverage_pct !== null
                      ? `${latestAnalysis.boom_fill_estimate.estimated_surface_coverage_pct}% ROI coverage`
                      : "Awaiting YOLO Weights"}
                  </span>
                </div>
                <p className="mt-1 font-mono text-[11px] text-slate-400">
                  Method: {latestAnalysis.boom_fill_estimate.estimation_method} · ROI{" "}
                  {latestAnalysis.boom_fill_estimate.roi_pixel_area.toLocaleString()} px²
                </p>
                <p className="mt-1.5 text-[11px] text-amber-200/90">
                  {latestAnalysis.boom_fill_estimate.calibration_note}
                </p>
              </div>

              {/* Detections Table */}
              <div>
                <p className="mb-1.5 text-xs font-semibold text-slate-200">
                  Detected Objects ({latestAnalysis.detection_count})
                </p>
                {latestAnalysis.detections.length === 0 ? (
                  <p className="rounded-lg border border-slate-800 bg-[#0F172A]/70 px-3 py-2 text-xs text-slate-400">
                    {latestAnalysis.weights_available
                      ? "0 waste objects detected above the configured confidence threshold."
                      : "0 detections returned (no YOLO weights loaded at YOLO_MODEL_PATH)."}
                  </p>
                ) : (
                  <div className="max-h-40 overflow-y-auto rounded-lg border border-slate-800">
                    <table className="w-full text-left font-mono text-[11px]">
                      <thead className="bg-[#0F172A] text-slate-400">
                        <tr>
                          <th className="px-2.5 py-1.5">Class</th>
                          <th className="px-2.5 py-1.5">Conf</th>
                          <th className="px-2.5 py-1.5">Certainty</th>
                          <th className="px-2.5 py-1.5">Track ID</th>
                          <th className="px-2.5 py-1.5">BBox (xyxy)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800 text-slate-200">
                        {latestAnalysis.detections.map((det, idx) => (
                          <tr key={`${det.label}-${idx}`}>
                            <td className="px-2.5 py-1.5 text-teal-300">{det.label}</td>
                            <td className="px-2.5 py-1.5">{(det.confidence * 100).toFixed(1)}%</td>
                            <td
                              className={`px-2.5 py-1.5 font-semibold ${
                                det.confidence_tier === "uncertain"
                                  ? "text-amber-300"
                                  : "text-emerald-300"
                              }`}
                              title={det.uncertainty_reason ?? undefined}
                            >
                              {det.confidence_tier === "uncertain" ? "UNCERTAIN" : "CONFIRMED"}
                            </td>
                            <td className="px-2.5 py-1.5">{det.track_id ?? "—"}</td>
                            <td className="px-2.5 py-1.5 text-slate-400">
                              [{det.bbox_xyxy.join(", ")}]
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
