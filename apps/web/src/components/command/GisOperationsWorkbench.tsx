"use client";

import { useState, type FormEvent } from "react";
import type { CityId } from "@/services/api/commandCentre";
import type {
  GisWorkspaceResponse,
  RouteRecommendationResponse,
} from "@/services/api/gis";

interface GisOperationsWorkbenchProps {
  city: CityId;
  workspace: GisWorkspaceResponse;
  routeResult: RouteRecommendationResponse | null;
  routing: boolean;
  selectedCollectionId: string;
  onSelectCollectionId: (id: string) => void;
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

type WorkbenchTab = "routing" | "booms" | "collections" | "zones" | "vehicles";

export function GisOperationsWorkbench({
  city,
  workspace,
  routeResult,
  routing,
  selectedCollectionId,
  onSelectCollectionId,
  onComputeRoute,
  onAddCollection,
  onPatchBoom,
  onAddRestrictedZone,
  onToggleRestrictedZone,
  onSendVehicleGps,
}: GisOperationsWorkbenchProps) {
  const [tab, setTab] = useState<WorkbenchTab>("routing");
  const [preferredDestId, setPreferredDestId] = useState<string>("");

  // Collection creation state
  const [colLabel, setColLabel] = useState("");
  const [colBoomId, setColBoomId] = useState(workspace.booms[0]?.id ?? "");
  const [colCategory, setColCategory] = useState("MLP / Film");
  const [colQty, setColQty] = useState("350");
  const [colLat, setColLat] = useState(String(workspace.center[0]));
  const [colLng, setColLng] = useState(String(workspace.center[1]));

  // Restricted zone creation state
  const [zoneName, setZoneName] = useState("");
  const [zoneLat, setZoneLat] = useState(String(workspace.center[0]));
  const [zoneLng, setZoneLng] = useState(String(workspace.center[1]));
  const [zoneRadius, setZoneRadius] = useState("650");
  const [zoneReason, setZoneReason] = useState("");

  // GPS test ping state
  const [gpsLat, setGpsLat] = useState(String(workspace.center[0]));
  const [gpsLng, setGpsLng] = useState(String(workspace.center[1]));

  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handleRouteSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedCollectionId) return;
    setStatusMsg(null);
    await onComputeRoute(selectedCollectionId, preferredDestId || null);
  };

  const handleCreateCollection = async (e: FormEvent) => {
    e.preventDefault();
    if (!colLabel.trim()) return;
    setStatusMsg(null);
    await onAddCollection({
      boom_id: colBoomId || null,
      label: colLabel.trim(),
      lat: Number(colLat),
      lng: Number(colLng),
      verified_quantity_kg: colQty.trim() ? Number(colQty) : null,
      waste_category: colCategory,
    });
    setColLabel("");
    setStatusMsg("Collection point saved to SQLite GIS registry.");
  };

  const handleCreateZone = async (e: FormEvent) => {
    e.preventDefault();
    if (!zoneName.trim() || !zoneReason.trim()) return;
    setStatusMsg(null);
    await onAddRestrictedZone({
      name: zoneName.trim(),
      center_lat: Number(zoneLat),
      center_lng: Number(zoneLng),
      radius_m: Number(zoneRadius) || 650,
      rejection_reason: zoneReason.trim(),
    });
    setZoneName("");
    setZoneReason("");
    setStatusMsg("Restricted MRF rejection zone added to map.");
  };

  return (
    <div className="space-y-4 rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20">
      {/* Workbench Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { id: "routing", label: "Smart Route Planner" },
              { id: "booms", label: `Booms (${workspace.booms.length})` },
              { id: "collections", label: `Collections (${workspace.collection_points.length})` },
              { id: "zones", label: `Restricted Zones (${workspace.restricted_zones.length})` },
              { id: "vehicles", label: `Vehicles & GPS (${workspace.vehicles.length})` },
            ] as { id: WorkbenchTab; label: string }[]
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                tab === item.id
                  ? "border-cyan-400/40 bg-cyan-500/15 text-cyan-200"
                  : "border-slate-800 bg-[#0B1120] text-slate-400 hover:text-slate-200"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <span className="font-mono text-[11px] text-slate-400">
          Basin: {city.toUpperCase()}
        </span>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-teal-400/30 bg-teal-950/30 px-3.5 py-2 text-xs text-teal-200">
          {statusMsg}
        </div>
      )}

      {/* TAB 1: SMART ROUTE PLANNER */}
      {tab === "routing" && (
        <div className="grid gap-5 lg:grid-cols-[0.95fr_1.25fr]">
          <form
            onSubmit={handleRouteSubmit}
            className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4"
          >
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Origin Collection Point
              </label>
              <select
                value={selectedCollectionId}
                onChange={(e) => onSelectCollectionId(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-100"
              >
                {workspace.collection_points.map((col) => (
                  <option key={col.id} value={col.id}>
                    {col.id} — {col.label} ({col.waste_category})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Destination Selection (Optional Override)
              </label>
              <select
                value={preferredDestId}
                onChange={(e) => setPreferredDestId(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-100"
              >
                <option value="">Auto-select optimal compatible destination</option>
                {workspace.destinations.map((dst) => (
                  <option key={dst.id} value={dst.id}>
                    {dst.name} ({dst.facility_type.replace(/_/g, " ")})
                  </option>
                ))}
              </select>
            </div>

            <button
              type="submit"
              disabled={routing || !selectedCollectionId}
              className="w-full rounded-xl border border-teal-400/40 bg-teal-500/15 px-4 py-2.5 text-xs font-semibold text-teal-100 transition hover:bg-teal-500/25 disabled:opacity-50"
            >
              {routing
                ? "Calculating OSRM / Avoidance Route..."
                : "Calculate Smart Route Recommendation"}
            </button>

            <p className="text-[11px] text-slate-400">
              Evaluates waste category, batch mass, active Mechanical MRF rejection zones, and road distance via OSRM (with geodesic fallback if offline). Never auto-dispatches trucks.
            </p>
          </form>

          <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4">
            {!routeResult ? (
              <div className="flex h-full min-h-[160px] items-center justify-center text-center text-xs text-slate-400">
                Select a collection point and click Calculate Smart Route Recommendation to visualize the road route and decision rationale.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                  <span className="text-xs font-semibold text-teal-300">
                    {routeResult.recommended_destination
                      ? `Recommended: ${routeResult.recommended_destination.name}`
                      : "No Eligible Destination Found"}
                  </span>
                  {routeResult.selected_candidate && (
                    <span className="font-mono text-xs text-cyan-300">
                      {routeResult.selected_candidate.distance_km} km ·{" "}
                      {routeResult.selected_candidate.duration_min} min
                    </span>
                  )}
                </div>

                <p className="text-xs leading-relaxed text-slate-200">
                  {routeResult.decision_explanation}
                </p>

                {routeResult.routing_notice && (
                  <p className="rounded-lg border border-amber-400/30 bg-amber-950/25 px-3 py-1.5 text-[11px] text-amber-200">
                    {routeResult.routing_notice}
                  </p>
                )}

                <div className="rounded-lg border border-cyan-400/25 bg-cyan-950/25 px-3 py-2 text-[11px] font-medium text-cyan-200">
                  {routeResult.advisory_note}
                </div>

                {routeResult.alternatives.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Alternative & Excluded Destinations
                    </p>
                    {routeResult.alternatives.map((alt) => (
                      <div
                        key={alt.destination.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#0F172A] px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-medium text-slate-200">
                            {alt.destination.name}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            {alt.eligible
                              ? `${alt.distance_km} km · ${alt.duration_min} min`
                              : alt.exclusion_reason}
                          </p>
                        </div>
                        {alt.eligible && (
                          <button
                            type="button"
                            onClick={() =>
                              void onComputeRoute(
                                routeResult.collection.id,
                                alt.destination.id,
                              )
                            }
                            className="rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/20"
                          >
                            Select Route
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: BOOM MANAGEMENT */}
      {tab === "booms" && (
        <div className="grid gap-3 md:grid-cols-2">
          {workspace.booms.map((boom) => (
            <div
              key={boom.id}
              className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-cyan-300">
                  {boom.id} · {boom.waterway}
                </span>
                <span className="rounded-full border border-slate-700 bg-[#0F172A] px-2 py-0.5 font-mono text-[10px] text-slate-300">
                  {boom.is_demonstration ? "Demo Coords" : "Verified"}
                </span>
              </div>
              <p className="font-medium text-slate-100">{boom.name}</p>
              <p className="font-mono text-[11px] text-slate-400">
                {boom.lat.toFixed(4)}°, {boom.lng.toFixed(4)}° · Fill:{" "}
                {boom.latest_fill_estimate_pct !== null
                  ? `${boom.latest_fill_estimate_pct.toFixed(1)}%`
                  : "Unmeasured"}
              </p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {(["nominal", "elevated", "critical", "offline"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => void onPatchBoom(boom.id, { operational_status: st })}
                    className={`rounded-lg border px-2 py-1 text-[10px] font-semibold uppercase ${
                      boom.operational_status === st
                        ? "border-cyan-400/50 bg-cyan-500/20 text-cyan-200"
                        : "border-slate-800 bg-[#0F172A] text-slate-400"
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 3: COLLECTION POINTS */}
      {tab === "collections" && (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.1fr]">
          <form
            onSubmit={handleCreateCollection}
            className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4 text-xs"
          >
            <p className="font-semibold text-slate-100">Register Collection Point</p>
            <input
              type="text"
              required
              value={colLabel}
              onChange={(e) => setColLabel(e.target.value)}
              placeholder="Location label (e.g. Mithi Staging Pad B)"
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100"
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={colBoomId}
                onChange={(e) => setColBoomId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-slate-100"
              >
                {workspace.booms.map((b) => (
                  <option key={b.id} value={b.id}>
                    Boom {b.id}
                  </option>
                ))}
              </select>
              <select
                value={colCategory}
                onChange={(e) => setColCategory(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-slate-100"
              >
                <option value="MLP / Film">MLP / Film</option>
                <option value="Mixed Plastics">Mixed Plastics</option>
                <option value="PET">PET</option>
                <option value="HDPE">HDPE</option>
                <option value="Silted Debris">Silted Debris</option>
              </select>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <input
                type="number"
                step="0.0001"
                value={colLat}
                onChange={(e) => setColLat(e.target.value)}
                placeholder="Lat"
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
              <input
                type="number"
                step="0.0001"
                value={colLng}
                onChange={(e) => setColLng(e.target.value)}
                placeholder="Lng"
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
              <input
                type="number"
                step="1"
                value={colQty}
                onChange={(e) => setColQty(e.target.value)}
                placeholder="kg (opt)"
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg border border-cyan-400/40 bg-cyan-500/15 py-2 font-semibold text-cyan-100 hover:bg-cyan-500/25"
            >
              Add Collection Point
            </button>
          </form>

          <div className="space-y-2">
            {workspace.collection_points.map((col) => (
              <div
                key={col.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3 text-xs"
              >
                <div>
                  <p className="font-semibold text-amber-300">
                    {col.id} · {col.label}
                  </p>
                  <p className="text-slate-300">
                    {col.waste_category} ·{" "}
                    {col.verified_quantity_kg !== null
                      ? `${col.verified_quantity_kg} kg`
                      : "Quantity unverified"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    onSelectCollectionId(col.id);
                    setTab("routing");
                    void onComputeRoute(col.id, null);
                  }}
                  className="rounded-lg border border-teal-400/35 bg-teal-500/15 px-3 py-1.5 font-semibold text-teal-200 hover:bg-teal-500/25"
                >
                  Plan Route →
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: RESTRICTED ZONES */}
      {tab === "zones" && (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.1fr]">
          <form
            onSubmit={handleCreateZone}
            className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4 text-xs"
          >
            <p className="font-semibold text-rose-200">Add Restricted / MRF Rejection Zone</p>
            <input
              type="text"
              required
              value={zoneName}
              onChange={(e) => setZoneName(e.target.value)}
              placeholder="Zone name"
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100"
            />
            <div className="grid grid-cols-3 gap-2">
              <input
                type="number"
                step="0.0001"
                value={zoneLat}
                onChange={(e) => setZoneLat(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
              <input
                type="number"
                step="0.0001"
                value={zoneLng}
                onChange={(e) => setZoneLng(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
              <input
                type="number"
                step="50"
                value={zoneRadius}
                onChange={(e) => setZoneRadius(e.target.value)}
                placeholder="Radius m"
                className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
            </div>
            <input
              type="text"
              required
              value={zoneReason}
              onChange={(e) => setZoneReason(e.target.value)}
              placeholder="Rejection reason (e.g. High moisture / silted film)"
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100"
            />
            <button
              type="submit"
              className="w-full rounded-lg border border-rose-400/40 bg-rose-500/15 py-2 font-semibold text-rose-100 hover:bg-rose-500/25"
            >
              Add Restricted Zone
            </button>
          </form>

          <div className="space-y-2">
            {workspace.restricted_zones.map((z) => (
              <div
                key={z.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3 text-xs"
              >
                <div>
                  <p className="font-semibold text-rose-300">{z.name}</p>
                  <p className="mt-0.5 text-slate-300">{z.rejection_reason}</p>
                  <p className="mt-1 font-mono text-[10px] text-slate-500">
                    Radius {z.radius_m}m · {z.is_demonstration ? "Demonstration" : "Admin"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void onToggleRestrictedZone(z.id, !z.active)}
                  className={`shrink-0 rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${
                    z.active
                      ? "border-rose-400/40 bg-rose-500/20 text-rose-200"
                      : "border-slate-700 bg-[#0F172A] text-slate-400"
                  }`}
                >
                  {z.active ? "Active" : "Disabled"}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 5: VEHICLES & GPS */}
      {tab === "vehicles" && (
        <div className="space-y-3">
          {workspace.vehicles.map((veh) => (
            <div
              key={veh.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5 text-xs"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-slate-100">
                    {veh.id}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                      veh.gps_connected
                        ? "border-teal-400/35 bg-teal-500/15 text-teal-200"
                        : "border-amber-400/35 bg-amber-500/15 text-amber-200"
                    }`}
                  >
                    {veh.gps_connected ? "Live GPS" : "Simulated Position (No GPS)"}
                  </span>
                </div>
                <p className="mt-1 text-slate-300">{veh.label}</p>
                <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                  {veh.lat.toFixed(4)}°, {veh.lng.toFixed(4)}° · Last GPS:{" "}
                  {veh.last_gps_update ?? "Never"}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="number"
                  step="0.0001"
                  value={gpsLat}
                  onChange={(e) => setGpsLat(e.target.value)}
                  aria-label="GPS Latitude"
                  className="w-24 rounded-lg border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-[11px] text-slate-100"
                />
                <input
                  type="number"
                  step="0.0001"
                  value={gpsLng}
                  onChange={(e) => setGpsLng(e.target.value)}
                  aria-label="GPS Longitude"
                  className="w-24 rounded-lg border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-[11px] text-slate-100"
                />
                <button
                  type="button"
                  onClick={() =>
                    void onSendVehicleGps(veh.id, {
                      lat: Number(gpsLat),
                      lng: Number(gpsLng),
                      status: "gps_active",
                    })
                  }
                  className="rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  Ingest GPS Ping
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
