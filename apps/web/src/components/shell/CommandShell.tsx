"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import type { ActivityItem, CityId } from "@/services/api/commandCentre";
import type { HealthCheckSnapshot } from "@/services/api/health";
import { SystemHealthBadge } from "@/components/status/SystemHealthBadge";
import {
  BellIcon,
  CalendarIcon,
  CameraIcon,
  CloseIcon,
  CloudRainIcon,
  CommandGridIcon,
  LedgerIcon,
  MapPinIcon,
  MenuIcon,
  ShieldAlertIcon,
  SmartphoneIcon,
  LayersIcon,
  TideLoopMark,
} from "@/components/ui/Icons";

export type CommandNavSection =
  | "dashboard"
  | "cctv"
  | "gis"
  | "risk"
  | "epr"
  | "field"
  | "alerts"
  | "demo";

interface CommandShellProps {
  activeSection: CommandNavSection;
  onSelectSection: (section: CommandNavSection) => void;
  city: CityId;
  onSelectCity: (city: CityId) => void;
  monsoonActive: boolean;
  onToggleMonsoon: () => void;
  demoMode?: boolean;
  onToggleDemoMode?: () => void;
  presentationMode?: boolean;
  onTogglePresentationMode?: () => void;
  snapshot: HealthCheckSnapshot;
  onRefreshHealth: () => void;
  notifications: ActivityItem[];
  openAlertsCount?: number;
  children: ReactNode;
}

const NAV_ITEMS: {
  id: CommandNavSection;
  label: string;
  icon: typeof CommandGridIcon;
}[] = [
  { id: "dashboard", label: "Dashboard", icon: CommandGridIcon },
  { id: "cctv", label: "CCTV Monitoring", icon: CameraIcon },
  { id: "gis", label: "GIS Map", icon: MapPinIcon },
  { id: "risk", label: "Risk Prediction", icon: ShieldAlertIcon },
  { id: "epr", label: "EPR Ledger", icon: LedgerIcon },
  { id: "field", label: "Field Operations", icon: SmartphoneIcon },
  { id: "alerts", label: "Alert Centre", icon: BellIcon },
  { id: "demo", label: "Techfest Demo", icon: LayersIcon },
];

