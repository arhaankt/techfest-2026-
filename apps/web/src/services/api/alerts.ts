import { apiFetch } from "@/services/api/client";

export type TelegramConnectionState = "CONNECTED" | "NOT CONFIGURED" | "ERROR";
export type AlertSeverity = "INFO" | "WARNING" | "HIGH" | "CRITICAL";
export type AlertStatus = "Open" | "Acknowledged" | "Resolved";
export type AlertProvenance = "LIVE" | "AI ESTIMATE" | "SIMULATED" | "UNAVAILABLE";

export interface TelegramStatusResponse {
  status: TelegramConnectionState;
  token_configured: boolean;
  chat_id_configured: boolean;
  bot_username: string | null;
  bot_id: number | null;
  checked_at: string;
  detail: string;
}

export interface TelegramTestResponse {
  sent: boolean;
  connection_status: TelegramConnectionState;
  delivery_status: string;
  telegram_message_id: number | null;
  detail: string;
  sent_at: string;
}

export interface AlertHistoryView {
  id: string;
  alert_id: string;
  action: string;
  actor: string | null;
  note: string;
  created_at: string;
}

export interface AlertView {
  id: string;
  dedup_key: string;
  event_type: string;
  severity: AlertSeverity;
  city: string;
  asset_id: string | null;
  title: string;
  measured_or_estimated_value: string;
  data_provenance: AlertProvenance;
  source: string;
  explanation: string;
  recommended_action: string;
  status: AlertStatus;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  resolution_notes: string | null;
  telegram_delivery_status: string;
  telegram_message_id: number | null;
  telegram_error: string | null;
  telegram_sent_at: string | null;
  event_timestamp: string;
  created_at: string;
  updated_at: string;
  history: AlertHistoryView[];
}

export interface AlertListResponse {
  total: number;
  open_count: number;
  acknowledged_count: number;
  resolved_count: number;
  telegram_failed_count: number;
  alerts: AlertView[];
}

export async function fetchTelegramStatus(): Promise<TelegramStatusResponse> {
  const { data } = await apiFetch<TelegramStatusResponse>(
    "/api/v1/alerts/telegram/status",
    { timeoutMs: 12000 },
  );
  return data;
}

export async function sendTestTelegramMessage(): Promise<TelegramTestResponse> {
  const { data } = await apiFetch<TelegramTestResponse>(
    "/api/v1/alerts/telegram/test",
    { method: "POST", timeoutMs: 15000 },
  );
  return data;
}

export async function fetchAlerts(filters: {
  city?: string;
  severity?: AlertSeverity | "";
  status?: AlertStatus | "";
  limit?: number;
} = {}): Promise<AlertListResponse> {
  const params = new URLSearchParams();
  if (filters.city) params.set("city", filters.city);
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.status) params.set("status", filters.status);
  if (filters.limit) params.set("limit", String(filters.limit));
  const q = params.toString();
  const { data } = await apiFetch<AlertListResponse>(
    `/api/v1/alerts${q ? `?${q}` : ""}`,
  );
  return data;
}

export async function acknowledgeAlert(
  alertId: string,
  payload: { acknowledged_by?: string; note?: string },
): Promise<AlertView> {
  const { data } = await apiFetch<AlertView>(
    `/api/v1/alerts/${encodeURIComponent(alertId)}/acknowledge`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function resolveAlert(
  alertId: string,
  payload: { resolved_by?: string; resolution_notes: string },
): Promise<AlertView> {
  const { data } = await apiFetch<AlertView>(
    `/api/v1/alerts/${encodeURIComponent(alertId)}/resolve`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}
