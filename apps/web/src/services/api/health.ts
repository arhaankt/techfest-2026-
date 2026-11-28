import { apiFetch, getApiBaseUrl } from "@/services/api/client";

export interface DatabaseHealth {
  backend: "sqlite" | "postgresql" | "other";
  status: string;
}

export interface BackendHealth {
  status: "ok" | "degraded";
  service: string;
  organization: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
  timestamp: string;
}

export interface HealthCheckSnapshot {
  state: "checking" | "online" | "degraded" | "offline";
  endpoint: string;
  data: BackendHealth | null;
  latencyMs: number | null;
  errorMessage: string | null;
  checkedAt: string | null;
}

export async function fetchBackendHealth(): Promise<{
  health: BackendHealth;
  latencyMs: number;
  endpoint: string;
}> {
  const path = "/api/v1/health";
  const endpoint = `${getApiBaseUrl()}${path}`;
  const { data, latencyMs } = await apiFetch<BackendHealth>(path);
  return { health: data, latencyMs, endpoint };
}
