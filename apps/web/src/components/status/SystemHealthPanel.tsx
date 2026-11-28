"use client";

import type { HealthCheckSnapshot } from "@/services/api/health";
import { DatabaseIcon, PulseIcon, RefreshIcon } from "@/components/ui/Icons";

interface SystemHealthPanelProps {
  snapshot: HealthCheckSnapshot;
  onRefresh: () => void;
  variant?: "desktop" | "mobile";
}

export function SystemHealthPanel({
  snapshot,
  onRefresh,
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
    </section>
  );
}
