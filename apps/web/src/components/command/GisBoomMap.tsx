"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import type { BoomLocation, CityId } from "@/services/api/commandCentre";
import type { GisLayerVisibility } from "@/components/command/LeafletBoomCanvas";
import { GisOperationsWorkbench } from "@/components/command/GisOperationsWorkbench";
import type {
  GisWorkspaceResponse,
  RouteRecommendationResponse,
} from "@/services/api/gis";
import { MapPinIcon } from "@/components/ui/Icons";

const LeafletBoomCanvas = dynamic(
  () => import("@/components/command/LeafletBoomCanvas"),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[380px] w-full items-center justify-center rounded-xl border border-slate-800 bg-[#0B1120] font-mono text-xs text-slate-400">
        Loading React Leaflet + OpenStreetMap GIS layer...
      </div>
    ),
  },
);

interface GisBoomMapProps {
  city: CityId;
  cityLabel: string;
  fallbackBooms: BoomLocation[];
  workspace: GisWorkspaceResponse | null;
  routeResult: RouteRecommendationResponse | null;
  routing: boolean;
  selectedBoomId: string | null;
  onSelectBoom: (boomId: string) => void;
  expanded?: boolean;
  onOpenFullGis?: () => void;
  onComputeRoute: (collectionId: string, preferredDestId?: string | null) => Promise<unknown>;
  onAddCollection: (payload: {
    boom_id?: string | null;
    label: string;
    lat: number;
    lng: number;
    verified_quantity_kg?: number | null;
    waste_category: string;
    notes?: string;
  }) => Promise<unknown>;
  onPatchBoom: (
    boomId: string,
    payload: {
      operational_status?: string;
      installation_status?: string;
      latest_fill_estimate_pct?: number | null;
    },
  ) => Promise<unknown>;
  onAddRestrictedZone: (payload: {
    name: string;
    center_lat: number;
    center_lng: number;
    radius_m: number;
    rejection_reason: string;
  }) => Promise<unknown>;
  onToggleRestrictedZone: (zoneId: string, active: boolean) => Promise<unknown>;
  onSendVehicleGps: (
    vehicleId: string,
    payload: {
      lat: number;
      lng: number;
      status: "gps_active" | "en_route" | "maintenance";
    },
  ) => Promise<unknown>;
}

const DEFAULT_LAYERS: GisLayerVisibility = {
  waterways: true,
  booms: true,
  collections: true,
  restrictedZones: true,
  destinations: true,
  vehicles: true,
  route: true,
  environment: true,
};

