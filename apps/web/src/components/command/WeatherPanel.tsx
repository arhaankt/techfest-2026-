"use client";

import type { EnvironmentalOverviewResponse } from "@/services/api/environment";
import { CloudRainIcon, RefreshIcon } from "@/components/ui/Icons";

interface WeatherPanelProps {
  overview: EnvironmentalOverviewResponse | null;
  loading: boolean;
  error: string | null;
  onRefreshWeather: () => void;
}

export function WeatherPanel({
  overview,
  loading,
  error,
  onRefreshWeather,
}: WeatherPanelProps) {
  const weather = overview?.weather ?? null;
  const isLive = weather?.status === "live" && weather.current !== null;

  return (
    <section
      aria-label="Live Open-Meteo weather and rainfall monitoring"
      className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20"
    >
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CloudRainIcon className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Live Weather & Rainfall
            </h2>
            <span
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
                isLive
                  ? "border-teal-400/35 bg-teal-500/10 text-teal-200"
                  : "border-amber-400/35 bg-amber-500/10 text-amber-200"
              }`}
            >
              {isLive ? "Live · Open-Meteo" : "Live Weather Unavailable"}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {weather
              ? `${weather.coordinates.label} (${weather.coordinates.lat.toFixed(4)}°N, ${weather.coordinates.lng.toFixed(4)}°E)`
              : "Connecting to FastAPI Open-Meteo proxy..."}
          </p>
        </div>

        <button
          type="button"
          onClick={onRefreshWeather}
          disabled={loading}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-3 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
        >
          <RefreshIcon className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh Live</span>
        </button>
      </div>

      {error && (
        <div className="mb-3 rounded-xl border border-rose-500/35 bg-rose-950/30 px-3.5 py-2.5 text-xs text-rose-200">
          Backend weather endpoint unreachable: {error}. Live data is not fabricated when disconnected.
        </div>
      )}

      {weather && !isLive && (
        <div className="mb-3 rounded-xl border border-amber-400/35 bg-amber-950/25 px-3.5 py-2.5 text-xs text-amber-200">
          Open-Meteo live weather unavailable:{" "}
          {weather.error_detail ?? "No observation returned"}. No fabricated live readings substituted.
        </div>
      )}

      {isLive && weather?.current && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Temperature
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-slate-50">
                {weather.current.temperature_c !== null
                  ? `${weather.current.temperature_c.toFixed(1)}°C`
                  : "—"}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Current Rainfall
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-cyan-300">
                {weather.current.precipitation_mm_hr !== null
                  ? `${weather.current.precipitation_mm_hr.toFixed(1)} mm/h`
                  : "—"}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Wind Speed
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-teal-300">
                {weather.current.wind_speed_kmh !== null
                  ? `${weather.current.wind_speed_kmh.toFixed(1)} km/h`
                  : "—"}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Conditions
              </p>
              <p className="mt-1.5 text-sm font-semibold text-slate-100">
                {weather.current.weather_label}
              </p>
            </div>
          </div>

          {/* Next 3 Hours Open-Meteo Forecast Strip */}
          {weather.hourly_next_3h.length > 0 && (
            <div className="mt-4">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Next 3 Hours Hourly Precipitation (Open-Meteo Forecast)
              </p>
              <div className="grid grid-cols-3 gap-2.5">
                {weather.hourly_next_3h.map((pt) => (
                  <div
                    key={pt.time_iso}
                    className="rounded-xl border border-slate-800 bg-[#0B1120]/80 px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between font-mono">
                      <span className="font-semibold text-slate-200">{pt.hour_label}</span>
                      <span className="text-cyan-300">{pt.precipitation_mm.toFixed(1)} mm</span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-slate-400">
                      {pt.weather_label}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {weather.warnings.length > 0 && (
            <div className="mt-3 space-y-1.5">
              {weather.warnings.map((warn, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-amber-400/35 bg-amber-950/30 px-3 py-2 text-xs text-amber-200"
                >
                  {warn}
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {weather && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2.5 font-mono text-[11px] text-slate-400">
          <span>Source: {weather.source}</span>
          <span>
            Updated: {new Date(weather.fetched_at).toLocaleString()}
            {weather.cache_hit ? " (cached)" : ""}
          </span>
        </div>
      )}
    </section>
  );
}
