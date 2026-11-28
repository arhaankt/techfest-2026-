import { apiFetch } from "@/services/api/client";

export type CityId = "mumbai" | "jaipur";

export interface CameraFeed {
  id: string;
  label: string;
  sector: string;
  boom_id: string;
  status: "simulated-active" | "simulated-alert" | "simulated-standby";
  stream_note: string;
  visibility_pct: number;
  surface_debris_index: "Low" | "Moderate" | "High";
}

export interface BoomLocation {
  id: string;
  name: string;
  waterway: string;
  lat: number;
  lng: number;
  fill_pct: number;
  collected_kg: number;
  status: "nominal" | "elevated" | "critical";
  camera_id: string;
}

export interface ForecastPoint {
  horizon: string;
  risk_score: number;
  rainfall_mm_hr: number;
  flow_rate_label: string;
}

export interface ActivityItem {
  id: string;
  category: "alert" | "collection" | "system";
  severity: "info" | "warning" | "critical";
  title: string;
  detail: string;
  timestamp_label: string;
  boom_id?: string | null;
}

export interface EprLedgerEntry {
  batch_id: string;
  boom_id: string;
  polymer: string;
  mass_kg: number;
  destination: string;
  audit_status: "Simulated Verified" | "Simulated Pending";
  recorded_date: string;
}

export interface TidalContext {
  state: string;
  next_high_tide: string;
  tide_height_m: number;
}

export interface CommandCentreKpis {
  active_booms: number;
  total_booms: number;
  waste_collected_kg: number;
  average_boom_fill_pct: number;
  environmental_risk_score: number;
  environmental_risk_band: "Low" | "Moderate" | "High" | "Severe";
}

export interface CommandCentrePayload {
  simulated: boolean;
  disclaimer: string;
  city: CityId;
  city_label: string;
  region_type: "coastal" | "inland";
  monsoon_active: boolean;
  rainfall_mm_hr: number;
  tidal: TidalContext | null;
  kpis: CommandCentreKpis;
  cameras: CameraFeed[];
  booms: BoomLocation[];
  risk_forecast: ForecastPoint[];
  activity_feed: ActivityItem[];
  epr_ledger: EprLedgerEntry[];
}

export async function fetchCommandCentreSnapshot(
  city: CityId,
  monsoon: boolean,
): Promise<CommandCentrePayload> {
  const { data } = await apiFetch<CommandCentrePayload>(
    `/api/v1/command-centre?city=${encodeURIComponent(city)}&monsoon=${monsoon ? "true" : "false"}`,
  );
  return data;
}

function getRiskBand(score: number): CommandCentreKpis["environmental_risk_band"] {
  if (score < 35) return "Low";
  if (score < 60) return "Moderate";
  if (score < 80) return "High";
  return "Severe";
}

const SIMULATION_DISCLAIMER =
  "Simulated demonstration dataset. No live CCTV cameras, field sensors, or AI inference models are connected.";

/**
 * Local simulated mirror matching the FastAPI payload so controls remain
 * responsive even when the API server is offline during frontend-only preview.
 */
