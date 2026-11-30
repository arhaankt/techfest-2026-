import { apiFetch, getApiBaseUrl } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";

export type CameraConnectionStatus = "Connected" | "Disconnected" | "Not Configured";
export type RealtimeCameraState =
  | "NOT CONFIGURED"
  | "CONNECTING"
  | "CONNECTED"
  | "RECONNECTING"
  | "DISCONNECTED"
  | "ERROR";
export type FeedTruthLabel = "LIVE CAMERA" | "TEST STREAM" | "SIMULATED" | "DISCONNECTED";

export interface HardwareCapabilities {
  cpu_cores: number;
  ram_total_mb: number | null;
  opencv_version: string | null;
  cuda_available: boolean;
  cuda_device_count: number;
  gpu_name: string | null;
  torch_available: boolean;
  active_stream_count: number;
  max_configured_streams: number;
  benchmark_note: string;
}

export interface CategorySupportItem {
  category: string;
  support_level: "SUPPORTED" | "PARTIAL / UNCERTAIN" | "UNSUPPORTED";
  mapped_classes: string[];
  note: string;
}

export interface VisionSystemStatus {
  opencv_available: boolean;
  opencv_version: string | null;
  ultralytics_available: boolean;
  bytetrack_supported: boolean;
  yolo_model_path: string;
  weights_available: boolean;
  model_status: "ready" | "weights_missing" | "runtime_unavailable";
  detection_label: "READY" | "DETECTION UNAVAILABLE";
  model_load_verified: boolean;
  model_architecture: string | null;
  supported_classes: string[];
  supports_waste_detection: boolean;
  plastic_support_note: string;
  category_support?: CategorySupportItem[];
  setup_instructions: string | null;
  camera_counts: Record<CameraConnectionStatus, number>;
  hardware: HardwareCapabilities | null;
}

export interface DetectedObject {
  label: string;
  confidence: number;
  bbox_xyxy: number[];
  bbox_normalized: number[];
  track_id: number | null;
  box_area_pct?: number | null;
  confidence_tier?: "confirmed" | "uncertain";
  uncertainty_reason?: string | null;
}

export interface BoomFillEstimate {
  boom_id: string | null;
  estimated_surface_coverage_pct: number | null;
  roi_box_normalized: number[];
  roi_pixel_area: number;
  covered_pixel_area: number | null;
  estimation_method: string;
  calibration_factor: number;
  is_mass_estimate: boolean;
  calibration_note: string;
}

export interface DetectionAnalysisResponse {
  analysis_id: string;
  source_type: "image_upload" | "rtsp_frame";
  camera_id: string | null;
  boom_id: string | null;
  filename: string;
  image_width: number;
  image_height: number;
  model_status: "ready" | "weights_missing" | "runtime_unavailable";
  weights_available: boolean;
  setup_instructions: string | null;
  tracker_mode: string;
  detection_count: number;
  detections: DetectedObject[];
  boom_fill_estimate: BoomFillEstimate;
  annotated_image_url: string | null;
  timestamp: string;
}

export interface CameraView {
  id: string;
  label: string;
  sector: string;
  city: string;
  boom_id: string | null;
  rtsp_configured: boolean;
  rtsp_url_masked: string | null;
  enabled: boolean;
  status: CameraConnectionStatus;
  realtime_state: RealtimeCameraState;
  feed_label: FeedTruthLabel;
  detection_label: "READY" | "DETECTION UNAVAILABLE";
  last_error: string | null;
  last_checked_at: string | null;
  last_frame_at: string | null;
  updated_at: string;
  stream_active: boolean;
  analysis_active: boolean;
  reconnect_attempts: number;
  measured_stream_fps: number | null;
  inference_fps: number;
  inference_width: number;
  roi_box_normalized: number[];
  roi_calibration_factor: number;
  alert_coverage_threshold_pct: number;
  waste_alert_enabled: boolean;
  is_test_stream: boolean;
  live_stream_url: string | null;
  latest_analysis: DetectionAnalysisResponse | null;
}

