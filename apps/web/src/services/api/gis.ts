import { apiFetch } from "@/services/api/client";
import type { CityId } from "@/services/api/commandCentre";
import type { EnvironmentalOverviewResponse } from "@/services/api/environment";

export interface WaterwayCorridor {
  id: string;
  name: string;
  city: CityId;
  coordinates: [number, number][];
  is_demonstration: boolean;
}

export interface GisBoomLocation {
  id: string;
  city: CityId;
  name: string;
  waterway: string;
  lat: number;
  lng: number;
  installation_status: string;
  operational_status: string;
  latest_fill_estimate_pct: number | null;
  is_demonstration: boolean;
  updated_at: string;
}

export interface GisCollectionPoint {
  id: string;
  city: CityId;
  boom_id: string | null;
  label: string;
  lat: number;
  lng: number;
  collected_at: string;
  verified_quantity_kg: number | null;
  waste_category: string;
  status: string;
  is_demonstration: boolean;
  notes: string;
}

export interface GisRestrictedZone {
  id: string;
  city: CityId;
  name: string;
  zone_type: string;
  center_lat: number;
  center_lng: number;
  radius_m: number;
  rejection_reason: string;
  active: boolean;
  is_demonstration: boolean;
  created_at: string;
}

export interface GisDestination {
  id: string;
  city: CityId;
  name: string;
  facility_type: string;
  accepted_categories: string[];
  min_batch_kg: number;
  max_batch_kg: number;
  lat: number;
  lng: number;
  operational: boolean;
  is_demonstration: boolean;
  notes: string;
}

export interface GisVehicle {
  id: string;
  city: CityId;
  label: string;
  gps_connected: boolean;
  lat: number;
  lng: number;
  last_gps_update: string | null;
  status: string;
  assigned_collection_id: string | null;
  assigned_destination_id: string | null;
  is_simulated_position: boolean;
  updated_at: string;
}

export interface RouteCandidateEvaluation {
  destination: GisDestination;
  eligible: boolean;
  exclusion_reason: string | null;
  distance_km: number | null;
  duration_min: number | null;
  routing_engine: string | null;
  avoided_restricted_zones: string[];
  geometry_latlng: [number, number][];
}

export interface RouteRecommendationResponse {
  collection: GisCollectionPoint;
  recommended_destination: GisDestination | null;
  selected_candidate: RouteCandidateEvaluation | null;
  alternatives: RouteCandidateEvaluation[];
  decision_explanation: string;
  auto_dispatched: boolean;
  advisory_note: string;
  routing_notice: string | null;
}

export interface GisWorkspaceResponse {
  city: CityId;
  city_label: string;
  center: [number, number];
  zoom: int_zoom;
  data_disclaimer: string;
  waterways: WaterwayCorridor[];
  booms: GisBoomLocation[];
  collection_points: GisCollectionPoint[];
  restricted_zones: GisRestrictedZone[];
  destinations: GisDestination[];
  vehicles: GisVehicle[];
  environment_overlay: EnvironmentalOverviewResponse;
}

type int_zoom = number;

export async function fetchGisWorkspace(city: CityId): Promise<GisWorkspaceResponse> {
  const { data } = await apiFetch<GisWorkspaceResponse>(
    `/api/v1/gis/workspace?city=${encodeURIComponent(city)}`,
    { timeoutMs: 12000 },
  );
  return data;
}

export async function createGisCollectionPoint(payload: {
  city: CityId;
  boom_id?: string | null;
  label: string;
  lat: number;
  lng: number;
  verified_quantity_kg?: number | null;
  waste_category: string;
  notes?: string;
}): Promise<GisCollectionPoint> {
  const { data } = await apiFetch<GisCollectionPoint>("/api/v1/gis/collections", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return data;
}

export async function updateGisBoom(
  boomId: string,
  payload: {
    operational_status?: string;
    installation_status?: string;
    latest_fill_estimate_pct?: number | null;
    lat?: number;
    lng?: number;
  },
): Promise<GisBoomLocation> {
  const { data } = await apiFetch<GisBoomLocation>(
    `/api/v1/gis/booms/${encodeURIComponent(boomId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function createGisRestrictedZone(payload: {
  city: CityId;
  name: string;
  center_lat: number;
  center_lng: number;
  radius_m: number;
  rejection_reason: string;
}): Promise<GisRestrictedZone> {
  const { data } = await apiFetch<GisRestrictedZone>("/api/v1/gis/restricted-zones", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return data;
}

export async function toggleGisRestrictedZone(
  zoneId: string,
  active: boolean,
): Promise<GisRestrictedZone> {
  const { data } = await apiFetch<GisRestrictedZone>(
    `/api/v1/gis/restricted-zones/${encodeURIComponent(zoneId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active }),
    },
  );
  return data;
}

export async function postGisVehicleGps(
  vehicleId: string,
  payload: {
    lat: number;
    lng: number;
    status: "gps_active" | "en_route" | "maintenance";
  },
): Promise<GisVehicle> {
  const { data } = await apiFetch<GisVehicle>(
    `/api/v1/gis/vehicles/${encodeURIComponent(vehicleId)}/gps`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function calculateSmartWasteRoute(payload: {
  collection_id: string;
  preferred_destination_id?: string | null;
}): Promise<RouteRecommendationResponse> {
  const { data } = await apiFetch<RouteRecommendationResponse>("/api/v1/gis/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    timeoutMs: 15000,
  });
  return data;
}
