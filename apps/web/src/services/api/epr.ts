import type { CityId } from "@/services/api/commandCentre";
import { ApiError, getApiBaseUrl } from "@/services/api/client";

export type EprCollectionSource = "field_submission" | "boom" | "manual_entry";
export type EprLocationSource = "LIVE" | "MANUALLY CONFIRMED" | "UNAVAILABLE";
export type EprProcessingStatus =
  | "COLLECTED"
  | "WEIGHED"
  | "CLASSIFIED"
  | "ROUTED"
  | "RECEIVED"
  | "PROCESSED";
export type EprExportScope =
  | "all_batches"
  | "weighed_batches"
  | "unweighed_batches"
  | "category_breakdown"
  | "processing_status"
  | "audit_history";

export interface EprMaterialClassification {
  cat_1_rigid_pct: number;
  cat_2_flexible_pct: number;
  cat_3_multilayer_pct: number;
  contaminated_pct: number;
  other_unclassified_pct: number;
  classification_provenance: "MANUALLY CONFIRMED" | "MANUAL ENTRY";
}

export interface EprAiEstimateSnapshot {
  data_label: "AI ESTIMATE";
  model: string | null;
  analyzed_at: string | null;
  cat_1_rigid_pct: number;
  cat_2_flexible_pct: number;
  cat_3_multilayer_pct: number;
  fouling_pct: number;
  other_pct: number;
  disclaimer: string;
}

export interface EprWeightRecordView {
  id: string;
  batch_id: string;
  weight_kg: number;
  measurement_method: string;
  measured_at: string;
  operator_confirmation: string | null;
  evidence_attachment: string | null;
  is_correction: boolean;
  provenance: "MEASURED";
  created_at: string;
}

export interface EprWeightCreatePayload {
  weight_kg: number;
  measurement_method: string;
  measured_at?: string | null;
  operator_confirmation?: string | null;
  evidence_attachment?: string | null;
}

export interface EprBatchCreatePayload {
  client_batch_token?: string | null;
  city: CityId;
  collection_timestamp?: string | null;
  collection_location: string;
  gps_lat?: number | null;
  gps_lng?: number | null;
  location_source: EprLocationSource;
  collection_source: EprCollectionSource;
  boom_id?: string | null;
  material_categories: EprMaterialClassification;
  contamination_notes?: string;
  destination_id?: string | null;
  initial_weight?: EprWeightCreatePayload | null;
  actor?: string | null;
  notes?: string;
  is_demonstration?: boolean;
}

export interface EprBatchFromFieldPayload {
  collection_location?: string | null;
  destination_id?: string | null;
  initial_weight?: EprWeightCreatePayload | null;
  actor?: string | null;
  notes?: string;
}

export interface EprProcessingUpdatePayload {
  processing_status: EprProcessingStatus;
  destination_id?: string | null;
  dispatch_timestamp?: string | null;
  receipt_confirmed_at?: string | null;
  processed_weight_kg?: number | null;
  processing_notes?: string;
  evidence_document?: string | null;
  actor?: string | null;
}

export interface EprBatchCorrectionPayload {
  correction_reason: string;
  material_categories?: EprMaterialClassification | null;
  weight_correction?: EprWeightCreatePayload | null;
  destination_id?: string | null;
  notes?: string | null;
  actor?: string | null;
}

export interface EprFacilityCreatePayload {
  name: string;
  city: CityId;
  facility_type: "pwd_bitumen_plant" | "paver_block_unit" | "cement_coprocessing";
  accepted_categories: string[];
  lat: number;
  lng: number;
  is_verified: boolean;
  notes?: string;
}

export interface EprFacilityView {
  id: string;
  city: CityId;
  name: string;
  facility_type: string;
  accepted_categories: string[];
  lat: number;
  lng: number;
  operational: boolean;
  verification_status: "VERIFIED" | "UNVERIFIED";
  is_demonstration: boolean;
  notes: string;
}

export interface EprLedgerEventView {
  seq: number;
  id: string;
  batch_id: string;
  event_type: string;
  actor: string | null;
  payload_json: string;
  previous_hash: string;
  event_hash: string;
  event_timestamp: string;
}

export interface EprLedgerVerificationResult {
  integrity_status: "VALID" | "TAMPER_DETECTED" | "EMPTY";
  total_records_checked: number;
  valid_records: number;
  invalid_records: number;
  corrupted_event_ids: string[];
  verified_at: string;
  summary: string;
  security_disclaimer: string;
}

