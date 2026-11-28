"use client";

import { useState } from "react";
import type { ActivityItem } from "@/services/api/commandCentre";
import type { EnvironmentalAlertView } from "@/services/api/environment";
import { PulseIcon } from "@/components/ui/Icons";

interface ActivityFeedPanelProps {
  items: ActivityItem[];
  envAlerts?: EnvironmentalAlertView[];
  onSelectBoom?: (boomId: string) => void;
}

const SEVERITY_STYLES: Record<
  "info" | "warning" | "critical",
  { badge: string; dot: string }
> = {
  critical: {
    badge: "border-rose-400/35 bg-rose-950/50 text-rose-200",
    dot: "bg-rose-400",
  },
  warning: {
    badge: "border-amber-400/35 bg-amber-950/50 text-amber-200",
    dot: "bg-amber-400",
  },
  info: {
    badge: "border-teal-400/30 bg-teal-950/40 text-teal-200",
    dot: "bg-teal-400",
  },
};

export function ActivityFeedPanel({
  items,
  envAlerts = [],
  onSelectBoom,
}: ActivityFeedPanelProps) {
  const [filter, setFilter] = useState<"all" | "alert" | "collection" | "system">("all");

  const mappedEnvAlerts: ActivityItem[] = envAlerts.map((a) => ({
    id: a.id,
    category: "alert",
    severity: a.severity,
    title: a.title,
    detail: a.detail,
    timestamp_label: new Date(a.created_at).toLocaleTimeString(),
    boom_id: null,
  }));

  const combined = [...mappedEnvAlerts, ...items];
  const filtered = combined.filter((item) =>
    filter === "all" ? true : item.category === filter,
  );

  return (
    <section
      aria-label="Environmental alerts and operations activity feed"
      className="flex h-full flex-col rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <PulseIcon className="h-4 w-4 text-teal-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Alerts & Activity Feed
            </h2>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Environmental alert history, waste recovery logs & simulation events
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-slate-800 bg-[#0B1120] p-1 text-xs">
          {(
            [
              { id: "all", label: "All" },
              { id: "alert", label: "Alerts" },
              { id: "collection", label: "Collection" },
              { id: "system", label: "System" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={`rounded-lg px-2 py-1 font-medium transition ${
                filter === tab.id
                  ? "bg-cyan-500/20 text-cyan-200"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 space-y-2.5">
        {filtered.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-8 text-center text-xs text-slate-400">
            No events in this category.
          </div>
        ) : (
          filtered.slice(0, 8).map((item) => {
            const style = SEVERITY_STYLES[item.severity];
            return (
              <article
                key={item.id}
                className="rounded-xl border border-slate-800/90 bg-[#0B1120]/85 p-3.5 transition hover:border-slate-700"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className={`h-2 w-2 shrink-0 rounded-full ${style.dot}`} />
                    <h3 className="text-xs font-semibold text-slate-100">
                      {item.title}
                    </h3>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500">
                    {item.timestamp_label}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                  {item.detail}
                </p>
                <div className="mt-2.5 flex items-center justify-between gap-2">
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${style.badge}`}
                  >
                    {item.title.includes("[SIMULATED]") ? "Simulated Alert" : `Simulated · ${item.category}`}
                  </span>
                  {item.boom_id && onSelectBoom && (
                    <button
                      type="button"
                      onClick={() => onSelectBoom(item.boom_id!)}
                      className="font-mono text-[11px] font-medium text-cyan-300 hover:text-cyan-200"
                    >
                      Locate {item.boom_id} →
                    </button>
                  )}
                </div>
              </article>
            );
          })
        )}
      </div>
    </section>
  );
}
