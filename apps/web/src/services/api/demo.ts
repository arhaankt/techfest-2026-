import { apiFetch } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";
import type { RecordedVideoAnalysisResponse } from "@/services/api/vision";

export type ReadinessStatus =
  | "CONNECTED"
  | "AVAILABLE"
  | "SIMULATED"
  | "UNAVAILABLE"
  | "PENDING HARDWARE";

export type HealthStatusTag =
  | "LIVE"
  | "RECORDED"
  | "AI ESTIMATE"
  | "SIMULATED"
  | "UNAVAILABLE"
  | "PENDING HARDWARE";

export interface ReadinessComponent {
  key: string;
  name: string;
  status: ReadinessStatus;
  health_status_tag: HealthStatusTag;
  provenance_label: string;
  detail: string;
  target_section: string;
}

export interface DeploymentChecklistItem {
  item: string;
  status: "CONFIGURED" | "OK" | "ACTION NEEDED";
  detail: string;
}

export interface TechfestReadinessResponse {
  generated_at: string;
  overall_demo_status: "TECHFEST DEMO READY";
  database_backend: string;
  yolo_detection_label: "READY" | "DETECTION UNAVAILABLE";
  yolo_supports_waste: boolean;
  gemini_configured: boolean;
  telegram_configured: boolean;
  total_field_submissions: number;
  total_recorded_videos: number;
  total_epr_batches: number;
  ledger_integrity_status: string;
  connected_rtsp_count: number;
  not_configured_rtsp_count: number;
  active_mobile_sessions: number;
  health_status_counts: Record<HealthStatusTag, number>;
  components: ReadinessComponent[];
  deployment_checklist: DeploymentChecklistItem[];
}

export interface DemoSampleVideoResult {
  message: string;
  sample_label: "RECORDED VIDEO ANALYSIS";
  video_analysis: RecordedVideoAnalysisResponse;
}

export async function fetchTechfestReadiness(): Promise<TechfestReadinessResponse> {
  const { data } = await apiFetch<TechfestReadinessResponse>("/api/v1/demo/readiness");
  return data;
}

export async function runDemoSampleVideo(
  city: CityId,
  boomId: string,
): Promise<DemoSampleVideoResult> {
  const { data } = await apiFetch<DemoSampleVideoResult>(
    `/api/v1/demo/run-sample-video?city=${encodeURIComponent(city)}&boom_id=${encodeURIComponent(boomId)}`,
    { method: "POST", timeoutMs: 30000 },
  );
  return data;
}
