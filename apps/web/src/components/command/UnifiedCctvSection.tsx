"use client";

import { useState } from "react";
import type { BoomLocation, CameraFeed, CityId } from "@/services/api/commandCentre";
import type {
  CameraProbeResponse,
  CameraView,
  CleanupRecordView,
  DetectionAnalysisResponse,
  VisionSystemStatus,
} from "@/services/api/vision";
import { CctvPanelGrid } from "@/components/command/CctvPanelGrid";
import { CleanupRecordsPanel } from "@/components/command/CleanupRecordsPanel";
import { MobileCameraDesktopPanel } from "@/components/command/MobileCameraDesktopPanel";
import { RecordedVideoPanel } from "@/components/command/RecordedVideoPanel";
import { VisionUploadAnalyzer } from "@/components/command/VisionUploadAnalyzer";

type CctvTab = "recorded_video" | "mobile_camera" | "rtsp_cameras";

interface UnifiedCctvSectionProps {
  city: CityId;
  booms: BoomLocation[];
  cameras: CameraFeed[];
  vision: {
    status: VisionSystemStatus | null;
    cameras: CameraView[];
    analyses: DetectionAnalysisResponse[];
    cleanupRecords: CleanupRecordView[];
    latestAnalysis: DetectionAnalysisResponse | null;
    backendAvailable: boolean;
    saveCameraRtsp: (cameraId: string, rtspUrl: string) => Promise<CameraView>;
    probeCamera: (cameraId: string) => Promise<CameraProbeResponse>;
    analyzeCameraFrame: (cameraId: string) => Promise<unknown>;
    connectCamera: (cameraId: string, startAnalysis?: boolean) => Promise<CameraView>;
    disconnectCamera: (cameraId: string) => Promise<CameraView>;
    toggleAnalysis: (cameraId: string, action: "start" | "stop") => Promise<CameraView>;
    addCamera: (payload: {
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
    updateCamera: (
      cameraId: string,
      payload: Parameters<typeof CctvPanelGrid>[0]["onUpdateCamera"] extends
        | ((cameraId: string, payload: infer P) => Promise<CameraView>)
        | undefined
        ? P
        : never,
    ) => Promise<CameraView>;
    removeCamera: (cameraId: string) => Promise<void>;
    runImageDetection: (
      file: File,
      options: { cameraId?: string; boomId?: string; useBytetrack?: boolean },
    ) => Promise<DetectionAnalysisResponse>;
    addCleanupRecord: (params: {
      boomId: string;
      notes: string;
      beforeImage: File;
      afterImage: File;
    }) => Promise<CleanupRecordView>;
  };
  selectedBoomId: string | null;
  onSelectBoom: (boomId: string) => void;
}

export function UnifiedCctvSection({
  city,
  booms,
  cameras,
  vision,
  selectedBoomId,
  onSelectBoom,
}: UnifiedCctvSectionProps) {
  const [activeTab, setActiveTab] = useState<CctvTab>("recorded_video");
  const st = vision.status;

  return (
    <div className="space-y-5">
      {/* Part E: Honest YOLO Model Availability, Architecture & Supported Classes Banner */}
      <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/95 p-4 text-xs">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300">
                VisionEngine Model &amp; Runtime Inspection
              </span>
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold ${
                  st?.detection_label === "READY"
                    ? "border-teal-400/45 bg-teal-500/15 text-teal-200"
                    : "border-amber-400/45 bg-amber-500/15 text-amber-200"
                }`}
              >
                {st?.detection_label ?? "DETECTION UNAVAILABLE"}
              </span>
              {st?.model_architecture && (
                <span className="rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 font-mono text-[10px] text-slate-300">
                  {st.model_architecture}
                </span>
              )}
            </div>
            <p className="text-slate-300">
              {st?.plastic_support_note ??
                "Connecting to FastAPI VisionEngine inspection endpoint..."}
            </p>
            {st?.setup_instructions && (
              <p className="text-[11px] text-amber-200/90">{st.setup_instructions}</p>
            )}
            {st && st.supported_classes.length > 0 && (
              <p className="font-mono text-[10px] text-slate-400">
                Supported Model Classes ({st.supported_classes.length}):{" "}
                {st.supported_classes.slice(0, 15).join(", ")}
                {st.supported_classes.length > 15 ? "..." : ""}
              </p>
            )}
          </div>

          {st?.hardware && (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 font-mono text-[10px] text-slate-300">
              <p>
                OpenCV {st.opencv_version ?? "?"} · ByteTrack{" "}
                {st.bytetrack_supported ? "Ready" : "Unavailable"}
              </p>
              <p className="mt-0.5 text-slate-400">
                CPU: {st.hardware.cpu_cores} cores ·{" "}
                {st.hardware.cuda_available
                  ? `GPU: ${st.hardware.gpu_name ?? "CUDA"}`
                  : "CPU Inference"}
              </p>
            </div>
          )}
        </div>

        {/* 7-Category Waste Classification Reliability Matrix */}
        {st?.category_support && st.category_support.length > 0 && (
          <div className="mt-3 border-t border-slate-800 pt-3">
            <p className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
              Target Waste Category Support Matrix (Raw Model Truth — No Artificial Relabeling)
            </p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
              {st.category_support.map((item) => (
                <div
                  key={item.category}
                  className="rounded-xl border border-slate-800 bg-[#0B1120]/85 px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{item.category}</span>
                    <span
                      className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-bold ${
                        item.support_level === "SUPPORTED"
                          ? "border-teal-400/45 bg-teal-500/15 text-teal-200"
                          : item.support_level === "PARTIAL / UNCERTAIN"
                            ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
                            : "border-slate-600 bg-slate-800 text-slate-300"
                      }`}
                    >
                      {item.support_level}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-cyan-300">
                    {item.mapped_classes.length > 0
                      ? `Classes: ${item.mapped_classes.join(", ")}`
                      : "No mapped class"}
                  </p>
                  <p className="mt-0.5 text-[10px] text-slate-400">{item.note}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Part D: 3 Distinct Tabs */}
      <nav
        aria-label="CCTV Vision Sources"
        className="flex flex-wrap gap-2 rounded-2xl border border-slate-800 bg-[#0F172A] p-2"
      >
        <button
          type="button"
          onClick={() => setActiveTab("recorded_video")}
          className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "recorded_video"
              ? "border border-cyan-400/50 bg-cyan-500/20 text-cyan-100"
              : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
          }`}
        >
          1. Recorded Video Analysis
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("mobile_camera")}
          className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "mobile_camera"
              ? "border border-amber-400/50 bg-amber-500/20 text-amber-100"
              : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
          }`}
        >
          2. Mobile Live Camera (LIVE TEST CAMERA)
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("rtsp_cameras")}
          className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "rtsp_cameras"
              ? "border border-teal-400/50 bg-teal-500/20 text-teal-100"
              : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
          }`}
        >
          3. Municipal RTSP Cameras &amp; Image Upload
        </button>
      </nav>

      {/* Tab Content */}
      {activeTab === "recorded_video" && (
        <RecordedVideoPanel city={city} booms={booms} />
      )}

      {activeTab === "mobile_camera" && (
        <MobileCameraDesktopPanel city={city} booms={booms} />
      )}

      {activeTab === "rtsp_cameras" && (
        <div className="space-y-6">
          <CctvPanelGrid
            city={city}
            cameras={cameras}
            backendCameras={vision.cameras}
            visionStatus={vision.status}
            selectedBoomId={selectedBoomId}
            onSelectBoom={onSelectBoom}
            expanded
            onSaveRtspUrl={vision.saveCameraRtsp}
            onProbeCamera={vision.probeCamera}
            onAnalyzeCameraFrame={vision.analyzeCameraFrame}
            onConnectCamera={vision.connectCamera}
            onDisconnectCamera={vision.disconnectCamera}
            onToggleAnalysis={vision.toggleAnalysis}
            onAddCamera={vision.addCamera}
            onUpdateCamera={vision.updateCamera}
            onDeleteCamera={vision.removeCamera}
          />

          <VisionUploadAnalyzer
            visionStatus={vision.status}
            cameras={vision.cameras}
            booms={booms}
            latestAnalysis={vision.latestAnalysis ?? vision.analyses[0] ?? null}
            backendAvailable={vision.backendAvailable}
            onAnalyzeUpload={vision.runImageDetection}
          />

          <CleanupRecordsPanel
            booms={booms}
            records={vision.cleanupRecords}
            backendAvailable={vision.backendAvailable}
            onCreateRecord={vision.addCleanupRecord}
          />
        </div>
      )}
    </div>
  );
}
