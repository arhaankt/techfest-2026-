"use client";

import type { HealthCheckSnapshot } from "@/services/api/health";
import type { HealthStatusTag, TechfestReadinessResponse } from "@/services/api/demo";
import { DatabaseIcon, PulseIcon, RefreshIcon } from "@/components/ui/Icons";

interface SystemHealthPanelProps {
  snapshot: HealthCheckSnapshot;
  onRefresh: () => void;
  readiness?: TechfestReadinessResponse | null;
  variant?: "desktop" | "mobile";
}

const HEALTH_TAG_ORDER: HealthStatusTag[] = [
  "LIVE",
  "RECORDED",
  "AI ESTIMATE",
  "SIMULATED",
  "UNAVAILABLE",
  "PENDING HARDWARE",
];

const HEALTH_TAG_STYLES: Record<HealthStatusTag, string> = {
  LIVE: "border-emerald-400/50 bg-emerald-500/15 text-emerald-200",
  RECORDED: "border-cyan-400/50 bg-cyan-500/15 text-cyan-200",
  "AI ESTIMATE": "border-indigo-400/50 bg-indigo-500/15 text-indigo-200",
  SIMULATED: "border-amber-400/50 bg-amber-500/15 text-amber-200",
  UNAVAILABLE: "border-slate-600 bg-slate-800/80 text-slate-300",
  "PENDING HARDWARE": "border-rose-400/50 bg-rose-950/60 text-rose-200",
};

export function SystemHealthPanel({
  snapshot,
  onRefresh,
  readiness = null,
  variant = "desktop",
}: SystemHealthPanelProps) {
  const isOnline = snapshot.state === "online";
  const isChecking = snapshot.state === "checking";

  const statusHeadline =
    snapshot.state === "online"
      ? "FastAPI & Database Connected"
      : snapshot.state === "degraded"
        ? "API Responding (Database Degraded)"
        : snapshot.state === "checking"
          ? "Verifying FastAPI Health Endpoint..."
          : "FastAPI Service Offline";

  return (
    <section
      aria-label="Backend health connection"
      className="rounded-2xl border border-cyan-400/20 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/25 backdrop-blur-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-cyan-300">
            <PulseIcon className="h-4 w-4 text-teal-300" />
            <span>Live Backend Handshake</span>
          </div>
          <h2 className="text-base font-semibold text-slate-100 sm:text-lg">
            {statusHeadline}
          </h2>
          <p className="font-mono text-xs text-slate-400 break-all">
            GET {snapshot.endpoint}
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={isChecking}
          className={`inline-flex items-center gap-2 rounded-xl border border-cyan-400/35 bg-cyan-500/10 px-3.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50 ${
            variant === "mobile" ? "min-h-11 w-full justify-center sm:w-auto" : "h-9"
          }`}
        >
          <RefreshIcon className={`h-3.5 w-3.5 ${isChecking ? "animate-spin" : ""}`} />
          <span>{isChecking ? "Checking..." : "Verify Health"}</span>
        </button>
      </div>

      {snapshot.errorMessage && (
        <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-950/35 px-4 py-3 text-xs text-rose-200">
          <span className="font-semibold">Connection note:</span>{" "}
          {snapshot.errorMessage}. Start the FastAPI server to establish live health telemetry.
        </div>
      )}

      <div
        className={`mt-4 grid gap-3 ${
          variant === "mobile" ? "grid-cols-2" : "grid-cols-1 sm:grid-cols-2 xl:grid-cols-4"
        }`}
      >
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/80 p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Service Status
          </p>
          <p
            className={`mt-1.5 font-mono text-sm font-semibold ${
              isOnline
                ? "text-teal-300"
                : snapshot.state === "offline"
                  ? "text-rose-300"
                  : "text-cyan-300"
            }`}
          >
            {snapshot.data?.status ?? snapshot.state}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/80 p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Database Layer
          </p>
          <p className="mt-1.5 flex items-center gap-1.5 font-mono text-sm font-semibold text-slate-100">
            <DatabaseIcon className="h-3.5 w-3.5 text-cyan-400" />
            <span>
              {snapshot.data
                ? `${snapshot.data.database.backend} · ${snapshot.data.database.status}`
                : "awaiting api"}
            </span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/80 p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Round-Trip Latency
          </p>
          <p className="mt-1.5 font-mono text-sm font-semibold text-slate-100">
            {snapshot.latencyMs !== null ? `${snapshot.latencyMs} ms` : "—"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/80 p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            API Build
          </p>
          <p className="mt-1.5 font-mono text-sm font-semibold text-slate-100">
            {snapshot.data ? `v${snapshot.data.version}` : "—"}
          </p>
        </div>
      </div>

      {snapshot.data?.timestamp && (
        <p className="mt-3 font-mono text-[11px] text-slate-400">
          Server UTC timestamp: {snapshot.data.timestamp}
        </p>
      )}

      {readiness && (
        <div className="mt-4 space-y-3 border-t border-slate-800 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-cyan-300">
              System Health &amp; Provenance Matrix (Truthful Status Tags)
            </span>
            <span className="font-mono text-[10px] text-slate-400">
              Snapshot: {new Date(readiness.generated_at).toLocaleTimeString()}
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            {HEALTH_TAG_ORDER.map((tag) => (
              <span
                key={tag}
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold ${HEALTH_TAG_STYLES[tag]}`}
              >
                {tag}: {readiness.health_status_counts?.[tag] ?? 0}
              </span>
            ))}
          </div>

          <div className="grid gap-2 md:grid-cols-2">
            {readiness.components.map((comp) => (
              <div
                key={comp.key}
                className="flex items-start justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1120]/80 px-3 py-2.5 text-xs"
              >
                <div className="min-w-0">
                  <p className="font-semibold text-slate-100">{comp.name}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">{comp.detail}</p>
                </div>
                <span
                  className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[10px] font-bold ${
                    HEALTH_TAG_STYLES[comp.health_status_tag]
                  }`}
                >
                  {comp.health_status_tag}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
