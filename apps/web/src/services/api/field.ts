import { apiFetch, getApiBaseUrl } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";

export type LocationSource = "LIVE" | "MANUALLY CONFIRMED" | "UNAVAILABLE";
export type AiStatus = "completed" | "unavailable" | "failed" | "unclear_image" | "pending";

export interface WasteComposition {
  cat_1_rigid_plastics_pct: number;
  cat_2_flexible_plastics_pct: number;
  cat_3_mlp_wrappers_pct: number;
  mud_algae_fouling_pct: number;
  other_unclassifiable_pct: number;
}

export interface GeminiWasteAnalysis {
  status: AiStatus;
  data_label: "AI ESTIMATE" | "UNAVAILABLE";
  provider: string | null;
  model: string | null;
  analyzed_at: string | null;
  detected_categories: string[];
  estimated_composition: WasteComposition | null;
  visual_observations: string[];
  fouling_estimate_note: string | null;
  confidence_or_uncertainty: string | null;
  image_quality_warnings: string[];
  retake_recommended: boolean;
  disclaimer: string;
  error_detail: string | null;
}

export interface WorkerConfirmedClassification {
  data_label: "MANUALLY CONFIRMED";
  composition: WasteComposition;
  correction_note: string;
  confirmed_at: string;
}

export interface FieldRoutingRecommendation {
  routing_status: "advisory_ready" | "flagged_for_review" | "cannot_confirm";
  fouling_review_required: boolean;
  cat3_specialist_required: boolean;
  reasons: string[];
  dominant_category: string | null;
  recommended_destination_id: string | null;
  recommended_destination_name: string | null;
  destination_is_demonstration: boolean | null;
  estimated_distance_km: number | null;
  estimated_duration_min: number | null;
  routing_engine: string | null;
  auto_dispatched: boolean;
  compliance_disclaimer: string;
}

export interface LocationSnapshot {
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
  location_source: LocationSource;
}

export interface FieldSubmissionView {
  id: string;
  client_submission_token: string | null;
  city: CityId;
  boom_id: string | null;
  worker_note: string;
  image_url: string;
  image_mime_type: string;
  image_size_bytes: number;
  captured_at: string;
  location: LocationSnapshot;
  ai_analysis: GeminiWasteAnalysis;
  worker_confirmed: boolean;
  worker_classification: WorkerConfirmedClassification | null;
  routing_recommendation: FieldRoutingRecommendation;
  fouling_alert: boolean;
  cat3_alert: boolean;
  submission_status: string;
  duplicate_submission_prevented: boolean;
  created_at: string;
  updated_at: string;
}

export interface FieldOperationsStats {
  total_submissions: number;
  pending_confirmations: number;
  ai_completed: number;
  ai_unavailable_or_failed: number;
  location_enabled: number;
  fouling_alerts: number;
  cat3_alerts: number;
  recent_submissions: FieldSubmissionView[];
}

export function resolveFieldImageUrl(relativePath: string): string {
  if (relativePath.startsWith("http://") || relativePath.startsWith("https://")) {
    return relativePath;
  }
  const normalized = relativePath.startsWith("/") ? relativePath : `/${relativePath}`;
  return `${getApiBaseUrl()}${normalized}`;
}

export async function submitFieldReport(params: {
  imageFile: File;
  city: CityId;
  boomId?: string;
  capturedAt: string;
  gpsLat: number | null;
  gpsLng: number | null;
  gpsAccuracyM: number | null;
  locationSource: LocationSource;
  workerNote: string;
  clientSubmissionToken: string;
  runAi?: boolean;
}): Promise<FieldSubmissionView> {
  const form = new FormData();
  form.append("image", params.imageFile);
  form.append("city", params.city);
  if (params.boomId) form.append("boom_id", params.boomId);
  form.append("captured_at", params.capturedAt);
  if (params.gpsLat !== null) form.append("gps_lat", String(params.gpsLat));
  if (params.gpsLng !== null) form.append("gps_lng", String(params.gpsLng));
  if (params.gpsAccuracyM !== null) form.append("gps_accuracy_m", String(params.gpsAccuracyM));
  form.append("location_source", params.locationSource);
  form.append("worker_note", params.workerNote);
  form.append("client_submission_token", params.clientSubmissionToken);
  form.append("run_ai", params.runAi === false ? "false" : "true");

  const response = await fetch(`${getApiBaseUrl()}/api/v1/field/submissions`, {
    method: "POST",
    body: form,
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(
      typeof err?.detail === "string"
        ? err.detail
        : `Submission upload failed (HTTP ${response.status})`,
    );
  }
  return (await response.json()) as FieldSubmissionView;
}

export async function rerunFieldAiAnalysis(
  submissionId: string,
): Promise<FieldSubmissionView> {
  const { data } = await apiFetch<FieldSubmissionView>(
    `/api/v1/field/submissions/${encodeURIComponent(submissionId)}/analyze`,
    { method: "POST", timeoutMs: 30000 },
  );
  return data;
}

export async function confirmFieldClassification(
  submissionId: string,
  payload: WasteComposition & { correction_note: string },
): Promise<FieldSubmissionView> {
  const { data } = await apiFetch<FieldSubmissionView>(
    `/api/v1/field/submissions/${encodeURIComponent(submissionId)}/confirm`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function fetchFieldSubmissions(
  city?: CityId,
  limit = 30,
): Promise<FieldSubmissionView[]> {
  const query = city
    ? `?city=${encodeURIComponent(city)}&limit=${limit}`
    : `?limit=${limit}`;
  const { data } = await apiFetch<FieldSubmissionView[]>(
    `/api/v1/field/submissions${query}`,
  );
  return data;
}

export async function fetchFieldStats(
  city?: CityId,
): Promise<FieldOperationsStats> {
  const query = city ? `?city=${encodeURIComponent(city)}` : "";
  const { data } = await apiFetch<FieldOperationsStats>(
    `/api/v1/field/stats${query}`,
  );
  return data;
}
