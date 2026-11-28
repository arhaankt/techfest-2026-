"use client";

import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import {
  calculateSmartWasteRoute,
  createGisCollectionPoint,
  createGisRestrictedZone,
  fetchGisWorkspace,
  postGisVehicleGps,
  toggleGisRestrictedZone,
  updateGisBoom,
  type GisWorkspaceResponse,
  type RouteRecommendationResponse,
} from "@/services/api/gis";

export function useGisWorkspace(city: CityId) {
  const [workspace, setWorkspace] = useState<GisWorkspaceResponse | null>(null);
  const [routeResult, setRouteResult] = useState<RouteRecommendationResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [routing, setRouting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchGisWorkspace(city);
      setWorkspace(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load FastAPI GIS workspace.",
      );
    } finally {
      setLoading(false);
    }
  }, [city]);

  useEffect(() => {
    setRouteResult(null);
    void refresh();
  }, [refresh]);

  const computeRoute = useCallback(
    async (collectionId: string, preferredDestinationId?: string | null) => {
      setRouting(true);
      setError(null);
      try {
        const res = await calculateSmartWasteRoute({
          collection_id: collectionId,
          preferred_destination_id: preferredDestinationId ?? null,
        });
        setRouteResult(res);
        return res;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Route calculation failed.");
        return null;
      } finally {
        setRouting(false);
      }
    },
    [],
  );

  const addCollection = useCallback(
    async (payload: {
      boom_id?: string | null;
      label: string;
      lat: number;
      lng: number;
      verified_quantity_kg?: number | null;
      waste_category: string;
      notes?: string;
    }) => {
      const created = await createGisCollectionPoint({ ...payload, city });
      await refresh();
      return created;
    },
    [city, refresh],
  );

  const patchBoom = useCallback(
    async (
      boomId: string,
      payload: {
        operational_status?: string;
        installation_status?: string;
        latest_fill_estimate_pct?: number | null;
      },
    ) => {
      const updated = await updateGisBoom(boomId, payload);
      await refresh();
      return updated;
    },
    [refresh],
  );

  const addRestrictedZone = useCallback(
    async (payload: {
      name: string;
      center_lat: number;
      center_lng: number;
      radius_m: number;
      rejection_reason: string;
    }) => {
      const created = await createGisRestrictedZone({ ...payload, city });
      await refresh();
      return created;
    },
    [city, refresh],
  );

  const toggleRestrictedZone = useCallback(
    async (zoneId: string, active: boolean) => {
      const updated = await toggleGisRestrictedZone(zoneId, active);
      await refresh();
      return updated;
    },
    [refresh],
  );

  const sendVehicleGps = useCallback(
    async (
      vehicleId: string,
      payload: {
        lat: number;
        lng: number;
        status: "gps_active" | "en_route" | "maintenance";
      },
    ) => {
      const updated = await postGisVehicleGps(vehicleId, payload);
      await refresh();
      return updated;
    },
    [refresh],
  );

  return {
    workspace,
    routeResult,
    loading,
    routing,
    error,
    refresh,
    computeRoute,
    addCollection,
    patchBoom,
    addRestrictedZone,
    toggleRestrictedZone,
    sendVehicleGps,
  };
}
