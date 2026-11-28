"use client";

import type {
  EnvironmentalOverviewResponse,
  RiskCategory,
} from "@/services/api/environment";
import { CloudRainIcon, ShieldAlertIcon } from "@/components/ui/Icons";

interface RiskMonitorPanelProps {
  overview: EnvironmentalOverviewResponse | null;
}

function getCategoryColor(category: RiskCategory): string {
  if (category === "CRITICAL") return "#fb7185";
  if (category === "HIGH") return "#fbbf24";
  if (category === "MODERATE") return "#22d3ee";
  return "#2dd4bf";
}

function getSourceBadgeClass(sourceType: string): string {
  if (sourceType === "live") return "border-teal-400/35 bg-teal-500/10 text-teal-200";
  if (sourceType === "simulated") return "border-amber-400/35 bg-amber-500/15 text-amber-200";
  if (sourceType === "vision_estimate") return "border-cyan-400/35 bg-cyan-500/10 text-cyan-200";
  return "border-slate-700 bg-slate-900 text-slate-400";
}

export function RiskMonitorPanel({ overview }: RiskMonitorPanelProps) {
  if (!overview) {
    return (
      <section
        aria-label="Environmental risk prediction and gauge"
        className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
      >
        <div className="flex items-center gap-2">
          <ShieldAlertIcon className="h-4 w-4 text-cyan-300" />
          <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
            Environmental Risk Engine
          </h2>
        </div>
        <p className="mt-3 text-xs text-slate-400">
          Waiting for FastAPI risk calculation endpoint...
        </p>
      </section>
    );
  }

  const { risk, risk_forecast: forecast } = overview;
  const score = Math.max(0, Math.min(100, risk.overall_score));
  const strokeColor = getCategoryColor(risk.category);

  const radius = 76;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - score / 100);
  const angleRad = ((-180 + (score / 100) * 180) * Math.PI) / 180;
  const needleX = 100 + Math.cos(angleRad) * 58;
  const needleY = 95 + Math.sin(angleRad) * 58;

  return (
    <section
      aria-label="Environmental risk prediction and gauge"
      className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlertIcon className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Environmental Risk & 3h Forecast
            </h2>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Weighted 0–100 stress index with transparent missing-input handling
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
            risk.simulation_active
              ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
              : "border-cyan-400/25 bg-cyan-500/10 text-cyan-200"
          }`}
        >
          {risk.simulation_active ? "SIMULATION MODE" : "Live + Available Inputs"}
        </span>
      </div>

      {/* 0-100 Gauge + 3-Hour Forecast Chart */}
      <div className="grid gap-5 lg:grid-cols-[210px_1fr] lg:items-start">
        <div className="flex flex-col items-center rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4">
          <svg
            viewBox="0 0 200 118"
            className="w-full max-w-[200px]"
            role="img"
            aria-label={`Environmental risk score ${score} out of 100 (${risk.category})`}
          >
            <path
              d="M 24 95 A 76 76 0 0 1 176 95"
              fill="none"
              stroke="#1e293b"
              strokeWidth="14"
              strokeLinecap="round"
            />
            <path
              d="M 24 95 A 76 76 0 0 1 176 95"
              fill="none"
              stroke={strokeColor}
              strokeWidth="14"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              className="transition-all duration-500"
            />
            <line
              x1="100"
              y1="95"
              x2={needleX}
              y2={needleY}
              stroke="#e2e8f0"
              strokeWidth="2.5"
              strokeLinecap="round"
              className="transition-all duration-500"
            />
            <circle cx="100" cy="95" r="5" fill={strokeColor} />
            <text x="20" y="114" fill="#64748b" fontSize="10" fontFamily="monospace">
              0
            </text>
            <text x="93" y="13" fill="#64748b" fontSize="10" fontFamily="monospace">
              50
            </text>
            <text x="168" y="114" fill="#64748b" fontSize="10" fontFamily="monospace">
              100
            </text>
          </svg>

          <div className="-mt-1 text-center">
            <p className="font-mono text-3xl font-semibold text-slate-50">{score}</p>
            <p className="text-xs font-medium text-slate-400">
              Category:{" "}
              <span style={{ color: strokeColor }} className="font-bold">
                {risk.category}
              </span>
            </p>
          </div>
        </div>

        {/* 3-Hour Risk Forecast Bars */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            <span className="font-medium text-slate-200">
              3-Hour Environmental Stress Forecast
            </span>
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-cyan-300">
              <CloudRainIcon className="h-3.5 w-3.5" />
              {forecast.simulation_active ? "Simulated Horizon" : "Open-Meteo Hourly Forecast"}
            </span>
          </div>

          <div className="grid grid-cols-3 gap-3">
            {forecast.points.map((point) => {
              const barColor =
                point.predicted_category === "CRITICAL"
                  ? "from-rose-500 to-rose-400"
                  : point.predicted_category === "HIGH"
                    ? "from-amber-500 to-amber-300"
                    : point.predicted_category === "MODERATE"
                      ? "from-cyan-500 to-cyan-300"
                      : "from-teal-500 to-teal-300";

              return (
                <div
                  key={point.horizon}
                  className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-mono text-xs font-semibold text-slate-300">
                      {point.horizon} ({point.hour_label})
                    </span>
                    <span className="font-mono text-xs font-semibold text-slate-100">
                      {point.expected_stress_score}
                    </span>
                  </div>

                  <div className="my-2.5 flex h-20 items-end rounded-lg bg-slate-900/80 p-1.5">
                    <div
                      className={`w-full rounded-md bg-gradient-to-t transition-all duration-500 ${barColor}`}
                      style={{ height: `${Math.max(8, point.expected_stress_score)}%` }}
                    />
                  </div>

                  <div className="space-y-1 text-[11px]">
                    <p className="font-mono text-cyan-300">
                      {point.predicted_rainfall_mm_hr !== null
                        ? `${point.predicted_rainfall_mm_hr.toFixed(1)} mm/h`
                        : "N/A"}
                    </p>
                    <p className="font-mono text-[10px] text-slate-300">
                      {point.predicted_category}
                    </p>
                    {point.boom_overflow_warning && (
                      <p className="rounded bg-rose-950/70 px-1.5 py-0.5 text-[10px] font-semibold text-rose-200">
                        Overflow Warning
                      </p>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <p className="text-[11px] leading-relaxed text-slate-400">
            {forecast.distinction_note}
          </p>
        </div>
      </div>

      {/* Explanation & Contributing Factors */}
      <div className="mt-4 space-y-3 border-t border-slate-800/80 pt-4">
        <p className="text-xs leading-relaxed text-slate-300">{risk.explanation}</p>

        <div className="grid gap-2 sm:grid-cols-2">
          {risk.factors.map((factor) => (
            <div
              key={factor.key}
              className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1120]/75 px-3 py-2 text-xs"
            >
              <div className="min-w-0">
                <p className="truncate font-medium text-slate-200">{factor.label}</p>
                <p className="truncate font-mono text-[11px] text-slate-400">
                  {factor.raw_value} · wt {Math.round(factor.configured_weight * 100)}%
                  {factor.available
                    ? ` (eff ${Math.round(factor.effective_weight * 100)}%)`
                    : ""}
                </p>
              </div>
              <span
                className={`shrink-0 rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${getSourceBadgeClass(
                  factor.source_type,
                )}`}
              >
                {factor.source_type === "vision_estimate" ? "CV Est" : factor.source_type}
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