export interface CameraProbeResponse {
  camera_id: string;
  status: CameraConnectionStatus;
  realtime_state: RealtimeCameraState;
  detail: string;
  checked_at: string;
}

export interface CleanupRecordView {
  id: string;
  boom_id: string;
  city: string;
  notes: string;
  before_image_url: string;
  after_image_url: string;
  before_coverage_pct: number | null;
  after_coverage_pct: number | null;
  is_mass_estimate: boolean;
  calibration_note: string;
  created_at: string;
}

export function resolveVisionMediaUrl(path: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${getApiBaseUrl()}${normalized}`;
}

export async function fetchVisionStatus(): Promise<VisionSystemStatus> {
  const { data } = await apiFetch<VisionSystemStatus>("/api/v1/vision/status");
  return data;
}

export async function fetchCameras(city?: CityId): Promise<CameraView[]> {
  const query = city ? `?city=${encodeURIComponent(city)}` : "";
  const { data } = await apiFetch<CameraView[]>(`/api/v1/vision/cameras${query}`);
  return data;
}

export async function updateCameraConfig(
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
): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function registerCamera(payload: {
  id: string;
  label: string;
  sector: string;
  city: CityId;
  boom_id?: string | null;
  rtsp_url?: string;
  inference_fps?: number;
  inference_width?: number;
  roi_box_normalized?: number[];
  roi_calibration_factor?: number;
  alert_coverage_threshold_pct?: number;
  waste_alert_enabled?: boolean;
  is_test_stream?: boolean;
}): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>("/api/v1/vision/cameras", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return data;
}

export async function deleteCamera(cameraId: string): Promise<void> {
  await apiFetch<{ deleted: boolean }>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}`,
    { method: "DELETE" },
  );
}

export async function probeCameraStream(cameraId: string): Promise<CameraProbeResponse> {
  const { data } = await apiFetch<CameraProbeResponse>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/probe`,
    { method: "POST", timeoutMs: 12000 },
  );
  return data;
}

export async function connectCameraStream(
  cameraId: string,
  startAnalysis = false,
): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/connect?start_analysis=${startAnalysis ? "true" : "false"}`,
    { method: "POST", timeoutMs: 12000 },
  );
  return data;
}

export async function disconnectCameraStream(cameraId: string): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/disconnect`,
    { method: "POST", timeoutMs: 10000 },
  );
  return data;
}

export async function toggleCameraAnalysis(
  cameraId: string,
  action: "start" | "stop",
): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/analysis/${action}`,
    { method: "POST", timeoutMs: 12000 },
  );
  return data;
}

