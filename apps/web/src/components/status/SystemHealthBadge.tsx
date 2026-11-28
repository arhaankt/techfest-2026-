"use client";

import type { HealthCheckSnapshot } from "@/services/api/health";
import { RefreshIcon } from "@/components/ui/Icons";

interface SystemHealthBadgeProps {
  snapshot: HealthCheckSnapshot;
  onRefresh: () => void;
  compact?: boolean;
}

const STATE_STYLES: Record<
  HealthCheckSnapshot["state"],
  { dot: string; pill: string; label: string }
> = {
  checking: {
    dot: "bg-cyan-400 animate-pulse",
    pill: "border-cyan-400/30 bg-cyan-950/40 text-cyan-200",
    label: "Checking API",
  },
  online: {
    dot: "bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.75)]",
    pill: "border-teal-400/30 bg-teal-950/40 text-teal-200",
    label: "API Online",
  },
  degraded: {
    dot: "bg-amber-400",
    pill: "border-amber-400/35 bg-amber-950/40 text-amber-200",
    label: "API Degraded",
  },
  offline: {
    dot: "bg-rose-400",
    pill: "border-rose-400/35 bg-rose-950/40 text-rose-200",
    label: "API Unreachable",
  },
};

export function SystemHealthBadge({
  snapshot,
  onRefresh,
  compact = false,
}: SystemHealthBadgeProps) {
  const style = STATE_STYLES[snapshot.state];

  return (
    <div className="inline-flex items-center gap-2">
      <span
        className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium tracking-wide ${style.pill}`}
      >
        <span className={`h-2 w-2 rounded-full ${style.dot}`} />
        <span>{style.label}</span>
        {!compact && snapshot.latencyMs !== null && (
          <span className="font-mono text-[11px] opacity-80">
            {snapshot.latencyMs}ms
          </span>
        )}
      </span>

      <button
        type="button"
        onClick={onRefresh}
        disabled={snapshot.state === "checking"}
        aria-label="Refresh backend health status"
        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-[#0F172A] text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-300 disabled:opacity-50"
      >
        <RefreshIcon
          className={`h-3.5 w-3.5 ${snapshot.state === "checking" ? "animate-spin" : ""}`}
        />
      </button>
    </div>
  );
}
