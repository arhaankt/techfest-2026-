/* eslint-disable @next/next/no-img-element */
"use client";

import { useState, type FormEvent } from "react";
import type { CameraFeed, CityId } from "@/services/api/commandCentre";
import {
  resolveVisionMediaUrl,
  type CameraProbeResponse,
  type CameraView,
  type RealtimeCameraState,
  type VisionSystemStatus,
} from "@/services/api/vision";
import { CameraIcon } from "@/components/ui/Icons";

interface CctvPanelGridProps {
  city: CityId;
  cameras: CameraFeed[];
  backendCameras: CameraView[];
  visionStatus?: VisionSystemStatus | null;
  selectedBoomId: string | null;
  onSelectBoom: (boomId: string) => void;
  expanded?: boolean;
  onOpenVisionWorkspace?: () => void;
  onSaveRtspUrl?: (cameraId: string, rtspUrl: string) => Promise<CameraView>;
  onProbeCamera?: (cameraId: string) => Promise<CameraProbeResponse>;
  onAnalyzeCameraFrame?: (cameraId: string) => Promise<unknown>;
  onConnectCamera?: (cameraId: string, startAnalysis?: boolean) => Promise<CameraView>;
  onDisconnectCamera?: (cameraId: string) => Promise<CameraView>;
  onToggleAnalysis?: (cameraId: string, action: "start" | "stop") => Promise<CameraView>;
  onAddCamera?: (payload: {
    id: string;
    label: string;
    sector: string;
    city: CityId;
    boom_id?: string | null;
    rtsp_url?: string;
    inference_fps?: number;
    inference_width?: number;
    is_test_stream?: boolean;
  }) => Promise<CameraView>;
  onUpdateCamera?: (
    cameraId: string,
    payload: {
      rtsp_url?: string;
      label?: string;
      sector?: string;
      boom_id?: string | null;
      inference_fps?: number;
      inference_width?: number;
      roi_box_normalized?: number[];
      roi_calibration_factor?: number;
      alert_coverage_threshold_pct?: number;
      waste_alert_enabled?: boolean;
      is_test_stream?: boolean;
    },
  ) => Promise<CameraView>;
  onDeleteCamera?: (cameraId: string) => Promise<void>;
}

const STATE_STYLES: Record<
  RealtimeCameraState,
  { dot: string; classes: string }
> = {
  CONNECTED: {
    dot: "bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.7)]",
    classes: "border-teal-400/40 bg-teal-950/60 text-teal-200",
  },
  CONNECTING: {
    dot: "bg-cyan-400 animate-ping",
    classes: "border-cyan-400/40 bg-cyan-950/60 text-cyan-200",
  },
  RECONNECTING: {
    dot: "bg-amber-400 animate-pulse",
    classes: "border-amber-400/40 bg-amber-950/60 text-amber-200",
  },
  DISCONNECTED: {
    dot: "bg-rose-400",
    classes: "border-rose-400/40 bg-rose-950/55 text-rose-200",
  },
  ERROR: {
    dot: "bg-rose-500",
    classes: "border-rose-500/50 bg-rose-950/70 text-rose-100",
  },
  "NOT CONFIGURED": {
    dot: "bg-slate-400",
    classes: "border-slate-600/50 bg-slate-900/90 text-slate-300",
  },
};

