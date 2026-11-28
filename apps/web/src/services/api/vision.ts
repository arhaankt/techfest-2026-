import { apiFetch, getApiBaseUrl } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";

export type CameraConnectionStatus = "Connected" | "Disconnected" | "Not Configured";

export interface VisionSystemStatus {
  opencv_available: boolean;
  opencv_version: string | null;
  ultralytics_available: boolean;
  bytetrack_supported: boolean;
  yolo_model_path: string;
  weights_available: boolean;
  model_status: "ready" | "weights_missing" | "runtime_unavailable";
  setup_instructions: string | null;
  camera_counts: Record<CameraConnectionStatus, number>;
}

export interface DetectedObject {
  label: string;
  confidence: number;
  bbox_xyxy: number[];
  bbox_normalized: number[];
  track_id: number | null;
}

export interface BoomFillEstimate {
  boom_id: string | null;
  estimated_surface_coverage_pct: number | null;
  roi_box_normalized: number[];
  roi_pixel_area: number;
  covered_pixel_area: number | null;
  estimation_method: string;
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
  last_error: string | null;
  last_checked_at: string | null;
  updated_at: string;
  latest_analysis: DetectionAnalysisResponse | null;
}

export interface CameraProbeResponse {
  camera_id: string;
  status: CameraConnectionStatus;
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
    boom_id?: string;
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
  boom_id?: string;
  rtsp_url?: string;
}): Promise<CameraView> {
  const { data } = await apiFetch<CameraView>("/api/v1/vision/cameras", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return data;
}

export async function probeCameraStream(cameraId: string): Promise<CameraProbeResponse> {
  const { data } = await apiFetch<CameraProbeResponse>(
    `/api/v1/vision/cameras/${encodeURIComponent(cameraId)}/probe`,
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
