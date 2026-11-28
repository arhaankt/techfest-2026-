"use client";

import { useState } from "react";
import type { CameraFeed, CityId } from "@/services/api/commandCentre";
import type {
  CameraConnectionStatus,
  CameraProbeResponse,
  CameraView,
} from "@/services/api/vision";
import { CameraIcon } from "@/components/ui/Icons";

interface CctvPanelGridProps {
  city: CityId;
  cameras: CameraFeed[];
  backendCameras: CameraView[];
  selectedBoomId: string | null;
  onSelectBoom: (boomId: string) => void;
  expanded?: boolean;
  onOpenVisionWorkspace?: () => void;
  onSaveRtspUrl?: (cameraId: string, rtspUrl: string) => Promise<CameraView>;
  onProbeCamera?: (cameraId: string) => Promise<CameraProbeResponse>;
  onAnalyzeCameraFrame?: (cameraId: string) => Promise<unknown>;
}

const CAMERA_CONN_STYLES: Record<
  CameraConnectionStatus,
  { dot: string; classes: string }
> = {
  Connected: {
    dot: "bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.7)]",
    classes: "border-teal-400/35 bg-teal-950/50 text-teal-200",
  },
  Disconnected: {
    dot: "bg-rose-400",
    classes: "border-rose-400/35 bg-rose-950/50 text-rose-200",
  },
  "Not Configured": {
    dot: "bg-slate-400",
    classes: "border-slate-600/50 bg-slate-900/90 text-slate-300",
  },
};

