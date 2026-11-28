"use client";

import type { EnvironmentalOverviewResponse } from "@/services/api/environment";
import { ShieldAlertIcon, WavesIcon } from "@/components/ui/Icons";

interface CityEnvironmentPanelProps {
  overview: EnvironmentalOverviewResponse | null;
}

export function CityEnvironmentPanel({ overview }: CityEnvironmentPanelProps) {
  if (!overview) {
    return (
      <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 text-xs text-slate-400">
        Connect FastAPI backend to load basin-specific environmental telemetry.
      </section>
    );
  }

  // MUMBAI COASTAL & TIDAL PANEL (Mumbai only)
  if (overview.city === "mumbai" && overview.mumbai) {
    const m = overview.mumbai;
    return (
      <section
        aria-label="Mumbai coastal and tidal environmental monitoring"
        className="rounded-2xl border border-cyan-400/20 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20"
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <WavesIcon className="h-4 w-4 text-cyan-300" />
              <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
                Mumbai Coastal & Tidal Monitor
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Coastal outfall drainage, boom retention, and configurable tidal stress interface
            </p>
          </div>
          <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
            Coastal Basin
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Rainfall & 3h Total
            </p>
            <p className="mt-1 font-mono text-base font-semibold text-slate-100">
              {m.rainfall_intensity_mm_hr !== null
                ? `${m.rainfall_intensity_mm_hr.toFixed(1)} mm/h`
                : "Unavailable"}{" "}
              <span className="text-xs font-normal text-slate-400">
                (3h:{" "}
                {m.forecast_3h_total_mm !== null
                  ? `${m.forecast_3h_total_mm.toFixed(1)} mm`
                  : "—"}
                )
              </span>
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Boom Fill Level
            </p>
            <p className="mt-1 font-mono text-base font-semibold text-slate-100">
              {m.boom_fill_pct !== null ? `${m.boom_fill_pct.toFixed(1)}%` : "Unavailable"}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">{m.boom_fill_source}</p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Overflow & Backflush Condition
            </p>
            <p className="mt-1 text-xs font-semibold text-cyan-200">
              {m.overflow_backflush_risk}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Coastal Tidal Indicator
              </p>
              <span
                className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                  m.tidal.simulated
                    ? "border-amber-400/35 bg-amber-500/15 text-amber-200"
                    : m.tidal.verified
                      ? "border-teal-400/35 bg-teal-500/15 text-teal-200"
                      : "border-slate-700 bg-slate-900 text-slate-300"
                }`}
              >
                {m.tidal.simulated
                  ? "Simulated"
                  : m.tidal.verified
                    ? "Verified"
                    : "Unconfigured"}
              </span>
            </div>
            <p className="mt-1 text-xs font-semibold text-slate-100">
              {m.tidal.tide_height_m !== null
                ? `${m.tidal.tide_height_m.toFixed(1)}m — ${m.tidal.state}`
                : m.tidal.state}
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
              {m.tidal.note}
            </p>
          </div>
        </div>
      </section>
    );
  }

  // JAIPUR INLAND RUNOFF & DRAINAGE PANEL (NEVER displays tidal info)
  if (overview.city === "jaipur" && overview.jaipur) {
    const j = overview.jaipur;
    return (
      <section
        aria-label="Jaipur inland waterway runoff and drainage monitoring"
        className="rounded-2xl border border-teal-400/20 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20"
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <ShieldAlertIcon className="h-4 w-4 text-teal-300" />
              <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
                Jaipur Inland Runoff & Drainage Monitor
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Urban canal stormwater runoff, weir overflow potential & boom stress (non-tidal inland basin)
            </p>
          </div>
          <span className="rounded-full border border-teal-400/30 bg-teal-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-teal-200">
            Inland Basin
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Rainfall & 3h Forecast Total
            </p>
            <p className="mt-1 font-mono text-base font-semibold text-slate-100">
              {j.rainfall_intensity_mm_hr !== null
                ? `${j.rainfall_intensity_mm_hr.toFixed(1)} mm/h`
                : "Unavailable"}{" "}
              <span className="text-xs font-normal text-slate-400">
                (3h:{" "}
                {j.forecast_3h_total_mm !== null
                  ? `${j.forecast_3h_total_mm.toFixed(1)} mm`
                  : "—"}
                )
              </span>
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Waterway Runoff Risk
            </p>
            <p className="mt-1 text-xs font-semibold text-teal-200">
              {j.waterway_runoff_risk}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Drainage Overflow Potential
            </p>
            <p className="mt-1 text-xs font-semibold text-cyan-200">
              {j.drainage_overflow_potential}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">
              Boom Stress Indicator
            </p>
            <p className="mt-1 text-xs font-semibold text-slate-100">
              {j.boom_stress_indicator}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">{j.boom_fill_source}</p>
          </div>
        </div>
      </section>
    );
  }

  return null;
}
