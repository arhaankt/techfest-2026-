"use client";

import type { CityId } from "@/services/api/commandCentre";
import type {
  RainfallProfile,
  SimulationConfig,
  SimulationUpdatePayload,
} from "@/services/api/environment";
import { CloudRainIcon } from "@/components/ui/Icons";

interface SimulationControlsPanelProps {
  city: CityId;
  simulation: SimulationConfig | null;
  updating: boolean;
  onApplySimulation: (payload: SimulationUpdatePayload) => Promise<unknown>;
}

export function SimulationControlsPanel({
  city,
  simulation,
  updating,
  onApplySimulation,
}: SimulationControlsPanelProps) {
  const current: SimulationConfig = simulation ?? {
    city,
    enabled: false,
    rainfall_profile: "none",
    mumbai_high_tide: false,
    simulated_boom_fill_pct: null,
    jaipur_heavy_runoff: false,
    updated_at: null,
  };

  const commit = (patch: Partial<SimulationUpdatePayload>) => {
    void onApplySimulation({
      city,
      enabled: patch.enabled ?? current.enabled,
      rainfall_profile: patch.rainfall_profile ?? current.rainfall_profile,
      mumbai_high_tide:
        city === "mumbai"
          ? (patch.mumbai_high_tide ?? current.mumbai_high_tide)
          : false,
      simulated_boom_fill_pct:
        patch.simulated_boom_fill_pct !== undefined
          ? patch.simulated_boom_fill_pct
          : current.simulated_boom_fill_pct,
      jaipur_heavy_runoff:
        city === "jaipur"
          ? (patch.jaipur_heavy_runoff ?? current.jaipur_heavy_runoff)
          : false,
    });
  };

  return (
    <section
      aria-label="Monsoon and extreme weather simulation controls"
      className={`rounded-2xl border p-5 shadow-lg shadow-black/20 transition ${
        current.enabled
          ? "border-amber-400/45 bg-amber-950/20"
          : "border-slate-800/90 bg-[#0F172A]/85"
      }`}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CloudRainIcon
              className={`h-4 w-4 ${current.enabled ? "text-amber-300" : "text-cyan-300"}`}
            />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Monsoon & Extreme Weather Simulation
            </h2>
            {current.enabled && (
              <span className="rounded-full border border-amber-400/50 bg-amber-500/20 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-amber-200">
                SIMULATION MODE
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Test extreme rainfall, boom load, and basin stress scenarios. Disabling returns immediately to actual available data.
          </p>
        </div>

        <button
          type="button"
          disabled={updating}
          onClick={() =>
            commit({
              enabled: !current.enabled,
              rainfall_profile:
                !current.enabled && current.rainfall_profile === "none"
                  ? "heavy_rain"
                  : current.enabled
                    ? "none"
                    : current.rainfall_profile,
              mumbai_high_tide: !current.enabled && city === "mumbai" ? current.mumbai_high_tide : false,
              jaipur_heavy_runoff: !current.enabled && city === "jaipur" ? current.jaipur_heavy_runoff : false,
              simulated_boom_fill_pct: !current.enabled ? current.simulated_boom_fill_pct : null,
            })
          }
          className={`rounded-xl border px-4 py-2 text-xs font-semibold transition disabled:opacity-50 ${
            current.enabled
              ? "border-amber-400/50 bg-amber-500/25 text-amber-100 hover:bg-amber-500/35"
              : "border-cyan-400/35 bg-cyan-500/15 text-cyan-100 hover:bg-cyan-500/25"
          }`}
        >
          {updating
            ? "Applying..."
            : current.enabled
              ? "Disable Simulation (Return to Live)"
              : "Enable Simulation Mode"}
        </button>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {/* Rainfall Scenario */}
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Rainfall Scenario
          </p>
          <div className="grid grid-cols-3 gap-1.5 text-xs">
            {(
              [
                { id: "none", label: "Actual" },
                { id: "heavy_rain", label: "Heavy" },
                { id: "extreme_rain", label: "Extreme" },
              ] as { id: RainfallProfile; label: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                disabled={updating}
                onClick={() =>
                  commit({
                    enabled: opt.id !== "none" ? true : current.enabled,
                    rainfall_profile: opt.id,
                  })
                }
                className={`rounded-lg border px-2 py-1.5 font-medium transition ${
                  current.rainfall_profile === opt.id
                    ? "border-amber-400/50 bg-amber-500/20 text-amber-200"
                    : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-slate-700"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* Boom Fill Override */}
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Simulated Boom Fill Override
          </p>
          <div className="grid grid-cols-4 gap-1.5 text-xs">
            {[
              { label: "Off", val: null },
              { label: "45%", val: 45 },
              { label: "75%", val: 75 },
              { label: "92%", val: 92 },
            ].map((opt) => (
              <button
                key={opt.label}
                type="button"
                disabled={updating}
                onClick={() =>
                  commit({
                    enabled: opt.val !== null ? true : current.enabled,
                    simulated_boom_fill_pct: opt.val,
                  })
                }
                className={`rounded-lg border px-2 py-1.5 font-mono font-medium transition ${
                  current.simulated_boom_fill_pct === opt.val
                    ? "border-cyan-400/50 bg-cyan-500/20 text-cyan-200"
                    : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-slate-700"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* City-Specific Stress Toggle */}
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            {city === "mumbai" ? "Mumbai Coastal Surge" : "Jaipur Flash Runoff"}
          </p>
          {city === "mumbai" ? (
            <button
              type="button"
              disabled={updating}
              onClick={() =>
                commit({
                  enabled: !current.mumbai_high_tide ? true : current.enabled,
                  mumbai_high_tide: !current.mumbai_high_tide,
                })
              }
              className={`w-full rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                current.mumbai_high_tide
                  ? "border-amber-400/50 bg-amber-500/20 text-amber-200"
                  : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-cyan-400/40"
              }`}
            >
              Mumbai High Tide: {current.mumbai_high_tide ? "ON (4.4m Sim)" : "OFF"}
            </button>
          ) : (
            <button
              type="button"
              disabled={updating}
              onClick={() =>
                commit({
                  enabled: !current.jaipur_heavy_runoff ? true : current.enabled,
                  jaipur_heavy_runoff: !current.jaipur_heavy_runoff,
                })
              }
              className={`w-full rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                current.jaipur_heavy_runoff
                  ? "border-amber-400/50 bg-amber-500/20 text-amber-200"
                  : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-teal-400/40"
              }`}
            >
              Jaipur Heavy Runoff: {current.jaipur_heavy_runoff ? "ON" : "OFF"}
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