export function GisBoomMap({
  city,
  cityLabel,
  fallbackBooms,
  workspace,
  routeResult,
  routing,
  selectedBoomId,
  onSelectBoom,
  expanded = false,
  onOpenFullGis,
  onComputeRoute,
  onAddCollection,
  onPatchBoom,
  onAddRestrictedZone,
  onToggleRestrictedZone,
  onSendVehicleGps,
}: GisBoomMapProps) {
  const [layers, setLayers] = useState<GisLayerVisibility>(DEFAULT_LAYERS);
  const [selectedCollectionId, setSelectedCollectionId] = useState<string>("");

  useEffect(() => {
    if (workspace?.collection_points.length) {
      setSelectedCollectionId((prev) =>
        workspace.collection_points.some((c) => c.id === prev)
          ? prev
          : workspace.collection_points[0].id,
      );
    }
  }, [workspace]);

  const toggleLayer = (key: keyof GisLayerVisibility) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const center: [number, number] = workspace?.center ??
    (city === "mumbai" ? [19.068, 72.848] : [26.928, 75.804]);
  const zoom = workspace?.zoom ?? (city === "mumbai" ? 11 : 12);

  const boomsToRender =
    workspace?.booms ??
    fallbackBooms.map((b) => ({
      id: b.id,
      city,
      name: b.name,
      waterway: b.waterway,
      lat: b.lat,
      lng: b.lng,
      installation_status: "demonstration_placeholder",
      operational_status: b.status,
      latest_fill_estimate_pct: null,
      is_demonstration: true,
      updated_at: "",
    }));

  const activeBoom =
    boomsToRender.find((b) => b.id === selectedBoomId) ?? boomsToRender[0] ?? null;
  const envOverlay = workspace?.environment_overlay ?? null;

  return (
    <div className="space-y-4">
      <section
        aria-label="Interactive GIS map and geospatial intelligence"
        className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
      >
        <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <MapPinIcon className="h-4 w-4 text-teal-300" />
              <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
                GIS Geospatial Intelligence & Routing
              </h2>
              <span className="rounded-full border border-teal-400/30 bg-teal-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-teal-200">
                React Leaflet · OpenStreetMap
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {cityLabel} · {workspace?.data_disclaimer ?? "Demonstration GIS coordinates & simulated vehicle positions shown until field hardware connects."}
            </p>
          </div>

          {!expanded && onOpenFullGis && (
            <button
              type="button"
              onClick={onOpenFullGis}
              className="rounded-xl border border-teal-400/35 bg-teal-500/15 px-3 py-1.5 text-xs font-semibold text-teal-200 transition hover:bg-teal-500/25"
            >
              Open Route Planner & GIS Layers →
            </button>
          )}
        </div>

        {/* Layer Visibility Controls */}
        <div className="mb-3 flex flex-wrap items-center gap-1.5">
          {(
            [
              { key: "waterways", label: "Waterways" },
              { key: "booms", label: "Booms" },
              { key: "collections", label: "Collections" },
              { key: "restrictedZones", label: "MRF Rejection Zones" },
              { key: "destinations", label: "Destinations" },
              { key: "vehicles", label: "Vehicles" },
              { key: "route", label: "Route" },
              { key: "environment", label: "Env Stress" },
            ] as { key: keyof GisLayerVisibility; label: string }[]
          ).map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => toggleLayer(item.key)}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                layers[item.key]
                  ? "border-cyan-400/40 bg-cyan-500/15 text-cyan-200"
                  : "border-slate-800 bg-[#0B1120] text-slate-500 hover:text-slate-300"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {/* Interactive Leaflet Map */}
        <LeafletBoomCanvas
          city={city}
          center={center}
          zoom={zoom}
          waterways={workspace?.waterways ?? []}
          booms={boomsToRender}
          collections={workspace?.collection_points ?? []}
          restrictedZones={workspace?.restricted_zones ?? []}
          destinations={workspace?.destinations ?? []}
          vehicles={workspace?.vehicles ?? []}
          routeResult={routeResult}
          envRiskScore={envOverlay?.risk.overall_score ?? 0}
          envRiskCategory={envOverlay?.risk.category ?? "LOW"}
          selectedBoomId={activeBoom?.id ?? null}
          onSelectBoom={onSelectBoom}
          onSelectCollectionForRoute={(colId) => {
            setSelectedCollectionId(colId);
            void onComputeRoute(colId, null);
          }}
          layers={layers}
          heightClass={expanded ? "h-[460px]" : "h-[360px]"}
        />

        {/* Map Legend & Environmental Overlay Strip */}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 px-3.5 py-2.5 text-[11px]">
          <div className="flex flex-wrap items-center gap-3 text-slate-300">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-teal-400" /> Boom Site
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-amber-400" /> Collection Point
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> MRF Rejection Zone
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-purple-400" /> PWD / Paver Facility
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 bg-teal-300" /> Recommended Route
            </span>
          </div>

          {envOverlay && (
            <div className="font-mono text-[10px] text-cyan-300">
              Env Risk: {envOverlay.risk.overall_score}/100 ({envOverlay.risk.category}) ·{" "}
              {envOverlay.weather.source} ·{" "}
              {new Date(envOverlay.weather.fetched_at).toLocaleTimeString()}
            </div>
          )}
        </div>

        {/* Selected Boom Quick Strip */}
        {activeBoom && (
          <div className="mt-3 grid gap-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <p className="font-mono text-[11px] font-semibold text-cyan-300">
                {activeBoom.id} · {activeBoom.waterway}
              </p>
              <p className="mt-0.5 text-sm font-medium text-slate-100">
                {activeBoom.name}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                {activeBoom.lat.toFixed(4)}° N, {activeBoom.lng.toFixed(4)}° E
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Ops Status
              </p>
              <p className="mt-1 font-mono text-sm font-semibold uppercase text-slate-100">
                {activeBoom.operational_status}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Fill Estimate
              </p>
              <p className="mt-1 font-mono text-sm font-semibold text-teal-300">
                {activeBoom.latest_fill_estimate_pct !== null
                  ? `${activeBoom.latest_fill_estimate_pct.toFixed(1)}%`
                  : "Unmeasured"}
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Full Operations & Smart Routing Workbench in Dedicated GIS View */}
      {expanded && workspace && (
        <GisOperationsWorkbench
          city={city}
          workspace={workspace}
          routeResult={routeResult}
          routing={routing}
          selectedCollectionId={selectedCollectionId}
          onSelectCollectionId={setSelectedCollectionId}
          onComputeRoute={onComputeRoute}
          onAddCollection={onAddCollection}
          onPatchBoom={onPatchBoom}
          onAddRestrictedZone={onAddRestrictedZone}
          onToggleRestrictedZone={onToggleRestrictedZone}
          onSendVehicleGps={onSendVehicleGps}
        />
      )}
    </div>
  );
}