export interface EprBatchView {
  id: string;
  city: CityId;
  collection_timestamp: string;
  collection_location: string;
  gps_lat: number | null;
  gps_lng: number | null;
  location_source: string;
  collection_source: string;
  field_submission_id: string | null;
  boom_id: string | null;
  ai_estimates: EprAiEstimateSnapshot | null;
  material_categories: EprMaterialClassification;
  contamination_notes: string;
  measured_weight_kg: number | null;
  measurement_status: "WEIGHED" | "NOT WEIGHED";
  weight_measurement_method: string | null;
  weight_measured_at: string | null;
  weight_operator: string | null;
  weight_evidence_ref: string | null;
  destination_id: string | null;
  destination_name: string | null;
  facility_verification_status: "VERIFIED" | "UNVERIFIED" | "UNASSIGNED";
  processing_status: EprProcessingStatus;
  dispatch_timestamp: string | null;
  receipt_confirmed_at: string | null;
  processed_weight_kg: number | null;
  processing_notes: string;
  evidence_documents: string[];
  is_demonstration: boolean;
  notes: string;
  duplicate_prevented: boolean;
  created_at: string;
  updated_at: string;
  weight_records: EprWeightRecordView[];
  ledger_events: EprLedgerEventView[];
}

export interface EprDashboardStats {
  total_batches: number;
  total_actually_weighed_kg: number;
  cat_1_weighed_kg: number;
  cat_2_weighed_kg: number;
  cat_3_weighed_kg: number;
  unweighed_batches: number;
  processing_pending: number;
  processing_completed: number;
  verified_destination_count: number;
  ledger_integrity: EprLedgerVerificationResult;
  compliance_disclaimer: string;
}

export interface EprLedgerOverviewResponse {
  stats: EprDashboardStats;
  batches: EprBatchView[];
  facilities: EprFacilityView[];
}

export interface EprFilterParams {
  search?: string;
  city?: CityId | "";
  date_prefix?: string;
  material_category?: string;
  processing_status?: EprProcessingStatus | "";
  measurement_status?: "WEIGHED" | "NOT WEIGHED" | "";
}

async function eprRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const normalized = path.startsWith("/") ? path : `/${path}`;
    const response = await fetch(`${getApiBaseUrl()}${normalized}`, {
      ...init,
      cache: "no-store",
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
      signal: controller.signal,
    });
    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const errBody = (await response.json()) as { detail?: string };
        if (errBody.detail) detail = errBody.detail;
      } catch {
        // Ignore parse failures and keep HTTP status message.
      }
      throw new ApiError(detail, response.status);
    }
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchEprOverview(
  filters: EprFilterParams = {},
): Promise<EprLedgerOverviewResponse> {
  const qs = new URLSearchParams();
  if (filters.search?.trim()) qs.set("search", filters.search.trim());
  if (filters.city) qs.set("city", filters.city);
  if (filters.date_prefix?.trim()) qs.set("date_prefix", filters.date_prefix.trim());
  if (filters.material_category) qs.set("material_category", filters.material_category);
  if (filters.processing_status) qs.set("processing_status", filters.processing_status);
  if (filters.measurement_status) qs.set("measurement_status", filters.measurement_status);
  const query = qs.toString();
  return eprRequest<EprLedgerOverviewResponse>(
    `/api/v1/epr/overview${query ? `?${query}` : ""}`,
  );
}

export async function fetchEprBatchDetail(batchId: string): Promise<EprBatchView> {
  return eprRequest<EprBatchView>(`/api/v1/epr/batches/${encodeURIComponent(batchId)}`);
}

export async function createEprBatch(
  payload: EprBatchCreatePayload,
): Promise<EprBatchView> {
  return eprRequest<EprBatchView>("/api/v1/epr/batches", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createEprBatchFromField(
  submissionId: string,
  payload: EprBatchFromFieldPayload = {},
): Promise<EprBatchView> {
  return eprRequest<EprBatchView>(
    `/api/v1/epr/batches/from-field/${encodeURIComponent(submissionId)}`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function addEprBatchWeight(
  batchId: string,
  payload: EprWeightCreatePayload,
): Promise<EprBatchView> {
  return eprRequest<EprBatchView>(
    `/api/v1/epr/batches/${encodeURIComponent(batchId)}/weight`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function updateEprBatchProcessing(
  batchId: string,
  payload: EprProcessingUpdatePayload,
): Promise<EprBatchView> {
  return eprRequest<EprBatchView>(
    `/api/v1/epr/batches/${encodeURIComponent(batchId)}/processing`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function correctEprBatch(
  batchId: string,
  payload: EprBatchCorrectionPayload,
): Promise<EprBatchView> {
  return eprRequest<EprBatchView>(
    `/api/v1/epr/batches/${encodeURIComponent(batchId)}/correct`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function verifyEprLedger(): Promise<EprLedgerVerificationResult> {
  return eprRequest<EprLedgerVerificationResult>("/api/v1/epr/ledger/verify");
}

export async function registerEprFacility(
  payload: EprFacilityCreatePayload,
): Promise<EprFacilityView> {
  return eprRequest<EprFacilityView>("/api/v1/epr/facilities", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getEprExportUrl(scope: EprExportScope): string {
  return `${getApiBaseUrl()}/api/v1/epr/export?scope=${encodeURIComponent(scope)}`;
}
