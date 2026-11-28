"use client";

import { useEffect, useMemo } from "react";
import L from "leaflet";
import {
  Circle,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";
import type { CityId } from "@/services/api/commandCentre";
import type {
  GisBoomLocation,
  GisCollectionPoint,
  GisDestination,
  GisRestrictedZone,
  GisVehicle,
  RouteRecommendationResponse,
  WaterwayCorridor,
} from "@/services/api/gis";

export interface GisLayerVisibility {
  waterways: boolean;
  booms: boolean;
  collections: boolean;
  restrictedZones: boolean;
  destinations: boolean;
  vehicles: boolean;
  route: boolean;
  environment: boolean;
}

interface LeafletBoomCanvasProps {
  city: CityId;
  center: [number, number];
  zoom: number;
  waterways: WaterwayCorridor[];
  booms: GisBoomLocation[];
  collections: GisCollectionPoint[];
  restrictedZones: GisRestrictedZone[];
  destinations: GisDestination[];
  vehicles: GisVehicle[];
  routeResult: RouteRecommendationResponse | null;
  envRiskScore: number;
  envRiskCategory: string;
  selectedBoomId: string | null;
  onSelectBoom: (boomId: string) => void;
  onSelectCollectionForRoute?: (collectionId: string) => void;
  layers: GisLayerVisibility;
  heightClass?: string;
}

function MapViewportSync({ center, zoom }: { center: [number, number]; zoom: number }) {
  const map = useMap();
  useEffect(() => {
    map.setView(center, zoom, { animate: true });
  }, [map, center, zoom]);
  return null;
}

function makePillIcon(label: string, borderColor: string, dotColor: string, highlighted = false) {
  return L.divIcon({
    className: "tideloop-gis-marker",
    html: `<div style="
      display:inline-flex;
      align-items:center;
      gap:5px;
      padding:3px 8px;
      border-radius:9999px;
      background:#0B1120;
      border:2px solid ${highlighted ? "#22D3EE" : borderColor};
      color:#F8FAFC;
      font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
      font-size:10px;
      font-weight:700;
      box-shadow:0 4px 12px rgba(0,0,0,0.65);
      white-space:nowrap;
    ">
      <span style="width:7px;height:7px;border-radius:9999px;background:${dotColor};display:inline-block;"></span>
      <span>${label}</span>
    </div>`,
    iconSize: [72, 24],
    iconAnchor: [36, 12],
  });
}

function getBoomColor(status: string): string {
  if (status === "critical") return "#fb7185";
  if (status === "elevated") return "#fbbf24";
  if (status === "offline") return "#94a3b8";
  return "#2dd4bf";
}

export default function LeafletBoomCanvas({
  city,
  center,
  zoom,
  waterways,
  booms,
  collections,
  restrictedZones,
  destinations,
  vehicles,
  routeResult,
  envRiskScore,
  envRiskCategory,
  selectedBoomId,
  onSelectBoom,
  onSelectCollectionForRoute,
  layers,
  heightClass = "h-[380px]",
}: LeafletBoomCanvasProps) {
  const routeGeom = useMemo(
    () => routeResult?.selected_candidate?.geometry_latlng ?? [],
    [routeResult],
  );

  return (
    <div
      className={`tideloop-leaflet-container w-full overflow-hidden rounded-xl border border-slate-800 ${heightClass}`}
    >
      <MapContainer
        key={city}
        center={center}
        zoom={zoom}
        scrollWheelZoom={true}
        className="h-full w-full"
      >
        <MapViewportSync center={center} zoom={zoom} />
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={18}
        />

        {/* Waterways */}
        {layers.waterways &&
          waterways.map((ww) => (
            <Polyline
              key={ww.id}
              positions={ww.coordinates}
              pathOptions={{
                color: "#22d3ee",
                weight: 4,
                opacity: 0.65,
                dashArray: "8 6",
              }}
            >
              <Popup>
                <div className="text-xs">
                  <p className="font-semibold text-cyan-300">{ww.name}</p>
                  <p className="text-slate-300">Reference waterway corridor</p>
                </div>
              </Popup>
            </Polyline>
          ))}

        {/* Environmental High-Risk Overlay Circles around Booms */}
        {layers.environment &&
          envRiskScore >= 50 &&
          booms.map((b) => (
            <Circle
              key={`env-${b.id}`}
              center={[b.lat, b.lng]}
              radius={envRiskScore >= 75 ? 950 : 650}
              pathOptions={{
                color: envRiskScore >= 75 ? "#f59e0b" : "#38bdf8",
                weight: 1.5,
                dashArray: "4 4",
                fillColor: envRiskScore >= 75 ? "#f59e0b" : "#38bdf8",
                fillOpacity: 0.12,
              }}
            >
              <Popup>
                <div className="text-xs">
                  <p className="font-semibold text-amber-300">
                    Environmental Stress Zone ({envRiskCategory})
                  </p>
                  <p className="text-slate-300">
                    Stage 4 Basin Risk: {envRiskScore}/100 around {b.id}
                  </p>
                </div>
              </Popup>
            </Circle>
          ))}

        {/* Restricted Processing / Mechanical MRF Rejection Zones (Red) */}
        {layers.restrictedZones &&
          restrictedZones
            .filter((z) => z.active)
            .map((zone) => (
              <Circle
                key={zone.id}
                center={[zone.center_lat, zone.center_lng]}
                radius={zone.radius_m}
                pathOptions={{
                  color: "#fb7185",
                  weight: 2,
                  fillColor: "#e11d48",
                  fillOpacity: 0.24,
                }}
              >
                <Popup>
                  <div className="max-w-[230px] space-y-1 text-xs">
                    <p className="font-semibold text-rose-300">{zone.name}</p>
                    <p className="text-slate-200">{zone.rejection_reason}</p>
                    <p className="font-mono text-[10px] text-slate-400">
                      Radius: {zone.radius_m}m ·{" "}
                      {zone.is_demonstration ? "Demonstration Zone" : "Verified"}
                    </p>
                  </div>
                </Popup>
              </Circle>
            ))}

        {/* Recommended Smart Route Geometry */}
        {layers.route && routeGeom.length >= 2 && (
          <Polyline
            positions={routeGeom}
            pathOptions={{
              color: "#2dd4bf",
              weight: 5,
              opacity: 0.92,
            }}
          >
            <Popup>
              <div className="max-w-[240px] space-y-1 text-xs">
                <p className="font-semibold text-teal-300">
                  Recommended Route → {routeResult?.recommended_destination?.name}
                </p>
                <p className="font-mono text-slate-200">
                  {routeResult?.selected_candidate?.distance_km} km ·{" "}
                  {routeResult?.selected_candidate?.duration_min} min
                </p>
                <p className="text-[11px] text-slate-400">
                  Engine: {routeResult?.selected_candidate?.routing_engine}
                </p>
              </div>
            </Popup>
          </Polyline>
        )}

        {/* Boom Monitoring Markers */}
        {layers.booms &&
          booms.map((boom) => {
            const color = getBoomColor(boom.operational_status);
            return (
              <Marker
                key={boom.id}
                position={[boom.lat, boom.lng]}
                icon={makePillIcon(boom.id, color, color, selectedBoomId === boom.id)}
                eventHandlers={{
                  click: () => onSelectBoom(boom.id),
                }}
              >
                <Popup>
                  <div className="min-w-[200px] space-y-1 text-xs">
                    <p className="font-semibold text-cyan-300">
                      {boom.id} · {boom.waterway}
                    </p>
                    <p className="text-slate-100">{boom.name}</p>
                    <p className="text-slate-300">
                      Install: <span className="font-mono">{boom.installation_status}</span>
                    </p>
                    <p className="text-slate-300">
                      Ops Status: <span className="font-mono">{boom.operational_status}</span>
                    </p>
                    <p className="text-slate-300">
                      Fill Est.:{" "}
                      <span className="font-mono">
                        {boom.latest_fill_estimate_pct !== null
                          ? `${boom.latest_fill_estimate_pct.toFixed(1)}%`
                          : "Unmeasured"}
                      </span>
                    </p>
                  </div>
                </Popup>
              </Marker>
            );
          })}

        {/* Waste Collection Points */}
        {layers.collections &&
          collections.map((col) => (
            <Marker
              key={col.id}
              position={[col.lat, col.lng]}
              icon={makePillIcon("COL", "#f59e0b", "#fbbf24")}
            >
              <Popup>
                <div className="min-w-[210px] space-y-1.5 text-xs">
                  <p className="font-semibold text-amber-300">{col.label}</p>
                  <p className="font-mono text-[10px] text-slate-400">{col.id}</p>
                  <p className="text-slate-200">
                    Category: <strong>{col.waste_category}</strong>
                  </p>
                  <p className="text-slate-300">
                    Qty:{" "}
                    {col.verified_quantity_kg !== null
                      ? `${col.verified_quantity_kg} kg (verified)`
                      : "Unverified"}
                  </p>
                  <p className="text-slate-400">Status: {col.status}</p>
                  {onSelectCollectionForRoute && (
                    <button
                      type="button"
                      onClick={() => onSelectCollectionForRoute(col.id)}
                      className="mt-1 w-full rounded bg-cyan-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-cyan-500"
                    >
                      Calculate Route from Here
                    </button>
                  )}
                </div>
              </Popup>
            </Marker>
          ))}

        {/* Processing Destinations (PWD Bitumen Plants / Paver Units) */}
        {layers.destinations &&
          destinations.map((dst) => (
            <Marker
              key={dst.id}
              position={[dst.lat, dst.lng]}
              icon={makePillIcon(
                dst.facility_type === "pwd_bitumen_plant" ? "PWD" : "PAV",
                "#a855f7",
                "#c084fc",
              )}
            >
              <Popup>
                <div className="max-w-[230px] space-y-1 text-xs">
                  <p className="font-semibold text-purple-300">{dst.name}</p>
                  <p className="font-mono text-[10px] text-slate-400">
                    {dst.facility_type.replace(/_/g, " ")} ·{" "}
                    {dst.is_demonstration ? "Demonstration Facility" : "Verified"}
                  </p>
                  <p className="text-slate-200">
                    Accepts: {dst.accepted_categories.join(", ")}
                  </p>
                  <p className="text-slate-400">
                    Batch: {dst.min_batch_kg}–{dst.max_batch_kg} kg
                  </p>
                </div>
              </Popup>
            </Marker>
          ))}

        {/* Vehicles (Simulated vs Live GPS) */}
        {layers.vehicles &&
          vehicles.map((veh) => (
            <Marker
              key={veh.id}
              position={[veh.lat, veh.lng]}
              icon={makePillIcon(
                veh.gps_connected ? "GPS" : "SIM-TRK",
                veh.gps_connected ? "#14b8a6" : "#64748b",
                veh.gps_connected ? "#2dd4bf" : "#94a3b8",
              )}
            >
              <Popup>
                <div className="min-w-[200px] space-y-1 text-xs">
                  <p className="font-semibold text-slate-100">{veh.label}</p>
                  <p className="font-mono text-[10px] text-slate-400">{veh.id}</p>
                  <p className="text-slate-300">
                    GPS:{" "}
                    <strong className={veh.gps_connected ? "text-teal-300" : "text-amber-300"}>
                      {veh.gps_connected ? "Connected (Live)" : "Not Connected (Simulated Position)"}
                    </strong>
                  </p>
                  <p className="text-slate-400">Status: {veh.status}</p>
                </div>
              </Popup>
            </Marker>
          ))}
      </MapContainer>
    </div>
  );
}
