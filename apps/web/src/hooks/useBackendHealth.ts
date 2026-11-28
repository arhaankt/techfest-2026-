"use client";

import { useCallback, useEffect, useState } from "react";
import { getApiBaseUrl } from "@/services/api/client";
import {
  fetchBackendHealth,
  type HealthCheckSnapshot,
} from "@/services/api/health";

const DEFAULT_ENDPOINT = `${getApiBaseUrl()}/api/v1/health`;

export function useBackendHealth() {
  const [snapshot, setSnapshot] = useState<HealthCheckSnapshot>({
    state: "checking",
    endpoint: DEFAULT_ENDPOINT,
    data: null,
    latencyMs: null,
    errorMessage: null,
    checkedAt: null,
  });

  const refresh = useCallback(async () => {
    setSnapshot((prev) => ({
      ...prev,
      state: "checking",
      errorMessage: null,
    }));

    try {
      const { health, latencyMs, endpoint } = await fetchBackendHealth();
      setSnapshot({
        state: health.status === "ok" ? "online" : "degraded",
        endpoint,
        data: health,
        latencyMs,
        errorMessage: null,
        checkedAt: new Date().toISOString(),
      });
    } catch (error) {
      const message =
        error instanceof Error
          ? error.name === "AbortError"
            ? "Health check timed out"
            : error.message
          : "Unable to reach backend API";

      setSnapshot({
        state: "offline",
        endpoint: DEFAULT_ENDPOINT,
        data: null,
        latencyMs: null,
        errorMessage: message,
        checkedAt: new Date().toISOString(),
      });
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { snapshot, refresh };
}