export function getLocalSimulatedSnapshot(
  city: CityId,
  monsoon: boolean,
): CommandCentrePayload {
  if (city === "jaipur") {
    const booms: BoomLocation[] = [
      {
        id: "J01",
        name: "Amanishah Nallah — Vidyadhar Weir",
        waterway: "Amanishah Nallah",
        lat: 26.9535,
        lng: 75.7745,
        fill_pct: monsoon ? 81 : 44,
        collected_kg: monsoon ? 520 : 280,
        status: monsoon ? "critical" : "nominal",
        camera_id: "CAM-J01",
      },
      {
        id: "J02",
        name: "Dravyavati River — Sodala Reach",
        waterway: "Dravyavati River",
        lat: 26.898,
        lng: 75.776,
        fill_pct: monsoon ? 76 : 41,
        collected_kg: monsoon ? 430 : 245,
        status: monsoon ? "elevated" : "nominal",
        camera_id: "CAM-J02",
      },
      {
        id: "J03",
        name: "Mansagar Lake — Jal Mahal Inlet",
        waterway: "Mansagar Basin",
        lat: 26.9532,
        lng: 75.8462,
        fill_pct: monsoon ? 74 : 36,
        collected_kg: monsoon ? 380 : 190,
        status: monsoon ? "elevated" : "nominal",
        camera_id: "CAM-J03",
      },
      {
        id: "J04",
        name: "Brahmapuri Stormwater Channel",
        waterway: "Brahmapuri Drain",
        lat: 26.9395,
        lng: 75.8215,
        fill_pct: monsoon ? 71 : 35,
        collected_kg: monsoon ? 310 : 145,
        status: monsoon ? "elevated" : "nominal",
        camera_id: "CAM-J04",
      },
    ];

    const riskScore = monsoon ? 72 : 24;
    return {
      simulated: true,
      disclaimer: SIMULATION_DISCLAIMER,
      city: "jaipur",
      city_label: "Jaipur Urban Drainage Basin",
      region_type: "inland",
      monsoon_active: monsoon,
      rainfall_mm_hr: monsoon ? 34.5 : 0.0,
      tidal: null,
      kpis: {
        active_booms: booms.length,
        total_booms: booms.length,
        waste_collected_kg: booms.reduce((sum, b) => sum + b.collected_kg, 0),
        average_boom_fill_pct: Math.round(
          booms.reduce((sum, b) => sum + b.fill_pct, 0) / booms.length,
        ),
        environmental_risk_score: riskScore,
        environmental_risk_band: getRiskBand(riskScore),
      },
      cameras: [
        {
          id: "CAM-J01",
          label: "Amanishah North Bridge",
          sector: "Sector J01 · Amanishah Nallah",
          boom_id: "J01",
          status: monsoon ? "simulated-alert" : "simulated-active",
          stream_note: "Simulated Feed · Stormwater Weir",
          visibility_pct: monsoon ? 72 : 96,
          surface_debris_index: monsoon ? "High" : "Low",
        },
        {
          id: "CAM-J02",
          label: "Dravyavati Sodala Span",
          sector: "Sector J02 · Dravyavati River",
          boom_id: "J02",
          status: "simulated-active",
          stream_note: "Simulated Feed · Urban Canal",
          visibility_pct: monsoon ? 75 : 95,
          surface_debris_index: monsoon ? "Moderate" : "Low",
        },
        {
          id: "CAM-J03",
          label: "Mansagar Inlet Gate",
          sector: "Sector J03 · Mansagar Basin",
          boom_id: "J03",
          status: "simulated-active",
          stream_note: "Simulated Feed · Lake Retention",
          visibility_pct: monsoon ? 78 : 97,
          surface_debris_index: monsoon ? "Moderate" : "Low",
        },
        {
          id: "CAM-J04",
          label: "Brahmapuri Culvert",
          sector: "Sector J04 · Brahmapuri Drain",
          boom_id: "J04",
          status: monsoon ? "simulated-active" : "simulated-standby",
          stream_note: "Simulated Feed · Flash Drain",
          visibility_pct: monsoon ? 70 : 92,
          surface_debris_index: monsoon ? "Moderate" : "Low",
        },
      ],
      booms,
      risk_forecast: monsoon
        ? [
            { horizon: "+1h", risk_score: 74, rainfall_mm_hr: 38.0, flow_rate_label: "Flash Runoff" },
            { horizon: "+2h", risk_score: 77, rainfall_mm_hr: 41.2, flow_rate_label: "Canal Crest" },
            { horizon: "+3h", risk_score: 65, rainfall_mm_hr: 22.0, flow_rate_label: "Draining" },
          ]
        : [
            { horizon: "+1h", risk_score: 24, rainfall_mm_hr: 0.0, flow_rate_label: "Dry Baseflow" },
            { horizon: "+2h", risk_score: 22, rainfall_mm_hr: 0.0, flow_rate_label: "Dry Baseflow" },
            { horizon: "+3h", risk_score: 25, rainfall_mm_hr: 0.4, flow_rate_label: "Dry Baseflow" },
          ],
      activity_feed: monsoon
        ? [
            {
              id: "ACT-J-MON-1",
              category: "alert",
              severity: "critical",
              title: "Flash Runoff Surge — Amanishah Nallah (J01)",
              detail: "Simulated stormwater inflow elevated boom fill to 81%; clearance crew alerted.",
              timestamp_label: "4m ago",
              boom_id: "J01",
            },
            {
              id: "ACT-J-MON-2",
              category: "alert",
              severity: "warning",
              title: "Dravyavati Canal Debris Spike (J02)",
              detail: "Simulated 34.5 mm/hr urban catchment runoff pushing floating solids downstream.",
              timestamp_label: "11m ago",
              boom_id: "J02",
            },
            {
              id: "ACT-J-3",
              category: "collection",
              severity: "info",
              title: "Simulated Lake Inlet Skim — J03",
              detail: "Recorded 380 kg intercepted before Mansagar Lake retention zone.",
              timestamp_label: "35m ago",
              boom_id: "J03",
            },
            {
              id: "ACT-J-4",
              category: "system",
              severity: "info",
              title: "Inland Monsoon Runoff Profile Active",
              detail: "Simulating urban flash-drainage hydrology (no tidal parameters applied).",
              timestamp_label: "Just now",
            },
          ]
        : [
            {
              id: "ACT-J-1",
              category: "collection",
              severity: "info",
              title: "Simulated Dry-Weather Skim — J01",
              detail: "280 kg municipal litter cleared from Amanishah Nallah retention weir.",
              timestamp_label: "22m ago",
              boom_id: "J01",
            },
            {
              id: "ACT-J-2",
              category: "system",
              severity: "info",
              title: "Dravyavati Corridor Telemetry Nominal",
              detail: "All four inland stormwater booms operating within dry-season baseline.",
              timestamp_label: "54m ago",
              boom_id: "J02",
            },
            {
              id: "ACT-J-3",
              category: "collection",
              severity: "info",
              title: "Mansagar Basin Barrier Check — J03",
              detail: "Simulated retention at 36% capacity; no overflow risk detected.",
              timestamp_label: "2h ago",
              boom_id: "J03",
            },
          ],
      epr_ledger: [
        {
          batch_id: "EPR-JAI-1104",
          boom_id: "J01",
          polymer: "PET / Packaging Film",
          mass_kg: monsoon ? 220 : 130,
          destination: "Vishwakarma Industrial MRF",
          audit_status: "Simulated Verified",
          recorded_date: "2026-11-28",
        },
        {
          batch_id: "EPR-JAI-1105",
          boom_id: "J02",
          polymer: "HDPE / Rigid Plastics",
          mass_kg: monsoon ? 175 : 110,
          destination: "Sitapura Circular Recycling Unit",
          audit_status: "Simulated Verified",
          recorded_date: "2026-11-28",
        },
        {
          batch_id: "EPR-JAI-1106",
          boom_id: "J03",
          polymer: "LDPE / Carry Bags",
          mass_kg: monsoon ? 140 : 85,
          destination: "Jaipur Municipal RDF Plant",
          audit_status: "Simulated Pending",
          recorded_date: "2026-11-28",
        },
      ],
    };
  }

  const booms: BoomLocation[] = [
    {
      id: "M01",
      name: "Mithi River — Vakola Outfall",
      waterway: "Mithi River",
      lat: 19.0715,
      lng: 72.8665,
      fill_pct: monsoon ? 89 : 62,
      collected_kg: monsoon ? 780 : 460,
      status: monsoon ? "critical" : "elevated",
      camera_id: "CAM-M01",
    },
    {
      id: "M02",
      name: "Mahim Creek — Causeway Gate",
      waterway: "Mahim Creek",
      lat: 19.043,
      lng: 72.8425,
      fill_pct: monsoon ? 86 : 58,
      collected_kg: monsoon ? 690 : 410,
      status: monsoon ? "critical" : "nominal",
      camera_id: "CAM-M02",
    },
    {
      id: "M03",
      name: "Bandra Reclamation — Storm Channel",
      waterway: "Arabian Sea Outfall",
      lat: 19.0498,
      lng: 72.8255,
      fill_pct: monsoon ? 78 : 49,
      collected_kg: monsoon ? 490 : 290,
      status: monsoon ? "elevated" : "nominal",
      camera_id: "CAM-M03",
    },
    {
      id: "M04",
      name: "Versova Creek — Malad Inlet",
      waterway: "Versova Creek",
      lat: 19.1412,
      lng: 72.8152,
      fill_pct: monsoon ? 83 : 47,
      collected_kg: monsoon ? 430 : 260,
      status: monsoon ? "elevated" : "nominal",
      camera_id: "CAM-M04",
    },
  ];

  const riskScore = monsoon ? 82 : 38;
  return {
    simulated: true,
    disclaimer: SIMULATION_DISCLAIMER,
    city: "mumbai",
    city_label: "Mumbai Metropolitan Basin",
    region_type: "coastal",
    monsoon_active: monsoon,
    rainfall_mm_hr: monsoon ? 46.8 : 4.2,
    tidal: {
      state: monsoon ? "Simulated Rising High Tide" : "Simulated Ebb Tide",
      next_high_tide: "23:40 IST (Simulated)",
      tide_height_m: monsoon ? 4.3 : 2.1,
    },
    kpis: {
      active_booms: booms.length,
      total_booms: booms.length,
      waste_collected_kg: booms.reduce((sum, b) => sum + b.collected_kg, 0),
      average_boom_fill_pct: Math.round(
        booms.reduce((sum, b) => sum + b.fill_pct, 0) / booms.length,
      ),
      environmental_risk_score: riskScore,
      environmental_risk_band: getRiskBand(riskScore),
    },
    cameras: [
      {
        id: "CAM-M01",
        label: "Mithi Vakola North",
        sector: "Sector M01 · Mithi River",
        boom_id: "M01",
        status: monsoon ? "simulated-alert" : "simulated-active",
        stream_note: "Simulated Feed · Surface Boom Span",
        visibility_pct: monsoon ? 64 : 91,
        surface_debris_index: monsoon ? "High" : "Moderate",
      },
      {
        id: "CAM-M02",
        label: "Mahim Causeway West",
        sector: "Sector M02 · Mahim Creek",
        boom_id: "M02",
        status: monsoon ? "simulated-alert" : "simulated-active",
        stream_note: "Simulated Feed · Outfall Weir",
        visibility_pct: monsoon ? 68 : 89,
        surface_debris_index: monsoon ? "High" : "Moderate",
      },
      {
        id: "CAM-M03",
        label: "Bandra Storm Channel",
        sector: "Sector M03 · Bandra Outfall",
        boom_id: "M03",
        status: "simulated-active",
        stream_note: "Simulated Feed · Retaining Anchor",
        visibility_pct: monsoon ? 74 : 94,
        surface_debris_index: monsoon ? "Moderate" : "Low",
      },
      {
        id: "CAM-M04",
        label: "Versova Malad Confluence",
        sector: "Sector M04 · Versova Creek",
        boom_id: "M04",
        status: monsoon ? "simulated-active" : "simulated-standby",
        stream_note: "Simulated Feed · Mangrove Buffer",
        visibility_pct: monsoon ? 71 : 86,
        surface_debris_index: monsoon ? "Moderate" : "Low",
      },
    ],
    booms,
    risk_forecast: monsoon
      ? [
          { horizon: "+1h", risk_score: 84, rainfall_mm_hr: 51.4, flow_rate_label: "Surge Peak" },
          { horizon: "+2h", risk_score: 88, rainfall_mm_hr: 56.0, flow_rate_label: "High Runoff" },
          { horizon: "+3h", risk_score: 79, rainfall_mm_hr: 38.5, flow_rate_label: "Receding" },
        ]
      : [
          { horizon: "+1h", risk_score: 36, rainfall_mm_hr: 3.8, flow_rate_label: "Steady" },
          { horizon: "+2h", risk_score: 41, rainfall_mm_hr: 5.1, flow_rate_label: "Moderate" },
          { horizon: "+3h", risk_score: 34, rainfall_mm_hr: 2.4, flow_rate_label: "Calm" },
        ],
    activity_feed: monsoon
      ? [
          {
            id: "ACT-M-MON-1",
            category: "alert",
            severity: "critical",
            title: "Monsoon Surge Threshold Exceeded at M01",
            detail: "Simulated fill reached 89% under 46.8 mm/hr storm inflow; dispatch standby recommended.",
            timestamp_label: "2m ago",
            boom_id: "M01",
          },
          {
            id: "ACT-M-MON-2",
            category: "alert",
            severity: "warning",
            title: "High Surface Runoff Alert — Mahim Creek (M02)",
            detail: "Simulated flow acceleration coinciding with rising coastal tide window.",
            timestamp_label: "9m ago",
            boom_id: "M02",
          },
          {
            id: "ACT-M-3",
            category: "collection",
            severity: "info",
            title: "Simulated Skimmer Offload Logged — M03",
            detail: "Recorded 490 kg mixed floating plastics staged for MRF sorting.",
            timestamp_label: "28m ago",
            boom_id: "M03",
          },
          {
            id: "ACT-M-4",
            category: "system",
            severity: "info",
            title: "Monsoon Simulation Profile Active",
            detail: "Command Centre thresholds shifted to wet-weather hydrology model (simulated).",
            timestamp_label: "Just now",
          },
        ]
      : [
          {
            id: "ACT-M-1",
            category: "alert",
            severity: "warning",
            title: "Elevated Fill Advisory — Mithi River (M01)",
            detail: "Simulated boom retention at 62%; scheduled municipal extraction window within 2h.",
            timestamp_label: "14m ago",
            boom_id: "M01",
          },
          {
            id: "ACT-M-2",
            category: "collection",
            severity: "info",
            title: "Simulated Waste Recovery Logged — M02",
            detail: "410 kg captured debris transferred to municipal weighing manifest.",
            timestamp_label: "42m ago",
            boom_id: "M02",
          },
          {
            id: "ACT-M-3",
            category: "system",
            severity: "info",
            title: "FastAPI Telemetry Sync Verified",
            detail: "Command Centre connected to local FastAPI service and SQLite ledger.",
            timestamp_label: "1h ago",
          },
          {
            id: "ACT-M-4",
            category: "collection",
            severity: "info",
            title: "Routine Boom Anchor Inspection — M04",
            detail: "Simulated tension check nominal across Versova Creek sector.",
            timestamp_label: "2h ago",
            boom_id: "M04",
          },
        ],
    epr_ledger: [
      {
        batch_id: "EPR-MUM-2041",
        boom_id: "M01",
        polymer: "PET / Beverage Packaging",
        mass_kg: monsoon ? 310 : 195,
        destination: "Dharavi Material Recovery Hub",
        audit_status: "Simulated Verified",
        recorded_date: "2026-11-28",
      },
      {
        batch_id: "EPR-MUM-2042",
        boom_id: "M02",
        polymer: "HDPE / Rigid Containers",
        mass_kg: monsoon ? 245 : 160,
        destination: "Taloja Polymer Co-op",
        audit_status: "Simulated Verified",
        recorded_date: "2026-11-28",
      },
      {
        batch_id: "EPR-MUM-2043",
        boom_id: "M03",
        polymer: "MLP / Multi-Layer Film",
        mass_kg: monsoon ? 185 : 120,
        destination: "Municipal Cement Co-Processing",
        audit_status: "Simulated Pending",
        recorded_date: "2026-11-28",
      },
    ],
  };
}
