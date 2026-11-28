"use client";

import type { CommandCentrePayload } from "@/services/api/commandCentre";
import type { EnvironmentalOverviewResponse } from "@/services/api/environment";
import type { EprDashboardStats } from "@/services/api/epr";
import {
  DatabaseIcon,
  LayersIcon,
  ShieldAlertIcon,
  WavesIcon,
} from "@/components/ui/Icons";

interface KpiGridProps {
  payload: CommandCentrePayload;
  envOverview: EnvironmentalOverviewResponse | null;
  eprStats?: EprDashboardStats | null;
}

export function KpiGrid({ payload, envOverview, eprStats = null }: KpiGridProps) {
  const { kpis } = payload;

  const riskScore = envOverview
    ? envOverview.risk.overall_score
    : kpis.environmental_risk_score;
  const riskCategory = envOverview
    ? envOverview.risk.category
    : kpis.environmental_risk_band.toUpperCase();
  const currentRain =
    envOverview?.city === "mumbai"
      ? envOverview.mumbai?.rainfall_intensity_mm_hr
      : envOverview?.jaipur?.rainfall_intensity_mm_hr;

  const realOrSimFill =
    envOverview?.city === "mumbai"
      ? envOverview.mumbai?.boom_fill_pct
      : envOverview?.jaipur?.boom_fill_pct;
  const displayFill =
    realOrSimFill !== null && realOrSimFill !== undefined
      ? Math.round(realOrSimFill)
      : kpis.average_boom_fill_pct;
  const fillSourceLabel =
    realOrSimFill !== null && realOrSimFill !== undefined
      ? envOverview?.simulation.enabled
        ? "Simulated Override"
        : "CV 2D ROI Estimate"
      : "Simulated Sector Avg";

  const riskTone =
    riskCategory === "CRITICAL"
      ? "text-rose-300 border-rose-400/30 bg-rose-500/10"
      : riskCategory === "HIGH"
        ? "text-amber-300 border-amber-400/30 bg-amber-500/10"
        : riskCategory === "MODERATE"
          ? "text-cyan-300 border-cyan-400/30 bg-cyan-500/10"
          : "text-teal-300 border-teal-400/30 bg-teal-500/10";

  const fillTone =
    displayFill >= 80
      ? "bg-rose-400"
      : displayFill >= 60
        ? "bg-amber-400"
        : "bg-teal-400";

  return (
    <section
      aria-label="Municipal KPI summary"
      className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {/* Active Booms */}
      <article className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
            Active Booms
          </p>
          <span className="rounded-lg border border-cyan-400/20 bg-cyan-500/10 p-2 text-cyan-300">
            <WavesIcon className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <p className="font-mono text-3xl font-semibold tracking-tight text-slate-50">
            {kpis.active_booms}
          </p>
          <span className="font-mono text-sm text-slate-400">
            / {kpis.total_booms} sites
          </span>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          {payload.city_label} · <span className="text-cyan-300">Simulated Roster</span>
        </p>
      </article>

      {/* Waste Collected */}
      <article className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
            Waste Collected
          </p>
          <span className="rounded-lg border border-teal-400/20 bg-teal-500/10 p-2 text-teal-300">
            <DatabaseIcon className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <p className="font-mono text-3xl font-semibold tracking-tight text-slate-50">
            {eprStats
              ? eprStats.total_actually_weighed_kg.toFixed(1)
              : kpis.waste_collected_kg.toLocaleString()}
          </p>
          <span className="font-mono text-sm text-teal-300">kg</span>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          {eprStats ? (
            <>
              EPR Ledger ({eprStats.total_batches} batches) ·{" "}
              <span className="text-teal-300">MEASURED</span>
            </>
          ) : (
            <>
              Basin ledger subtotal · <span className="text-cyan-300">SIMULATED</span>
            </>
          )}
        </p>
      </article>

      {/* Average Boom Fill */}
      <article className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
            Average Boom Fill
          </p>
          <span className="rounded-lg border border-cyan-400/20 bg-cyan-500/10 p-2 text-cyan-300">
            <LayersIcon className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline justify-between gap-2">
          <p className="font-mono text-3xl font-semibold tracking-tight text-slate-50">
            {displayFill}%
          </p>
          <span className="font-mono text-[11px] text-slate-400">
            {fillSourceLabel}
          </span>
        </div>
        <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-800">
          <div
            className={`h-full rounded-full transition-all duration-500 ${fillTone}`}
            style={{ width: `${Math.min(100, displayFill)}%` }}
          />
        </div>
      </article>

      {/* Environmental Risk (Stage 4 Engine) */}
      <article className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
            Environmental Risk
          </p>
          <span className="rounded-lg border border-cyan-400/20 bg-cyan-500/10 p-2 text-cyan-300">
            <ShieldAlertIcon className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-center justify-between gap-2">
          <div className="flex items-baseline gap-1.5">
            <p className="font-mono text-3xl font-semibold tracking-tight text-slate-50">
              {riskScore}
            </p>
            <span className="font-mono text-sm text-slate-400">/ 100</span>
          </div>
          <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${riskTone}`}>
            {riskCategory}
          </span>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          {currentRain !== null && currentRain !== undefined
            ? `Rainfall ${currentRain.toFixed(1)} mm/h`
            : "Weather unavailable"}{" "}
          ·{" "}
          <span className={envOverview?.simulation.enabled ? "text-amber-300" : "text-teal-300"}>
            {envOverview?.simulation.enabled ? "Simulated" : "Risk Engine"}
          </span>
        </p>
      </article>
    </section>
  );
}