export async function analyzeCameraRtspFrame(
  cameraId: string,
  useBytetrack = true,
): Promise<DetectionAnalysisResponse> {
  const { data } = await apiFetch<DetectionAnalysisResponse>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/analyze?use_bytetrack=${useBytetrack ? "true" : "false"}`,
    { method: "POST", timeoutMs: 20000 },
  );
  return data;
}

export async function uploadImageForDetection(
  file: File,
  options: {
    cameraId?: string;
    boomId?: string;
    useBytetrack?: boolean;
  } = {},
): Promise<DetectionAnalysisResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (options.cameraId) formData.append("camera_id", options.cameraId);
  if (options.boomId) formData.append("boom_id", options.boomId);
  formData.append("use_bytetrack", options.useBytetrack ? "true" : "false");

  const response = await fetch(`${getApiBaseUrl()}/api/v1/vision/detect`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}));
    throw new Error(
      typeof errBody?.detail === "string"
        ? errBody.detail
        : `Detection request failed (${response.status})`,
    );
  }
  return (await response.json()) as DetectionAnalysisResponse;
}

export async function fetchRecentAnalyses(
  limit = 10,
): Promise<DetectionAnalysisResponse[]> {
  const { data } = await apiFetch<DetectionAnalysisResponse[]>(
    `/api/v1/vision/analyses?limit=${limit}`,
  );
  return data;
}

export async function fetchCleanupRecords(
  city?: CityId,
): Promise<CleanupRecordView[]> {
  const query = city ? `?city=${encodeURIComponent(city)}` : "";
  const { data } = await apiFetch<CleanupRecordView[]>(
    `/api/v1/vision/cleanup-records${query}`,
  );
  return data;
}

export async function uploadCleanupRecord(params: {
  boomId: string;
  city: CityId;
  notes: string;
  beforeImage: File;
  afterImage: File;
}): Promise<CleanupRecordView> {
  const formData = new FormData();
  formData.append("boom_id", params.boomId);
  formData.append("city", params.city);
  formData.append("notes", params.notes);
  formData.append("before_image", params.beforeImage);
  formData.append("after_image", params.afterImage);

  const response = await fetch(`${getApiBaseUrl()}/api/v1/vision/cleanup-records`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}));
    throw new Error(
      typeof errBody?.detail === "string"
        ? errBody.detail
        : `Cleanup upload failed (${response.status})`,
    );
  }
  return (await response.json()) as CleanupRecordView;
}

// --- Part A: Recorded MP4 Video Analysis ---

export interface RecordedVideoFrameResult {
  frame_index: number;
  video_timestamp_sec: number;
  tracker_mode: string;
  detection_count: number;
  detections: DetectedObject[];
  boom_coverage_pct: number | null;
  annotated_image_url: string | null;
}

export type VideoClipRole = "general" | "before_cleanup" | "after_cleanup";

export interface RecordedVideoAnalysisResponse {
  id: string;
  source_label: "RECORDED VIDEO ANALYSIS";
  city: string;
  boom_id: string | null;
  filename: string;
  video_url: string;
  file_size_bytes: number;
  duration_seconds: number;
  video_fps: number;
  total_frames: number;
  width: number;
  height: number;
  sample_fps: number;
  frames_processed: number;
  roi_box_normalized: number[];
  roi_calibration_factor: number;
  model_status: "ready" | "weights_missing" | "runtime_unavailable";
  detection_label: "READY" | "DETECTION UNAVAILABLE";
  tracker_mode: string;
  supported_classes: string[];
  total_detections: number;
  confirmed_detections?: number;
  uncertain_detections?: number;
  class_counts: Record<string, number>;
  unique_track_ids: number[];
  max_boom_coverage_pct: number | null;
  avg_boom_coverage_pct: number | null;
  processing_duration_seconds: number | null;
  clip_role: VideoClipRole;
  source_context: string | null;
  recorded_date: string | null;
  is_mass_estimate: boolean;
  calibration_note: string;
  frame_results: RecordedVideoFrameResult[];
  created_at: string;
}

export async function analyzeRecordedVideo(params: {
  file: File;
  city: CityId;
  boomId?: string;
  sampleFps?: number;
  roiBox?: number[];
  calibrationFactor?: number;
  useBytetrack?: boolean;
  emitAlert?: boolean;
  clipRole?: VideoClipRole;
  sourceContext?: string;
  recordedDate?: string;
}): Promise<RecordedVideoAnalysisResponse> {
  const formData = new FormData();
  formData.append("file", params.file);
  formData.append("city", params.city);
  if (params.boomId) formData.append("boom_id", params.boomId);
  formData.append("sample_fps", String(params.sampleFps ?? 1.0));
  if (params.roiBox) formData.append("roi_json", JSON.stringify(params.roiBox));
  formData.append("calibration_factor", String(params.calibrationFactor ?? 1.0));
  formData.append("use_bytetrack", params.useBytetrack === false ? "false" : "true");
  formData.append("emit_alert", params.emitAlert ? "true" : "false");
  if (params.clipRole) formData.append("clip_role", params.clipRole);
  if (params.sourceContext) formData.append("source_context", params.sourceContext);
  if (params.recordedDate) formData.append("recorded_date", params.recordedDate);

  const response = await fetch(`${getApiBaseUrl()}/api/v1/vision/videos/analyze`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}));
    throw new Error(
      typeof errBody?.detail === "string"
        ? errBody.detail
        : `Video analysis failed (${response.status})`,
    );
  }
  return (await response.json()) as RecordedVideoAnalysisResponse;
}

export async function fetchRecordedVideos(
  city?: CityId,
): Promise<RecordedVideoAnalysisResponse[]> {
  const query = city ? `?city=${encodeURIComponent(city)}` : "";
  const { data } = await apiFetch<RecordedVideoAnalysisResponse[]>(
    `/api/v1/vision/videos${query}`,
  );
  return data;
}

export function getRecordedVideoReportUrl(
  videoId: string,
  format: "csv" | "json",
): string {
  return `${getApiBaseUrl()}/api/v1/vision/videos/${encodeURIComponent(videoId)}/report?format=${format}`;
}

// --- Part B: Android Mobile Live Camera (LIVE TEST CAMERA) ---

export interface MobileCameraSessionView {
  session_id: string;
  source_label: "LIVE TEST CAMERA";
  city: string;
  boom_id: string | null;
  label: string;
  realtime_state: RealtimeCameraState;
  detection_label: "READY" | "DETECTION UNAVAILABLE";
  supported_classes: string[];
  stream_active: boolean;
  frames_received: number;
  last_frame_at: string | NoneFallback;
  measured_fps: number | null;
  inference_fps: number;
  inference_width: number;
  roi_box_normalized: number[];
  calibration_factor: number;
  alert_coverage_threshold_pct: number;
  last_error: string | null;
  latest_analysis: DetectionAnalysisResponse | null;
  created_at: string;
}

type NoneFallback = null;

export interface MobileSessionPairResponse {
  session: MobileCameraSessionView;
  ingest_token: string;
  viewer_token: string;
  mobile_connect_path: string;
  ingest_ws_path: string;
  stream_path: string;
  snapshot_path: string;
}

export async function createMobileCameraSession(payload: {
  city: CityId;
  boom_id?: string | null;
  label?: string;
  inference_fps?: number;
  inference_width?: number;
  roi_box_normalized?: number[];
  calibration_factor?: number;
  alert_coverage_threshold_pct?: number;
}): Promise<MobileSessionPairResponse> {
  const { data } = await apiFetch<MobileSessionPairResponse>(
    "/api/v1/vision/mobile-sessions",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function fetchMobileSessionDetail(
  sessionId: string,
  token: string,
): Promise<MobileCameraSessionView> {
  const { data } = await apiFetch<MobileCameraSessionView>(
    `/api/v1/vision/mobile-sessions/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(token)}`,
  );
  return data;
}

export async function stopMobileCameraSession(
  sessionId: string,
  token: string,
): Promise<MobileCameraSessionView> {
  const { data } = await apiFetch<MobileCameraSessionView>(
    `/api/v1/vision/mobile-sessions/${encodeURIComponent(sessionId)}/stop?token=${encodeURIComponent(token)}`,
    { method: "POST" },
  );
  return data;
}

export function getMobileWsIngestUrl(
  sessionId: string,
  ingestToken: string,
): string {
  const base = getApiBaseUrl();
  const wsBase = base.startsWith("https://")
    ? base.replace(/^https:\/\//, "wss://")
    : base.replace(/^http:\/\//, "ws://");
  return `${wsBase}/api/v1/vision/mobile-sessions/${encodeURIComponent(sessionId)}/ws/ingest?token=${encodeURIComponent(ingestToken)}`;
}

export async function uploadMobileFrameHttp(
  sessionId: string,
  ingestToken: string,
  blob: Blob,
): Promise<MobileCameraSessionView> {
  const formData = new FormData();
  formData.append("file", blob, "mobile_frame.jpg");
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/vision/mobile-sessions/${encodeURIComponent(sessionId)}/frame?token=${encodeURIComponent(ingestToken)}`,
    {
      method: "POST",
      body: formData,
    },
  );
  if (!response.ok) {
    throw new Error(`Mobile frame upload failed (${response.status})`);
  }
  return (await response.json()) as MobileCameraSessionView;
}