export function CctvPanelGrid({
  city,
  cameras,
  backendCameras,
  selectedBoomId,
  onSelectBoom,
  expanded = false,
  onOpenVisionWorkspace,
  onSaveRtspUrl,
  onProbeCamera,
  onAnalyzeCameraFrame,
}: CctvPanelGridProps) {
  const [filter, setFilter] = useState<"all" | CameraConnectionStatus>("all");
  const [editingCameraId, setEditingCameraId] = useState<string | null>(null);
  const [rtspDraft, setRtspDraft] = useState<string>("");
  const [busyCameraId, setBusyCameraId] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<{
    cameraId: string;
    text: string;
    isError: boolean;
  } | null>(null);

  const backendById = new Map(backendCameras.map((c) => [c.id, c]));

  const mergedCameras = cameras.map((simCam) => {
    const realCam = backendById.get(simCam.id);
    const connStatus: CameraConnectionStatus = realCam?.status ?? "Not Configured";
    return {
      simCam,
      realCam,
      connStatus,
    };
  });

  const visibleCameras = mergedCameras.filter((item) =>
    filter === "all" ? true : item.connStatus === filter,
  );

  const handleSaveRtsp = async (cameraId: string) => {
    if (!onSaveRtspUrl) return;
    setBusyCameraId(cameraId);
    setActionMessage(null);
    try {
      await onSaveRtspUrl(cameraId, rtspDraft);
      setEditingCameraId(null);
      setRtspDraft("");
      setActionMessage({
        cameraId,
        text: "RTSP URL saved to backend SQLite registry. Probe to test connection.",
        isError: false,
      });
    } catch (err) {
      setActionMessage({
        cameraId,
        text: err instanceof Error ? err.message : "Invalid RTSP URL.",
        isError: true,
      });
    } finally {
      setBusyCameraId(null);
    }
  };

  const handleProbe = async (cameraId: string) => {
    if (!onProbeCamera) return;
    setBusyCameraId(cameraId);
    setActionMessage(null);
    try {
      const res = await onProbeCamera(cameraId);
      setActionMessage({
        cameraId,
        text: `${res.status}: ${res.detail}`,
        isError: res.status !== "Connected",
      });
    } catch (err) {
      setActionMessage({
        cameraId,
        text: err instanceof Error ? err.message : "Backend RTSP probe failed.",
        isError: true,
      });
    } finally {
      setBusyCameraId(null);
    }
  };

  const handleAnalyzeFrame = async (cameraId: string) => {
    if (!onAnalyzeCameraFrame) return;
    setBusyCameraId(cameraId);
    setActionMessage(null);
    try {
      await onAnalyzeCameraFrame(cameraId);
      setActionMessage({
        cameraId,
        text: "Backend captured and analyzed single RTSP frame.",
        isError: false,
      });
    } catch (err) {
      setActionMessage({
        cameraId,
        text: err instanceof Error ? err.message : "RTSP frame analysis failed.",
        isError: true,
      });
    } finally {
      setBusyCameraId(null);
    }
  };

  return (
    <section
      aria-label="CCTV monitoring and vision detection panels"
      className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CameraIcon className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              CCTV Monitoring & AI Detections
            </h2>
            <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
              Simulated Placeholders + Real Backend Vision
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Municipal RTSP streams are NOT pre-connected. Configure a real <span className="font-mono">rtsp://</span> endpoint (decoded by backend OpenCV) or upload frames to inspect waste detections.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-800 bg-[#0B1120] p-1 text-xs">
            {(["all", "Connected", "Disconnected", "Not Configured"] as const).map(
              (tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setFilter(tab)}
                  className={`rounded-lg px-2.5 py-1 font-medium transition ${
                    filter === tab
                      ? "bg-cyan-500/20 text-cyan-200"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {tab === "all" ? `All (${mergedCameras.length})` : tab}
                </button>
              ),
            )}
          </div>

          {!expanded && onOpenVisionWorkspace && (
            <button
              type="button"
              onClick={onOpenVisionWorkspace}
              className="rounded-xl border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25"
            >
              Upload / Configure RTSP →
            </button>
          )}
        </div>
      </div>

      {visibleCameras.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-8 text-center text-xs text-slate-400">
          No {city} cameras currently have status &ldquo;{filter}&rdquo;.
        </div>
      ) : (
        <div className={`grid gap-4 ${expanded ? "md:grid-cols-2" : "sm:grid-cols-2"}`}>
          {visibleCameras.map(({ simCam, realCam, connStatus }) => {
            const connStyle = CAMERA_CONN_STYLES[connStatus];
            const isSelected = selectedBoomId === simCam.boom_id;
            const latestAnalysis = realCam?.latest_analysis ?? null;
            const isEditing = editingCameraId === simCam.id;
            const isBusy = busyCameraId === simCam.id;

            return (
              <article
                key={simCam.id}
                onClick={() => onSelectBoom(simCam.boom_id)}
                className={`overflow-hidden rounded-xl border bg-[#0B1120] transition ${
                  isSelected
                    ? "border-cyan-400/60 ring-1 ring-cyan-400/30"
                    : "border-slate-800 hover:border-cyan-400/35"
                }`}
              >
                {/* Simulated Visual Placeholder Canvas */}
                <div className="relative aspect-[16/9] w-full overflow-hidden bg-gradient-to-b from-[#091224] via-[#0B172C] to-[#08101E] p-3">
                  <svg
                    viewBox="0 0 320 180"
                    className="absolute inset-0 h-full w-full opacity-70"
                    aria-hidden="true"
                  >
                    <rect width="320" height="180" fill="#091326" />
                    <path
                      d="M0 55 Q80 45 160 58 T320 52"
                      fill="none"
                      stroke="#22d3ee"
                      strokeOpacity="0.16"
                      strokeWidth="1"
                    />
                    <path
                      d="M28 118 Q160 144 292 104"
                      fill="none"
                      stroke={connStatus === "Connected" ? "#2dd4bf" : "#38bdf8"}
                      strokeOpacity="0.7"
                      strokeWidth="3.5"
                      strokeLinecap="round"
                      strokeDasharray="10 5"
                    />
                    <rect
                      x="18"
                      y="18"
                      width="284"
                      height="144"
                      fill="none"
                      stroke="#94a3b8"
                      strokeOpacity="0.14"
                      strokeDasharray="4 4"
                    />
                  </svg>

                  {/* Top Badges: Simulated Visual + Real Backend Connection Status */}
                  <div className="relative z-10 flex flex-wrap items-start justify-between gap-2">
                    <span className="rounded-md border border-slate-700/80 bg-[#0B1120]/90 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-200">
                      {simCam.id} · SIMULATED VIEWPORT
                    </span>
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${connStyle.classes}`}
                    >
                      <span className={`h-1.5 w-1.5 rounded-full ${connStyle.dot}`} />
                      {connStatus}
                    </span>
                  </div>

                  {/* Bottom Detection Overlay */}
                  <div className="absolute inset-x-3 bottom-2.5 z-10 flex items-center justify-between gap-2 rounded-lg border border-slate-800/90 bg-[#0B1120]/90 px-2.5 py-1.5 backdrop-blur-xs">
                    <span className="truncate font-mono text-[10px] text-slate-300">
                      {latestAnalysis
                        ? `Last CV Run: ${latestAnalysis.detection_count} obj · ${
                            latestAnalysis.boom_fill_estimate.estimated_surface_coverage_pct !== null
                              ? `${latestAnalysis.boom_fill_estimate.estimated_surface_coverage_pct}% ROI`
                              : "Weights Missing"
                          }`
                        : realCam?.rtsp_url_masked
                          ? `Backend RTSP: ${realCam.rtsp_url_masked}`
                          : "No RTSP stream or uploaded detection yet"}
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-teal-300">
                      Boom {simCam.boom_id}
                    </span>
                  </div>
                </div>

                {/* Metadata + Latest Real Detection Results */}
                <div className="space-y-2.5 border-t border-slate-800/80 p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-100">
                        {simCam.label}
                      </p>
                      <p className="truncate text-[11px] text-slate-400">
                        {simCam.sector}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-md border border-slate-800 bg-[#0F172A] px-2 py-0.5 font-mono text-[10px] text-cyan-300">
                      {latestAnalysis ? `${latestAnalysis.detection_count} detections` : "0 analyses"}
                    </span>
                  </div>

                  {latestAnalysis && (
                    <div className="rounded-lg border border-slate-800 bg-[#0F172A]/85 px-2.5 py-2 font-mono text-[10px] text-slate-300">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-cyan-300">{latestAnalysis.analysis_id}</span>
                        <span className="text-slate-400">
                          {new Date(latestAnalysis.timestamp).toLocaleTimeString()}
                        </span>
                      </div>
                      {latestAnalysis.detections.length > 0 ? (
                        <p className="mt-1 text-teal-300">
                          {latestAnalysis.detections
                            .slice(0, 3)
                            .map((d) => `${d.label} (${Math.round(d.confidence * 100)}%)`)
                            .join(", ")}
                        </p>
                      ) : (
                        <p className="mt-1 text-slate-400">
                          OpenCV ingest verified ({latestAnalysis.image_width}×{latestAnalysis.image_height}); awaiting YOLO weights.
                        </p>
                      )}
                    </div>
                  )}

                  {/* Backend RTSP Configuration Controls in Expanded View */}
                  {expanded && (
                    <div
                      onClick={(e) => e.stopPropagation()}
                      className="space-y-2 border-t border-slate-800/80 pt-2.5"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingCameraId(isEditing ? null : simCam.id);
                            setRtspDraft("");
                          }}
                          className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-cyan-400/40"
                        >
                          {isEditing ? "Cancel" : "Configure RTSP"}
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleProbe(simCam.id)}
                          className="rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
                        >
                          {isBusy ? "Probing..." : "Probe Backend RTSP"}
                        </button>
                        {connStatus === "Connected" && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleAnalyzeFrame(simCam.id)}
                            className="rounded-lg border border-teal-400/35 bg-teal-500/15 px-2.5 py-1 text-[11px] font-medium text-teal-200 hover:bg-teal-500/25 disabled:opacity-50"
                          >
                            Grab & Analyze Frame
                          </button>
                        )}
                      </div>

                      {isEditing && (
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={rtspDraft}
                            onChange={(e) => setRtspDraft(e.target.value)}
                            placeholder="rtsp://user:pass@camera-ip:554/stream"
                            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-1.5 font-mono text-[11px] text-slate-100 placeholder:text-slate-500"
                          />
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleSaveRtsp(simCam.id)}
                            className="shrink-0 rounded-lg border border-teal-400/40 bg-teal-500/20 px-3 py-1.5 text-[11px] font-semibold text-teal-100"
                          >
                            Save
                          </button>
                        </div>
                      )}

                      {actionMessage?.cameraId === simCam.id && (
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
