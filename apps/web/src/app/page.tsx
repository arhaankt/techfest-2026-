"use client";

import { useEffect, useState } from "react";
import { ActivityFeedPanel } from "@/components/command/ActivityFeedPanel";
import { AlertCentreSection } from "@/components/command/AlertCentreSection";
import { CctvPanelGrid } from "@/components/command/CctvPanelGrid";
import { CityEnvironmentPanel } from "@/components/command/CityEnvironmentPanel";
import { EprLedgerPanel } from "@/components/command/EprLedgerPanel";
import { FieldOperationsSection } from "@/components/command/FieldOperationsSection";
import { GisBoomMap } from "@/components/command/GisBoomMap";
import { KpiGrid } from "@/components/command/KpiGrid";
import { RiskMonitorPanel } from "@/components/command/RiskMonitorPanel";
import { SimulationControlsPanel } from "@/components/command/SimulationControlsPanel";
import { TechfestDemoHub } from "@/components/command/TechfestDemoHub";
import { UnifiedCctvSection } from "@/components/command/UnifiedCctvSection";
import { WeatherPanel } from "@/components/command/WeatherPanel";
import {
  CommandShell,
  type CommandNavSection,
} from "@/components/shell/CommandShell";
import { SystemHealthPanel } from "@/components/status/SystemHealthPanel";
import { useAlertCentre } from "@/hooks/useAlertCentre";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useCommandCentre } from "@/hooks/useCommandCentre";
import { useEnvironmentIntelligence } from "@/hooks/useEnvironmentIntelligence";
import { useGisWorkspace } from "@/hooks/useGisWorkspace";
import { useVisionSystem } from "@/hooks/useVisionSystem";
import {
  fetchTechfestReadiness,
  type TechfestReadinessResponse,
} from "@/services/api/demo";
import { fetchEprOverview, type EprDashboardStats } from "@/services/api/epr";
import type { ActivityItem, CityId } from "@/services/api/commandCentre";

const PRESENTATION_SLIDES: {
  id: number;
  label: string;
  section: CommandNavSection;
  talkingPoint: string;
}[] = [
  {
    id: 1,
    label: "1. Command Overview & Health",
    section: "dashboard",
    talkingPoint:
      "Start with live city telemetry, KPIs, and the 6-status System Health & Provenance Report.",
  },
  {
    id: 2,
    label: "2. Recorded Video & YOLO CV",
    section: "cctv",
    talkingPoint:
      "Play recorded river MP4, inspect bounding boxes with class + confidence, Pollution Report, and Before/After clips.",
  },
  {
    id: 3,
    label: "3. Environmental Risk Engine",
    section: "risk",
    talkingPoint:
      "Compare live Open-Meteo hydrology against explicit SIMULATED monsoon stress overrides.",
  },
  {
    id: 4,
    label: "4. GIS Map & Route Matrix",
    section: "gis",
    talkingPoint:
      "Inspect Mumbai/Jaipur boom network, OSRM collection routes, and restricted-zone avoidance.",
  },
  {
    id: 5,
    label: "5. Field PWA & Gemini AI",
    section: "field",
    talkingPoint:
      "Review field worker photo capture, Gemini AI estimate vs MANUALLY CONFIRMED composition.",
  },
  {
    id: 6,
    label: "6. EPR Digital Ledger & SHA-256",
    section: "epr",
    talkingPoint:
      "Trace waste batch IDs, weighbridge MEASURED kg (zero invented weight), and verify SHA-256 chain integrity.",
  },
  {
    id: 7,
    label: "7. Municipal Alert Centre",
    section: "alerts",
    talkingPoint:
      "Demonstrate deduplicated alert lifecycle (OPEN -> ACK -> RESOLVED) and verified Telegram bot status.",
  },
  {
    id: 8,
    label: "8. System Readiness & Summary",
    section: "demo",
    talkingPoint:
      "Conclude with live readiness snapshot, 6 truthfulness status tags, and deployment architecture.",
  },
];