export function CommandShell({
  activeSection,
  onSelectSection,
  city,
  onSelectCity,
  monsoonActive,
  onToggleMonsoon,
  demoMode = false,
  onToggleDemoMode,
  presentationMode = false,
  onTogglePresentationMode,
  snapshot,
  onRefreshHealth,
  notifications,
  openAlertsCount = 0,
  children,
}: CommandShellProps) {
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [unreadCleared, setUnreadCleared] = useState(false);
  const [formattedDate, setFormattedDate] = useState("28 Nov 2026");

  useEffect(() => {
    const now = new Date();
    setFormattedDate(
      now.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      }),
    );
  }, []);

  // Reset unread cleared indicator when city or monsoon state shifts
  useEffect(() => {
    setUnreadCleared(false);
  }, [city, monsoonActive]);

  const alertItems = notifications.filter((item) => item.category === "alert");
  const unreadCount = unreadCleared ? 0 : alertItems.length;

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-6">
        {/* Brand Header */}
        <div className="flex items-center justify-between border-b border-slate-800/80 pb-4">
          <button
            type="button"
            onClick={() => {
              onSelectSection("dashboard");
              setMobileDrawerOpen(false);
            }}
            className="flex items-center gap-3 text-left"
          >
            <TideLoopMark className="h-9 w-9 shrink-0" />
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.22em] text-cyan-300">
                SEA_CURE
              </p>
              <p className="text-sm font-semibold tracking-tight text-slate-100">
                TideLoop OS 2.0
              </p>
            </div>
          </button>
          <button
            type="button"
            onClick={() => setMobileDrawerOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100 lg:hidden"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>

        {/* Municipal Command Navigation */}
        <nav aria-label="Municipal Command Centre navigation" className="space-y-1.5">
          <p className="px-2.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
            Control Room
          </p>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectSection(item.id);
                  setMobileDrawerOpen(false);
                }}
                className={`flex w-full items-center justify-between rounded-xl border px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "border-cyan-400/30 bg-cyan-500/12 text-cyan-100"
                    : "border-transparent text-slate-300 hover:border-slate-800 hover:bg-[#0F172A] hover:text-slate-100"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon
                    className={`h-4 w-4 ${
                      isActive ? "text-cyan-300" : "text-slate-400"
                    }`}
                  />
                  <span>{item.label}</span>
                </span>
                {item.id === "alerts" && openAlertsCount > 0 ? (
                  <span className="rounded-full bg-rose-500 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                    {openAlertsCount}
                  </span>
                ) : isActive ? (
                  <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
                ) : null}
              </button>
            );
          })}

          <div className="space-y-1.5 pt-2">
            <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
              Mobile Interfaces
            </p>
            <Link
              href="/field"
              onClick={() => setMobileDrawerOpen(false)}
              className="flex w-full items-center justify-between rounded-xl border border-teal-400/25 bg-teal-500/10 px-3 py-2 text-sm font-medium text-teal-100 transition hover:border-teal-400/50 hover:bg-teal-500/15"
            >
              <span className="flex items-center gap-2.5">
                <SmartphoneIcon className="h-4 w-4 text-teal-300" />
                <span>Mobile Field PWA</span>
              </span>
              <span className="font-mono text-[11px] text-teal-300">/field</span>
            </Link>
            <Link
              href="/camera"
              onClick={() => setMobileDrawerOpen(false)}
              className="flex w-full items-center justify-between rounded-xl border border-amber-400/20 bg-amber-500/10 px-3 py-2 text-sm font-medium text-amber-100 transition hover:border-amber-400/45 hover:bg-amber-500/15"
            >
              <span className="flex items-center gap-2.5">
                <CameraIcon className="h-4 w-4 text-amber-300" />
                <span>Live Test Camera</span>
              </span>
              <span className="font-mono text-[11px] text-amber-300">/camera</span>
            </Link>
          </div>
        </nav>
      </div>

      {/* Sidebar Footer Notice */}
      <div className="space-y-2.5 border-t border-slate-800/80 pt-4">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A]/85 p-3">
          <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
            Provenance Integrity
          </p>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
            Every source is explicitly labeled LIVE, AI ESTIMATE, MEASURED, SIMULATED, or PENDING HARDWARE.
          </p>
        </div>
        <p className="px-1 font-mono text-[11px] text-slate-500">
          SEA_CURE · Stages 1–11
        </p>
      </div>
    </div>
  );

  return (
    <div className="tideloop-grid-bg min-h-dvh bg-[#0B1120] text-slate-100">
      <div
        className={`mx-auto grid min-h-dvh ${
          presentationMode ? "max-w-full grid-cols-1" : "max-w-[1600px] lg:grid-cols-[264px_1fr]"
        }`}
      >
        {/* Desktop Sidebar (hidden in full-screen presentation mode for clean projection) */}
        {!presentationMode && (
          <aside className="hidden border-r border-slate-800/80 bg-[#0B1120]/95 backdrop-blur-md lg:block">
            <div className="sticky top-0 h-dvh">{sidebarContent}</div>
          </aside>
        )}

        {/* Mobile Drawer Overlay */}
        {mobileDrawerOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div
              className="fixed inset-0 bg-black/70 backdrop-blur-xs"
              onClick={() => setMobileDrawerOpen(false)}
            />
            <aside className="relative z-10 h-full w-72 border-r border-slate-800 bg-[#0B1120]">
              {sidebarContent}
            </aside>
          </div>
        )}

        {/* Main Workspace */}
        <div className="flex min-w-0 flex-col">
          <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0B1120]/90 px-4 py-3 backdrop-blur-md lg:px-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              {/* Left: Mobile Menu + Title */}
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setMobileDrawerOpen(true)}
                  aria-label="Open navigation menu"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-800 bg-[#0F172A] text-slate-200 lg:hidden"
                >
                  <MenuIcon className="h-5 w-5" />
                </button>
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300">
                    Municipal Operations Command Centre
                  </p>
                  <p className="text-xs text-slate-400">
                    SEA_CURE · TideLoop OS 2.0
                  </p>
                </div>
              </div>

              {/* Right: City Selector, Monsoon Toggle, Date, System Status, Notifications */}
              <div className="flex flex-wrap items-center gap-2.5">
                {/* City Selector */}
                <div
                  role="group"
                  aria-label="City selector"
                  className="inline-flex rounded-xl border border-slate-800 bg-[#0F172A] p-1"
                >
                  {(
                    [
                      { id: "mumbai", label: "Mumbai" },
                      { id: "jaipur", label: "Jaipur" },
                    ] as const
                  ).map((option) => (
                    <button
                      key={option.id}
                      type="button"
                      onClick={() => onSelectCity(option.id)}
                      className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                        city === option.id
                          ? "bg-cyan-500/20 text-cyan-200 shadow-xs"
                          : "text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>

                {/* Monsoon Simulation Toggle */}
                <button
                  type="button"
                  role="switch"
                  aria-checked={monsoonActive}
                  onClick={onToggleMonsoon}
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                    monsoonActive
                      ? "border-amber-400/45 bg-amber-500/15 text-amber-200"
                      : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-cyan-400/35"
                  }`}
                >
                  <CloudRainIcon
                    className={`h-3.5 w-3.5 ${
                      monsoonActive ? "text-amber-300" : "text-cyan-300"
                    }`}
                  />
                  <span>Monsoon Sim: {monsoonActive ? "ON" : "OFF"}</span>
                </button>

                {onToggleDemoMode && (
                  <button
                    type="button"
                    role="switch"
                    aria-checked={demoMode}
                    onClick={onToggleDemoMode}
                    className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                      demoMode
                        ? "border-cyan-400/55 bg-cyan-500/20 text-cyan-100"
                        : "border-slate-800 bg-[#0F172A] text-slate-300 hover:border-cyan-400/35"
                    }`}
                  >
                    <LayersIcon className="h-3.5 w-3.5 text-cyan-300" />
                    <span>Demo Mode: {demoMode ? "ON" : "OFF"}</span>
                  </button>
                )}

                {onTogglePresentationMode && (
                  <button
                    type="button"
                    onClick={onTogglePresentationMode}
                    className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                      presentationMode
                        ? "border-teal-400/60 bg-teal-500/20 text-teal-100"
                        : "border-indigo-400/40 bg-indigo-500/15 text-indigo-100 hover:bg-indigo-500/25"
                    }`}
                  >
                    <span>{presentationMode ? "Exit Fullscreen" : "Full-Screen Present"}</span>
                  </button>
                )}

                {/* Date Pill */}
                <div className="hidden items-center gap-1.5 rounded-xl border border-slate-800 bg-[#0F172A] px-3 py-1.5 font-mono text-xs text-slate-300 md:inline-flex">
                  <CalendarIcon className="h-3.5 w-3.5 text-cyan-300" />
                  <span>{formattedDate}</span>
                </div>

                {/* System Status Indicator (Live FastAPI Health) */}
                <SystemHealthBadge
                  snapshot={snapshot}
                  onRefresh={onRefreshHealth}
                />

                {/* Notification Bell + Popover */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setNotificationsOpen((prev) => !prev)}
                    aria-label="Toggle simulated notifications"
                    className="relative inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-[#0F172A] text-slate-200 transition hover:border-cyan-400/40 hover:text-cyan-200"
                  >
                    <BellIcon className="h-4 w-4" />
                    {unreadCount > 0 && (
                      <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-400 px-1 font-mono text-[10px] font-bold text-slate-950">
                        {unreadCount}
                      </span>
                    )}
                  </button>

                  {notificationsOpen && (
                    <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-cyan-400/25 bg-[#0F172A] p-3.5 shadow-2xl shadow-black/70">
                      <div className="mb-2.5 flex items-center justify-between border-b border-slate-800 pb-2">
                        <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                          Simulated Alerts ({city})
                        </span>
                        <button
                          type="button"
                          onClick={() => setUnreadCleared(true)}
                          className="text-[11px] font-medium text-slate-400 hover:text-teal-300"
                        >
                          Mark read
                        </button>
                      </div>
                      <div className="space-y-2">
                        {notifications.slice(0, 3).map((item) => (
                          <div
                            key={item.id}
                            className="rounded-xl border border-slate-800 bg-[#0B1120] p-2.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <p className="text-xs font-semibold text-slate-100">
                                {item.title}
                              </p>
                              <span className="shrink-0 font-mono text-[10px] text-slate-500">
                                {item.timestamp_label}
                              </span>
                            </div>
                            <p className="mt-1 text-[11px] text-slate-400">
                              {item.detail}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </header>

          <main className="flex-1 px-4 py-6 lg:px-8 lg:py-7">{children}</main>
        </div>
      </div>
    </div>
  );
}
