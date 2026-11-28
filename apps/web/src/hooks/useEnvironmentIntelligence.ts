"use client";

import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import {
  fetchEnvironmentOverview,
  updateEnvironmentSimulation,
  type EnvironmentalOverviewResponse,
  type SimulationUpdatePayload,
} from "@/services/api/environment";

export function useEnvironmentIntelligence(city: CityId) {
  const [overview, setOverview] = useState<EnvironmentalOverviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingSim, setUpdatingSim] = useState<boolean>(false);

  const refresh = useCallback(
    async (forceWeatherRefresh = false) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchEnvironmentOverview(city, forceWeatherRefresh);
        setOverview(res);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Unable to reach FastAPI environmental intelligence endpoints.",
        );
      } finally {
        setLoading(false);
      }
    },
    [city],
  );

  useEffect(() => {
    void refresh(false);
  }, [refresh]);

  const applySimulation = useCallback(
    async (payload: SimulationUpdatePayload) => {
      setUpdatingSim(true);
      setError(null);
      try {
        const updated = await updateEnvironmentSimulation(payload);
        setOverview(updated);
        return updated;
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to update simulation controls.",
        );
        return null;
      } finally {
        setUpdatingSim(false);
      }
    },
    [],
  );

  return {
    overview,
    loading,
    updatingSim,
    error,
    refresh,
    applySimulation,
  };
}