export default function CommandCentrePage() {
  const [activeSection, setActiveSection] =
    useState<CommandNavSection>("dashboard");
  const [city, setCity] = useState<CityId>("mumbai");
  const [selectedBoomId, setSelectedBoomId] = useState<string | null>("M01");
  const [demoMode, setDemoMode] = useState<boolean>(false);
  const [presentationMode, setPresentationMode] = useState<boolean>(false);
  const [slideIdx, setSlideIdx] = useState<number>(0);

  const { snapshot: healthSnapshot, refresh: refreshHealth } =
    useBackendHealth();
  const env = useEnvironmentIntelligence(city);
  const simulationActive = env.overview?.simulation.enabled ?? false;

  const { payload, source, loading } = useCommandCentre(city, simulationActive);
  const vision = useVisionSystem(city);
  const gis = useGisWorkspace(city);
  const alertsCentre = useAlertCentre();
  const [eprStats, setEprStats] = useState<EprDashboardStats | null>(null);
  const [readiness, setReadiness] = useState<TechfestReadinessResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [eprRes, readyRes] = await Promise.all([
          fetchEprOverview({ city }),
          fetchTechfestReadiness(),
        ]);
        if (!cancelled) {
          setEprStats(eprRes.stats);
          setReadiness(readyRes);
        }
      } catch {
        if (!cancelled) {
          setEprStats(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [city, activeSection]);

  const jumpToSlide = (nextIdx: number) => {
    const bounded = Math.max(0, Math.min(PRESENTATION_SLIDES.length - 1, nextIdx));
    setSlideIdx(bounded);
    setActiveSection(PRESENTATION_SLIDES[bounded].section);
  };

  const togglePresentationMode = () => {
    setPresentationMode((prev) => {
      const next = !prev;
      if (next) {
        setDemoMode(true);
        const matchIdx = PRESENTATION_SLIDES.findIndex((s) => s.section === activeSection);
        setSlideIdx(matchIdx >= 0 ? matchIdx : 0);
        if (typeof document !== "undefined" && !document.fullscreenElement) {
          void document.documentElement.requestFullscreen?.().catch(() => {});
        }
      } else if (typeof document !== "undefined" && document.fullscreenElement) {
        void document.exitFullscreen?.().catch(() => {});
      }
      return next;
    });
  };

  useEffect(() => {
    const onFullscreenChange = () => {
      if (!document.fullscreenElement && presentationMode) {
        setPresentationMode(false);
      }
    };
    const onKeyDown = (ev: KeyboardEvent) => {
      if (!presentationMode) return;
      const tag = (ev.target as HTMLElement | null)?.tagName ?? "";
      if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
      if (ev.key === "ArrowRight") {
        ev.preventDefault();
        setSlideIdx((curr) => {
          const next = Math.min(PRESENTATION_SLIDES.length - 1, curr + 1);
          setActiveSection(PRESENTATION_SLIDES[next].section);
          return next;
        });
      } else if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        setSlideIdx((curr) => {
          const prev = Math.max(0, curr - 1);
          setActiveSection(PRESENTATION_SLIDES[prev].section);
          return prev;
        });
      }
    };
    document.addEventListener("fullscreenchange", onFullscreenChange);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("fullscreenchange", onFullscreenChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [presentationMode]);

  const handleCityChange = (nextCity: CityId) => {
    setCity(nextCity);
    setSelectedBoomId(nextCity === "mumbai" ? "M01" : "J01");
  };

  const handleHeaderMonsoonToggle = () => {
    const nextEnabled = !simulationActive;
    void env.applySimulation({
      city,
      enabled: nextEnabled,
      rainfall_profile: nextEnabled ? "heavy_rain" : "none",
      mumbai_high_tide: nextEnabled && city === "mumbai",
      simulated_boom_fill_pct: nextEnabled ? 85 : null,
      jaipur_heavy_runoff: nextEnabled && city === "jaipur",
    });
  };

  const combinedNotifications: ActivityItem[] = [
    ...(env.overview?.alerts.map((a) => ({
      id: a.id,
      category: "alert" as const,
      severity: a.severity,
      title: a.title,
      detail: a.detail,
      timestamp_label: new Date(a.created_at).toLocaleTimeString(),
      boom_id: null,
    })) ?? []),
    ...payload.activity_feed,
  ];

  return (
    <CommandShell
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      city={city}
      onSelectCity={handleCityChange}
      monsoonActive={simulationActive}
      onToggleMonsoon={handleHeaderMonsoonToggle}
      demoMode={demoMode}
      onToggleDemoMode={() => setDemoMode((v) => !v)}
      presentationMode={presentationMode}
      onTogglePresentationMode={togglePresentationMode}
      snapshot={healthSnapshot}
      onRefreshHealth={refreshHealth}
      notifications={combinedNotifications}
      openAlertsCount={alertsCentre.alertList?.open_count ?? 0}
    >
      <div className="space-y-6">
        {/* Smooth Full-Screen Presentation Deck Bar */}
        {presentationMode && (
          <section
            aria-label="Techfest fullscreen presentation deck controls"
            className="space-y-3 rounded-2xl border border-indigo-400/50 bg-[#0F172A]/95 px-4 py-3.5 shadow-xl shadow-black/40"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-indigo-400/50 bg-indigo-500/20 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-indigo-100">
                    PRESENTATION SLIDE {slideIdx + 1} / {PRESENTATION_SLIDES.length}
                  </span>
                  <span className="font-semibold text-slate-100">
                    {PRESENTATION_SLIDES[slideIdx]?.label}
                  </span>
                </div>
                <p className="text-xs text-slate-300">
                  {PRESENTATION_SLIDES[slideIdx]?.talkingPoint}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={slideIdx <= 0}
                  onClick={() => jumpToSlide(slideIdx - 1)}
                  className="rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-1.5 font-semibold text-slate-200 disabled:opacity-40"
                >
                  ← Prev
                </button>
                <button
                  type="button"
                  disabled={slideIdx >= PRESENTATION_SLIDES.length - 1}
                  onClick={() => jumpToSlide(slideIdx + 1)}
                  className="rounded-lg border border-cyan-400/50 bg-cyan-500/20 px-3 py-1.5 font-semibold text-cyan-100 disabled:opacity-40"
                >
                  Next →
                </button>
                <button
                  type="button"
                  onClick={togglePresentationMode}
                  className="rounded-lg border border-rose-400/45 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-100"
                >
                  Exit Fullscreen
                </button>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 border-t border-slate-800 pt-2.5">
              {PRESENTATION_SLIDES.map((s, idx) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => jumpToSlide(idx)}
                  className={`rounded-lg border px-2.5 py-1 font-mono text-[10px] font-semibold transition ${
                    idx === slideIdx
                      ? "border-teal-400/60 bg-teal-500/20 text-teal-100"
                      : "border-slate-800 bg-[#0B1120] text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </section>
        )}

        {/* Techfest Demonstration Mode Banner */}
        {demoMode && !presentationMode && (
          <section
            role="status"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/50 bg-cyan-950/35 px-4 py-3 text-xs text-cyan-100"
          >
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="rounded-full border border-cyan-400/60 bg-cyan-500/25 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-100">
                TECHFEST DEMO MODE
              </span>
              <span>
                Guided live presentation active for{" "}
                <strong>{city === "mumbai" ? "Mumbai" : "Jaipur"}</strong> — zero physical
                cameras required. Sample/simulated sources stay explicitly labeled.
              </span>
            </div>
            <div className="flex gap-2">
              {activeSection !== "demo" && (
                <button
                  type="button"
                  onClick={() => setActiveSection("demo")}
                  className="rounded-lg border border-teal-400/50 bg-teal-500/20 px-3 py-1 font-semibold text-teal-100"
                >
                  Open Demo Walkthrough →
                </button>
              )}
              <button
                type="button"
                onClick={() => setDemoMode(false)}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1 font-semibold text-cyan-100"
              >
                Exit Demo Mode
              </button>
            </div>
          </section>
        )}

        {/* Simulation Mode Active Banner */}
        {simulationActive && (
          <section
            role="status"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-400/50 bg-amber-950/35 px-4 py-3 text-xs text-amber-100"
          >
            <div className="flex items-center gap-2.5">
              <span className="rounded-full border border-amber-400/60 bg-amber-500/25 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-amber-200">
                SIMULATION MODE
              </span>
              <span>
                Extreme weather / monsoon simulation is overriding live inputs for{" "}
                <strong>{city === "mumbai" ? "Mumbai" : "Jaipur"}</strong>.
              </span>
            </div>
            <button
              type="button"
              onClick={handleHeaderMonsoonToggle}
              className="rounded-lg border border-amber-400/40 bg-amber-500/20 px-3 py-1 font-semibold text-amber-100 hover:bg-amber-500/30"
            >
              Return to Live Data
            </button>
          </section>
        )}

        {/* Provenance Strip */}
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/20 bg-[#0F172A]/90 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <span className="rounded-full border border-teal-400/35 bg-teal-500/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-teal-200">
              Live Open-Meteo + GIS Routing + CV
            </span>
            <span className="text-slate-300">
              Weather forecasts come live from Open-Meteo; GIS facility directories, GPS positions, and municipal totals remain demonstration data until field hardware connects.
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
            <span className="rounded-lg border border-slate-800 bg-[#0B1120] px-2.5 py-1 text-slate-300">
              Region: {payload.city_label}
            </span>
            <span className="rounded-lg border border-slate-800 bg-[#0B1120] px-2.5 py-1 text-teal-300">
              {loading
                ? "Syncing..."
                : source === "fastapi"
                  ? "API: FastAPI Connected"
                  : "SIMULATED FALLBACK (API Offline)"}
            </span>
          </div>
        </section>

        {/* KPI Cards visible on Dashboard & Risk views */}
        {(activeSection === "dashboard" || activeSection === "risk") && (
          <KpiGrid payload={payload} envOverview={env.overview} eprStats={eprStats} />
        )}

        {/* Primary Dashboard View */}
        {activeSection === "dashboard" && (
          <>
            <div className="grid gap-6 xl:grid-cols-2">
              <WeatherPanel
                overview={env.overview}
                loading={env.loading}
                error={env.error}
                onRefreshWeather={() => void env.refresh(true)}
              />
              <CityEnvironmentPanel overview={env.overview} />
            </div>

            <SimulationControlsPanel
              city={city}
              simulation={env.overview?.simulation ?? null}
              updating={env.updatingSim}
              onApplySimulation={env.applySimulation}
            />

            <div className="grid gap-6 xl:grid-cols-[1.35fr_1fr]">
              <GisBoomMap
                city={city}
                cityLabel={payload.city_label}
                fallbackBooms={payload.booms}
                workspace={gis.workspace}
                routeResult={gis.routeResult}
                routing={gis.routing}
                selectedBoomId={selectedBoomId}
                onSelectBoom={setSelectedBoomId}
                onOpenFullGis={() => setActiveSection("gis")}
                onComputeRoute={gis.computeRoute}
                onAddCollection={gis.addCollection}
                onPatchBoom={gis.patchBoom}
                onAddRestrictedZone={gis.addRestrictedZone}
                onToggleRestrictedZone={gis.toggleRestrictedZone}
                onSendVehicleGps={gis.sendVehicleGps}
              />
              <RiskMonitorPanel overview={env.overview} />
            </div>

            <div className="grid gap-6 xl:grid-cols-[1.35fr_1fr]">
              <CctvPanelGrid
                city={city}
                cameras={payload.cameras}
                backendCameras={vision.cameras}
                visionStatus={vision.status}
                selectedBoomId={selectedBoomId}
                onSelectBoom={setSelectedBoomId}
                onOpenVisionWorkspace={() => setActiveSection("cctv")}
              />
              <ActivityFeedPanel
                items={payload.activity_feed}
                envAlerts={env.overview?.alerts ?? []}
                onSelectBoom={setSelectedBoomId}
              />
            </div>

            <SystemHealthPanel
              snapshot={healthSnapshot}
              onRefresh={refreshHealth}
              readiness={readiness}
            />
          </>
        )}

        {/* Dedicated Unified 3-Tab CCTV & AI Vision Workspace */}
        {activeSection === "cctv" && (
          <UnifiedCctvSection
            city={city}
            booms={payload.booms}
            cameras={payload.cameras}
            vision={vision}
            selectedBoomId={selectedBoomId}
            onSelectBoom={setSelectedBoomId}
          />
        )}

        {/* Dedicated GIS Map & Smart Waste Routing View */}
        {activeSection === "gis" && (
          <GisBoomMap
            city={city}
            cityLabel={payload.city_label}
            fallbackBooms={payload.booms}
            workspace={gis.workspace}
            routeResult={gis.routeResult}
            routing={gis.routing}
            selectedBoomId={selectedBoomId}
            onSelectBoom={setSelectedBoomId}
            expanded
            onComputeRoute={gis.computeRoute}
            onAddCollection={gis.addCollection}
            onPatchBoom={gis.patchBoom}
            onAddRestrictedZone={gis.addRestrictedZone}
            onToggleRestrictedZone={gis.toggleRestrictedZone}
            onSendVehicleGps={gis.sendVehicleGps}
          />
        )}

        {/* Dedicated Risk Prediction & Environmental Intelligence View */}
        {activeSection === "risk" && (
          <div className="space-y-6">
            <div className="grid gap-6 xl:grid-cols-2">
              <WeatherPanel
                overview={env.overview}
                loading={env.loading}
                error={env.error}
                onRefreshWeather={() => void env.refresh(true)}
              />
              <CityEnvironmentPanel overview={env.overview} />
            </div>

            <SimulationControlsPanel
              city={city}
              simulation={env.overview?.simulation ?? null}
              updating={env.updatingSim}
              onApplySimulation={env.applySimulation}
            />

            <div className="grid gap-6 xl:grid-cols-[1.2fr_1fr]">
              <RiskMonitorPanel overview={env.overview} />
              <ActivityFeedPanel
                items={payload.activity_feed}
                envAlerts={env.overview?.alerts ?? []}
                onSelectBoom={(boomId) => {
                  setSelectedBoomId(boomId);
                  setActiveSection("gis");
                }}
              />
            </div>
          </div>
        )}

        {/* Dedicated EPR Digital Ledger View */}
        {activeSection === "epr" && (
          <EprLedgerPanel
            defaultCity={city}
            onNavigateToField={() => setActiveSection("field")}
          />
        )}

        {/* Dedicated Central Field Operations View */}
        {activeSection === "field" && (
          <FieldOperationsSection
            city={city}
            onOpenEprLedger={() => setActiveSection("epr")}
          />
        )}

        {/* Dedicated Alert Centre & Telegram Response View */}
        {activeSection === "alerts" && (
          <AlertCentreSection
            cityFilter={alertsCentre.cityFilter}
            onCityFilterChange={alertsCentre.setCityFilter}
            severityFilter={alertsCentre.severityFilter}
            onSeverityFilterChange={alertsCentre.setSeverityFilter}
            statusFilter={alertsCentre.statusFilter}
            onStatusFilterChange={alertsCentre.setStatusFilter}
            telegramStatus={alertsCentre.telegramStatus}
            testResult={alertsCentre.testResult}
            testingTelegram={alertsCentre.testingTelegram}
            alertList={alertsCentre.alertList}
            loading={alertsCentre.loading}
            error={alertsCentre.error}
            onRefresh={() => void alertsCentre.refresh()}
            onTestTelegram={alertsCentre.runTelegramTest}
            onAcknowledge={alertsCentre.acknowledge}
            onResolve={alertsCentre.resolve}
          />
        )}

        {/* Stage 11 Techfest Demo, Readiness & System Architecture View */}
        {activeSection === "demo" && (
          <TechfestDemoHub
            city={city}
            demoMode={demoMode}
            presentationMode={presentationMode}
            onToggleDemoMode={() => setDemoMode((v) => !v)}
            onTogglePresentationMode={togglePresentationMode}
            onNavigateSection={setActiveSection}
          />
        )}
      </div>
    </CommandShell>
  );
}
