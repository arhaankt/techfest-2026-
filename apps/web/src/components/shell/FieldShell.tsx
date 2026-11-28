"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import type { HealthCheckSnapshot } from "@/services/api/health";
import { SystemHealthBadge } from "@/components/status/SystemHealthBadge";
import {
  CameraIcon,
  CommandGridIcon,
  LedgerIcon,
  SignalIcon,
  TideLoopMark,
} from "@/components/ui/Icons";

export type FieldTab = "capture" | "queue" | "history";

interface FieldShellProps {
  activeTab: FieldTab;
  onSelectTab: (tab: FieldTab) => void;
  isOnline: boolean;
  pendingCount: number;
  snapshot: HealthCheckSnapshot;
  onRefreshHealth: () => void;
  children: ReactNode;
}

export function FieldShell({
  activeTab,
  onSelectTab,
  isOnline,
  pendingCount,
  snapshot,
  onRefreshHealth,
  children,
}: FieldShellProps) {
  return (
    <div className="tideloop-grid-bg min-h-dvh bg-[#0B1120] text-slate-100">
      <div className="mx-auto flex min-h-dvh w-full max-w-lg flex-col border-x border-slate-800/70 bg-[#0B1120]/95 shadow-2xl shadow-black/50">
        {/* Sticky Mobile Top Header */}
        <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0B1120]/95 px-4 py-3 backdrop-blur-md">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <TideLoopMark className="h-8 w-8 shrink-0" />
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-teal-300">
                  SEA_CURE
                </p>
                <p className="text-sm font-semibold leading-tight text-slate-100">
                  TideLoop Field PWA
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <SystemHealthBadge
                snapshot={snapshot}
                onRefresh={onRefreshHealth}
                compact
              />
              <Link
                href="/"
                aria-label="Switch to Municipal Operations Command Centre"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-800 bg-[#0F172A] px-2.5 text-[11px] font-medium text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-200"
              >
                <CommandGridIcon className="h-3.5 w-3.5 text-cyan-300" />
                <span>Command</span>
              </Link>
            </div>
          </div>

          {!isOnline && (
            <div className="mt-2 rounded-lg border border-amber-400/40 bg-amber-950/40 px-2.5 py-1.5 text-[11px] font-medium text-amber-200">
              OFFLINE MODE — Captures save locally and will not reach the server until connectivity returns.
            </div>
          )}
        </header>

        {/* Scrollable Mobile Content */}
        <main className="flex-1 px-4 pt-4 pb-28">{children}</main>

        {/* Fixed Mobile Bottom Navigation Bar */}
        <nav
          aria-label="TideLoop Field navigation"
          className="fixed bottom-0 left-1/2 z-30 w-full max-w-lg -translate-x-1/2 border-t border-slate-800/90 bg-[#0B1120]/95 px-3 py-2 backdrop-blur-md"
        >
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={() => onSelectTab("capture")}
              className={`flex min-h-12 flex-col items-center justify-center gap-1 rounded-xl border text-xs font-semibold transition ${
                activeTab === "capture"
                  ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-200"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <CameraIcon className="h-4 w-4" />
              <span>Capture</span>
            </button>

            <button
              type="button"
              onClick={() => onSelectTab("queue")}
              className={`relative flex min-h-12 flex-col items-center justify-center gap-1 rounded-xl border text-xs font-semibold transition ${
                activeTab === "queue"
                  ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-200"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <SignalIcon className="h-4 w-4" />
              <span>Queue ({pendingCount})</span>
            </button>

            <button
              type="button"
              onClick={() => onSelectTab("history")}
              className={`flex min-h-12 flex-col items-center justify-center gap-1 rounded-xl border text-xs font-semibold transition ${
                activeTab === "history"
                  ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-200"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <LedgerIcon className="h-4 w-4" />
              <span>History</span>
            </button>
          </div>
        </nav>
      </div>
    </div>
  );
}