export function CctvPanelGrid({
  city,
  cameras,
  backendCameras,
  visionStatus = null,
  selectedBoomId,
  onSelectBoom,
  expanded = false,
  onOpenVisionWorkspace,
  onSaveRtspUrl,
  onProbeCamera,
  onAnalyzeCameraFrame,
  onConnectCamera,
  onDisconnectCamera,
  onToggleAnalysis,
  onAddCamera,
  onUpdateCamera,
  onDeleteCamera,
}: CctvPanelGridProps) {
  const [filter, setFilter] = useState<"ALL" | RealtimeCameraState>("ALL");
  const [editingCameraId, setEditingCameraId] = useState<string | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [busyCameraId, setBusyCameraId] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<{
    cameraId: string;
    text: string;
    isError: boolean;
  } | null>(null);

  // Add Camera state
  const [newId, setNewId] = useState("");
  const [newLabel, setNewLabel] = useState("");
  const [newSector, setNewSector] = useState("");
  const [newBoomId, setNewBoomId] = useState(city === "mumbai" ? "M01" : "J01");
  const [newRtspUrl, setNewRtspUrl] = useState("");
  const [newFps, setNewFps] = useState("1.0");
  const [newWidth, setNewWidth] = useState("640");
  const [newTestStream, setNewTestStream] = useState(false);

  // Edit Camera & ROI state
  const [editLabel, setEditLabel] = useState("");
  const [editSector, setEditSector] = useState("");
  const [editBoomId, setEditBoomId] = useState("");
  const [editRtspUrl, setEditRtspUrl] = useState("");
  const [editFps, setEditFps] = useState("1.0");
  const [editWidth, setEditWidth] = useState("640");
  const [editRoiX1, setEditRoiX1] = useState("0.15");
  const [editRoiY1, setEditRoiY1] = useState("0.35");
  const [editRoiX2, setEditRoiX2] = useState("0.85");
  const [editRoiY2, setEditRoiY2] = useState("0.85");
  const [editCalFactor, setEditCalFactor] = useState("1.0");
  const [editThreshold, setEditThreshold] = useState("80");
  const [editWasteAlert, setEditWasteAlert] = useState(true);
  const [editTestStream, setEditTestStream] = useState(false);

  // Merge backend cameras + simulated fallback metadata
  const simById = new Map(cameras.map((c) => [c.id, c]));
  const backendById = new Map(backendCameras.map((c) => [c.id, c]));
  const mergedIds = Array.from(
    new Set([
      ...backendCameras.map((c) => c.id),
      ...(backendCameras.length === 0 ? cameras.map((c) => c.id) : []),
    ]),
  );

  const mergedCameras = mergedIds.map((id) => {
    const realCam = backendById.get(id);
    const simCam = simById.get(id);
    const realtimeState: RealtimeCameraState =
      realCam?.realtime_state ?? "NOT CONFIGURED";
    return {
      id,
      label: realCam?.label ?? simCam?.label ?? id,
      sector: realCam?.sector ?? simCam?.sector ?? "Unassigned Sector",
      boomId: realCam?.boom_id ?? simCam?.boom_id ?? "",
      realCam,
      isSimSlot: Boolean(simCam),
      realtimeState,
    };
  });

  const visibleCameras = mergedCameras.filter((item) =>
    filter === "ALL" ? true : item.realtimeState === filter,
  );

  const openEditor = (item: (typeof mergedCameras)[number]) => {
    if (editingCameraId === item.id) {
      setEditingCameraId(null);
      return;
    }
    const c = item.realCam;
    const roi = c?.roi_box_normalized ?? [0.15, 0.35, 0.85, 0.85];
    setEditingCameraId(item.id);
    setEditLabel(c?.label ?? item.label);
    setEditSector(c?.sector ?? item.sector);
    setEditBoomId(c?.boom_id ?? item.boomId ?? "");
    setEditRtspUrl("");
    setEditFps(String(c?.inference_fps ?? 1.0));
    setEditWidth(String(c?.inference_width ?? 640));
    setEditRoiX1(String(roi[0]));
    setEditRoiY1(String(roi[1]));
    setEditRoiX2(String(roi[2]));
    setEditRoiY2(String(roi[3]));
    setEditCalFactor(String(c?.roi_calibration_factor ?? 1.0));
    setEditThreshold(String(c?.alert_coverage_threshold_pct ?? 80));
    setEditWasteAlert(c?.waste_alert_enabled ?? true);
    setEditTestStream(c?.is_test_stream ?? false);
  };

  const runAction = async (
    cameraId: string,
    fn: () => Promise<string>,
  ) => {
    setBusyCameraId(cameraId);
    setActionMessage(null);
    try {
      const msg = await fn();
      setActionMessage({ cameraId, text: msg, isError: false });
    } catch (err) {
      setActionMessage({
        cameraId,
        text: err instanceof Error ? err.message : "Camera operation failed.",
        isError: true,
      });
    } finally {
      setBusyCameraId(null);
    }
  };

  const handleCreateCamera = async (e: FormEvent) => {
    e.preventDefault();
    if (!onAddCamera) return;
    const idClean = newId.trim().toUpperCase();
    await runAction(idClean, async () => {
      await onAddCamera({
        id: idClean,
        label: newLabel.trim(),
        sector: newSector.trim(),
        city,
        boom_id: newBoomId.trim() || null,
        rtsp_url: newRtspUrl.trim() || undefined,
        inference_fps: Number(newFps) || 1.0,
        inference_width: Number(newWidth) || 640,
        is_test_stream: newTestStream,
      });
      setShowAddForm(false);
      setNewId("");
      setNewLabel("");
      setNewSector("");
      setNewRtspUrl("");
      return `Camera ${idClean} added (DISCONNECTED until live frames verified).`;
    });
  };

  const handleSaveEdit = async (cameraId: string) => {
    const roi = [
      Number(editRoiX1),
      Number(editRoiY1),
      Number(editRoiX2),
      Number(editRoiY2),
    ];
    await runAction(cameraId, async () => {
      if (onUpdateCamera) {
        await onUpdateCamera(cameraId, {
          label: editLabel.trim(),
          sector: editSector.trim(),
          boom_id: editBoomId.trim() || null,
          ...(editRtspUrl.trim() ? { rtsp_url: editRtspUrl.trim() } : {}),
          inference_fps: Number(editFps) || 1.0,
          inference_width: Number(editWidth) || 640,
          roi_box_normalized: roi,
          roi_calibration_factor: Number(editCalFactor) || 1.0,
          alert_coverage_threshold_pct: Number(editThreshold) || 80.0,
          waste_alert_enabled: editWasteAlert,
          is_test_stream: editTestStream,
        });
      } else if (onSaveRtspUrl && editRtspUrl.trim()) {
        await onSaveRtspUrl(cameraId, editRtspUrl.trim());
      }
      setEditingCameraId(null);
      setEditRtspUrl("");
      return "Camera settings and ROI calibration saved cleanly.";
    });
  };

  const hw = visionStatus?.hardware ?? null;

  return (
    <section
      aria-label="CCTV monitoring and real-time RTSP vision streams"
      className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
    >
      {/* Top Header */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CameraIcon className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Real-Time CCTV & RTSP Vision Monitoring
            </h2>
            <span
              className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
                visionStatus?.detection_label === "READY"
                  ? "border-teal-400/40 bg-teal-500/15 text-teal-200"
                  : "border-amber-400/40 bg-amber-500/15 text-amber-200"
              }`}
            >
              YOLO: {visionStatus?.detection_label ?? "DETECTION UNAVAILABLE"}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            All RTSP connections run strictly inside the backend OpenCV/FFmpeg worker.
            Cameras stay DISCONNECTED / NOT CONFIGURED until real incoming frames are verified.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex flex-wrap rounded-xl border border-slate-800 bg-[#0B1120] p-1 text-xs">
            {(
              [
                "ALL",
                "CONNECTED",
                "RECONNECTING",
                "DISCONNECTED",
                "ERROR",
                "NOT CONFIGURED",
              ] as const
            ).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setFilter(tab)}
                className={`rounded-lg px-2 py-1 text-[11px] font-medium transition ${
                  filter === tab
                    ? "bg-cyan-500/20 text-cyan-200"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {tab === "ALL" ? `All (${mergedCameras.length})` : tab}
              </button>
            ))}
          </div>

          {expanded && onAddCamera && (
            <button
              type="button"
              onClick={() => setShowAddForm((v) => !v)}
              className="rounded-xl border border-teal-400/40 bg-teal-500/15 px-3 py-1.5 text-xs font-semibold text-teal-200 hover:bg-teal-500/25"
            >
              {showAddForm ? "Close Form" : "+ Add Camera"}
            </button>
          )}

          {!expanded && onOpenVisionWorkspace && (
            <button
              type="button"
              onClick={onOpenVisionWorkspace}
              className="rounded-xl border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25"
            >
              Configure RTSP / Live Streams →
            </button>
          )}
        </div>
      </div>

      {/* Hardware Capabilities & Performance Limits Strip */}
      {expanded && hw && (
        <div className="mb-4 rounded-xl border border-slate-800 bg-[#0B1120]/90 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
            <div className="flex flex-wrap items-center gap-3 text-slate-300">
              <span>CPU: {hw.cpu_cores} cores</span>
              <span>
                RAM: {hw.ram_total_mb ? `${Math.round(hw.ram_total_mb / 1024)} GB` : "Unknown"}
              </span>
              <span>
                Compute:{" "}
                {hw.cuda_available
                  ? `CUDA (${hw.gpu_name ?? `${hw.cuda_device_count} GPU`})`
                  : "CPU Inference"}
              </span>
              <span className="text-cyan-300">
                Active Streams: {hw.active_stream_count} / {hw.max_configured_streams}
              </span>
            </div>
            <span className="text-[10px] text-slate-500">
              OpenCV {hw.opencv_version ?? "N/A"} · ByteTrack{" "}
              {visionStatus?.bytetrack_supported ? "Supported" : "Unavailable"}
            </span>
          </div>
          <p className="mt-1 text-[10px] text-slate-500">{hw.benchmark_note}</p>
        </div>
      )}

      {/* Add Camera Form */}
      {expanded && showAddForm && onAddCamera && (
        <form
          onSubmit={handleCreateCamera}
          className="mb-4 space-y-3 rounded-xl border border-teal-500/35 bg-[#0B1120] p-4 text-xs"
        >
          <p className="font-semibold text-teal-200">
            Register New IP / RTSP Camera ({city.toUpperCase()})
          </p>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            <input
              required
              value={newId}
              onChange={(e) => setNewId(e.target.value)}
              placeholder="Camera ID (e.g. CAM-M05) *"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
            <input
              required
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
              placeholder="Camera Name *"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-slate-100"
            />
            <input
              required
              value={newSector}
              onChange={(e) => setNewSector(e.target.value)}
              placeholder="Location / Sector *"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-slate-100"
            />
            <input
              value={newBoomId}
              onChange={(e) => setNewBoomId(e.target.value)}
              placeholder="Boom ID (e.g. M01)"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
            <input
              value={newRtspUrl}
              onChange={(e) => setNewRtspUrl(e.target.value)}
              placeholder="rtsp://user:pass@ip:554/stream (stored backend-only)"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100 md:col-span-2"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
              Inference FPS:
              <input
                type="number"
                step="0.2"
                min="0.2"
                max="5"
                value={newFps}
                onChange={(e) => setNewFps(e.target.value)}
                className="w-20 rounded border border-slate-700 bg-[#0F172A] px-2 py-1 font-mono"
              />
            </label>
            <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
              Max Width:
              <input
                type="number"
                step="64"
                min="320"
                max="1920"
                value={newWidth}
                onChange={(e) => setNewWidth(e.target.value)}
                className="w-20 rounded border border-slate-700 bg-[#0F172A] px-2 py-1 font-mono"
              />
            </label>
            <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
              <input
                type="checkbox"
                checked={newTestStream}
                onChange={(e) => setNewTestStream(e.target.checked)}
              />
              Mark as TEST STREAM (not field hardware)
            </label>
            <button
              type="submit"
              className="rounded-lg border border-teal-400/50 bg-teal-500/20 px-4 py-1.5 font-semibold text-teal-100"
            >
              Save Camera
            </button>
          </div>
        </form>
      )}

      {/* Camera Cards Grid */}
      {visibleCameras.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-8 text-center text-xs text-slate-400">
          No {city} cameras currently have status &ldquo;{filter}&rdquo;.
        </div>
      ) : (
        <div className={`grid gap-4 ${expanded ? "md:grid-cols-2" : "sm:grid-cols-2"}`}>
          {visibleCameras.map((item) => {
            const { id, label, sector, boomId, realCam, realtimeState } = item;
            const style = STATE_STYLES[realtimeState] ?? STATE_STYLES["NOT CONFIGURED"];
            const isSelected = boomId ? selectedBoomId === boomId : false;
            const latestAnalysis = realCam?.latest_analysis ?? null;
            const isEditing = editingCameraId === id;
            const isBusy = busyCameraId === id;
            const liveUrl =
              realtimeState === "CONNECTED" && realCam?.live_stream_url
                ? resolveVisionMediaUrl(realCam.live_stream_url)
                : null;

            return (
              <article
                key={id}
                onClick={() => boomId && onSelectBoom(boomId)}
                className={`overflow-hidden rounded-xl border bg-[#0B1120] transition ${
                  isSelected
                    ? "border-cyan-400/60 ring-1 ring-cyan-400/30"
                    : "border-slate-800 hover:border-cyan-400/35"
                }`}
              >
                {/* Live Video Frame vs Honest Offline/Unconfigured Canvas */}
                <div className="relative aspect-[16/9] w-full overflow-hidden bg-[#060D1A]">
                  {liveUrl ? (
                    <img
                      src={liveUrl}
                      alt={`${label} backend RTSP stream`}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 p-4 text-center">
                      <span className="font-mono text-xs font-semibold text-slate-300">
                        {realtimeState === "NOT CONFIGURED"
                          ? "NO RTSP STREAM CONFIGURED"
                          : realtimeState === "CONNECTING"
                            ? "CONNECTING TO BACKEND RTSP..."
                            : realtimeState === "RECONNECTING"
                              ? `RECONNECTING (Attempt #${realCam?.reconnect_attempts ?? 1})...`
                              : "NO LIVE VIDEO FRAMES"}
                      </span>
                      <span className="max-w-xs text-[11px] text-slate-500">
                        {realCam?.last_error ??
                          (item.isSimSlot
                            ? "Stage 2 sector slot awaiting real IP camera RTSP URI."
                            : "Configure and connect a verified RTSP stream.")}
                      </span>
                    </div>
                  )}

                  {/* Top Truth Labels */}
                  <div className="absolute inset-x-2.5 top-2.5 flex flex-wrap items-start justify-between gap-2">
                    <span
                      className={`rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                        realCam?.feed_label === "LIVE CAMERA"
                          ? "border-teal-400/50 bg-[#060D1A]/90 text-teal-200"
                          : realCam?.feed_label === "TEST STREAM"
                            ? "border-amber-400/50 bg-[#060D1A]/90 text-amber-200"
                            : "border-slate-700/80 bg-[#060D1A]/90 text-slate-300"
                      }`}
                    >
                      {id} · {realCam?.feed_label ?? "DISCONNECTED"}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${style.classes}`}
                    >
                      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                      {realtimeState}
                    </span>
                  </div>

                  {/* Bottom Telemetry Overlay */}
                  <div className="absolute inset-x-2.5 bottom-2.5 flex items-center justify-between gap-2 rounded-lg border border-slate-800/90 bg-[#0B1120]/90 px-2.5 py-1 font-mono text-[10px] text-slate-300">
                    <span className="truncate">
                      {realCam?.rtsp_url_masked
                        ? `RTSP: ${realCam.rtsp_url_masked}`
                        : "RTSP: Not Configured"}
                    </span>
                    <span className="shrink-0 text-teal-300">
                      {boomId ? `Boom ${boomId}` : "No Boom"}
                    </span>
                  </div>
                </div>

                {/* Metadata & Real-Time Detections */}
                <div className="space-y-2 border-t border-slate-800/80 p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-100">{label}</p>
                      <p className="truncate text-[11px] text-slate-400">{sector}</p>
                    </div>
                    <span
                      className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[10px] ${
                        realCam?.detection_label === "READY"
                          ? "border-teal-400/35 bg-teal-500/10 text-teal-200"
                          : "border-amber-400/35 bg-amber-500/10 text-amber-200"
                      }`}
                    >
                      {realCam?.detection_label ?? "DETECTION UNAVAILABLE"}
                    </span>
                  </div>

                  {/* Frame Timestamp + FPS + ROI Coverage (CV ESTIMATE) */}
                  <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-slate-800 bg-[#0F172A]/85 px-2.5 py-2 font-mono text-[10px] text-slate-300">
                    <span>
                      Last Frame:{" "}
                      {realCam?.last_frame_at
                        ? new Date(realCam.last_frame_at).toLocaleTimeString()
                        : "None"}
                    </span>
                    <span>
                      Stream FPS:{" "}
                      {realCam?.measured_stream_fps !== null &&
                      realCam?.measured_stream_fps !== undefined
                        ? `${realCam.measured_stream_fps} fps`
                        : "—"}
                    </span>
                    <span>
                      Detections: {latestAnalysis ? latestAnalysis.detection_count : 0}
                    </span>
                    <span className="text-cyan-300">
                      CV Fill:{" "}
                      {latestAnalysis?.boom_fill_estimate.estimated_surface_coverage_pct !==
                        null &&
                      latestAnalysis?.boom_fill_estimate.estimated_surface_coverage_pct !==
                        undefined
                        ? `${latestAnalysis.boom_fill_estimate.estimated_surface_coverage_pct}% (CV ESTIMATE)`
                        : "Awaiting Weights"}
                    </span>
                  </div>

                  {/* Tracked Objects Strip */}
                  {latestAnalysis && (
                    <div className="rounded-lg border border-slate-800/80 bg-[#0F172A]/60 px-2.5 py-1.5 font-mono text-[10px]">
                      {latestAnalysis.detections.length > 0 ? (
                        <p className="text-teal-300">
                          Tracked:{" "}
                          {latestAnalysis.detections
                            .slice(0, 4)
                            .map(
                              (d) =>
                                `${d.track_id !== null ? `#${d.track_id} ` : ""}${d.label} (${Math.round(d.confidence * 100)}%)`,
                            )
                            .join(", ")}
                        </p>
                      ) : (
                        <p className="text-slate-400">
                          {latestAnalysis.weights_available
                            ? `No supported waste objects detected at ${new Date(latestAnalysis.timestamp).toLocaleTimeString()}.`
                            : "OpenCV frame decoded cleanly; YOLO weights not installed (DETECTION UNAVAILABLE)."}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Full Stage 10 Operator Controls */}
                  {expanded && (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="space-y-2 border-t border-slate-800/80 pt-2.5"
                    >
                      <div className="flex flex-wrap items-center gap-1.5">
                        {onConnectCamera && realCam?.rtsp_configured && !realCam?.stream_active && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                const res = await onConnectCamera(id, true);
                                return `Connecting ${res.id} (${res.realtime_state})...`;
                              })
                            }
                            className="rounded-lg border border-teal-400/45 bg-teal-500/20 px-2.5 py-1 text-[11px] font-semibold text-teal-100 disabled:opacity-45"
                          >
                            {realtimeState === "ERROR" || realtimeState === "DISCONNECTED"
                              ? "Connect / Reconnect"
                              : "Connect Live"}
                          </button>
                        )}

                        {onDisconnectCamera && realCam?.stream_active && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                await onDisconnectCamera(id);
                                return "Stream disconnected cleanly and VideoCapture released.";
                              })
                            }
                            className="rounded-lg border border-rose-400/45 bg-rose-500/15 px-2.5 py-1 text-[11px] font-semibold text-rose-100 disabled:opacity-45"
                          >
                            Disconnect
                          </button>
                        )}

                        {onToggleAnalysis && realCam?.stream_active && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                const next = realCam.analysis_active ? "stop" : "start";
                                await onToggleAnalysis(id, next);
                                return next === "start"
                                  ? "Live YOLO/ByteTrack loop started."
                                  : "YOLO analysis paused (live video continues).";
                              })
                            }
                            className="rounded-lg border border-indigo-400/40 bg-indigo-500/15 px-2.5 py-1 text-[11px] font-semibold text-indigo-100 disabled:opacity-45"
                          >
                            {realCam.analysis_active ? "Stop Analysis" : "Start Analysis"}
                          </button>
                        )}

                        {onProbeCamera && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                const res = await onProbeCamera(id);
                                if (res.status !== "Connected") {
                                  throw new Error(`${res.realtime_state}: ${res.detail}`);
                                }
                                return `${res.realtime_state}: ${res.detail}`;
                              })
                            }
                            className="rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200 disabled:opacity-45"
                          >
                            Test Connection
                          </button>
                        )}

                        {onAnalyzeCameraFrame && realtimeState === "CONNECTED" && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                await onAnalyzeCameraFrame(id);
                                return "Saved snapshot analysis from RTSP stream.";
                              })
                            }
                            className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-1 text-[11px] font-medium text-slate-200"
                          >
                            Grab Frame
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => openEditor(item)}
                          className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-cyan-400/40"
                        >
                          {isEditing ? "Cancel Edit" : "Edit / ROI"}
                        </button>

                        {onDeleteCamera && !item.isSimSlot && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void runAction(id, async () => {
                                await onDeleteCamera(id);
                                return `Removed camera ${id}.`;
                              })
                            }
                            className="rounded-lg border border-rose-500/35 bg-rose-950/35 px-2.5 py-1 text-[11px] font-medium text-rose-200"
                          >
                            Remove
                          </button>
                        )}
                      </div>

                      {/* Edit Camera & Calibrate Virtual Boom ROI */}
                      {isEditing && (
                        <div className="space-y-2 rounded-lg border border-slate-700 bg-[#0F172A] p-3 text-[11px]">
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                            <input
                              value={editLabel}
                              onChange={(e) => setEditLabel(e.target.value)}
                              placeholder="Camera Name"
                              className="rounded border border-slate-700 bg-[#0B1120] px-2 py-1 text-slate-100"
                            />
                            <input
                              value={editSector}
                              onChange={(e) => setEditSector(e.target.value)}
                              placeholder="Sector"
                              className="rounded border border-slate-700 bg-[#0B1120] px-2 py-1 text-slate-100"
                            />
                            <input
                              value={editBoomId}
                              onChange={(e) => setEditBoomId(e.target.value)}
                              placeholder="Boom ID"
                              className="rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
                            />
                          </div>
                          <input
                            value={editRtspUrl}
                            onChange={(e) => setEditRtspUrl(e.target.value)}
                            placeholder="New RTSP URL (leave blank to keep existing stored URI)"
                            className="w-full rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-slate-100"
                          />
                          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                            <label className="text-[10px] text-slate-400">
                              ROI x1
                              <input
                                type="number"
                                step="0.05"
                                min="0"
                                max="0.95"
                                value={editRoiX1}
                                onChange={(e) => setEditRoiX1(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              ROI y1
                              <input
                                type="number"
                                step="0.05"
                                min="0"
                                max="0.95"
                                value={editRoiY1}
                                onChange={(e) => setEditRoiY1(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              ROI x2
                              <input
                                type="number"
                                step="0.05"
                                min="0.05"
                                max="1"
                                value={editRoiX2}
                                onChange={(e) => setEditRoiX2(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              ROI y2
                              <input
                                type="number"
                                step="0.05"
                                min="0.05"
                                max="1"
                                value={editRoiY2}
                                onChange={(e) => setEditRoiY2(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                          </div>
                          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                            <label className="text-[10px] text-slate-400">
                              Inference FPS
                              <input
                                type="number"
                                step="0.2"
                                min="0.2"
                                max="5"
                                value={editFps}
                                onChange={(e) => setEditFps(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              Max Width (px)
                              <input
                                type="number"
                                step="64"
                                min="320"
                                max="1920"
                                value={editWidth}
                                onChange={(e) => setEditWidth(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              Cal. Factor
                              <input
                                type="number"
                                step="0.05"
                                min="0.1"
                                max="3"
                                value={editCalFactor}
                                onChange={(e) => setEditCalFactor(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                            <label className="text-[10px] text-slate-400">
                              Alert Fill %
                              <input
                                type="number"
                                step="5"
                                min="10"
                                max="100"
                                value={editThreshold}
                                onChange={(e) => setEditThreshold(e.target.value)}
                                className="mt-0.5 w-full rounded border border-slate-700 bg-[#0B1120] px-1.5 py-1 font-mono text-slate-100"
                              />
                            </label>
                          </div>
                          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                            <div className="flex flex-wrap gap-3 text-[10px] text-slate-300">
                              <label className="flex items-center gap-1">
                                <input
                                  type="checkbox"
                                  checked={editWasteAlert}
                                  onChange={(e) => setEditWasteAlert(e.target.checked)}
                                />
                                Alert on YOLO Detections
                              </label>
                              <label className="flex items-center gap-1">
                                <input
                                  type="checkbox"
                                  checked={editTestStream}
                                  onChange={(e) => setEditTestStream(e.target.checked)}
                                />
                                Test Stream Label
                              </label>
                            </div>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleSaveEdit(id)}
                              className="rounded border border-teal-400/50 bg-teal-500/20 px-3 py-1 font-semibold text-teal-100"
                            >
                              Save Settings
                            </button>
                          </div>
                        </div>
                      )}

                      {actionMessage?.cameraId === id && (
                        <p
                          className={`text-[11px] ${
                            actionMessage.isError ? "text-amber-300" : "text-teal-300"
                          }`}
                        >
                          {actionMessage.text}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
