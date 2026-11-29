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
import { useAlertCentre } from "@/hooks/useAlertCentre";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useCommandCentre } from "@/hooks/useCommandCentre";
import { useEnvironmentIntelligence } from "@/hooks/useEnvironmentIntelligence";
import { useGisWorkspace } from "@/hooks/useGisWorkspace";
import { useVisionSystem } from "@/hooks/useVisionSystem";
import { fetchEprOverview, type EprDashboardStats } from "@/services/api/epr";
import type { ActivityItem, CityId } from "@/services/api/commandCentre";

export default function CommandCentrePage() {
  const [activeSection, setActiveSection] =
    useState<CommandNavSection>("dashboard");
  const [city, setCity] = useState<CityId>("mumbai");
  const [selectedBoomId, setSelectedBoomId] = useState<string | null>("M01");
  const [demoMode, setDemoMode] = useState<boolean>(false);

  const { snapshot: healthSnapshot, refresh: refreshHealth } =
    useBackendHealth();
  const env = useEnvironmentIntelligence(city);
  const simulationActive = env.overview?.simulation.enabled ?? false;

  const { payload, source, loading } = useCommandCentre(city, simulationActive);
  const vision = useVisionSystem(city);
  const gis = useGisWorkspace(city);
  const alertsCentre = useAlertCentre();
  const [eprStats, setEprStats] = useState<EprDashboardStats | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const res = await fetchEprOverview({ city });
        if (!cancelled) {
          setEprStats(res.stats);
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
      snapshot={healthSnapshot}
      onRefreshHealth={refreshHealth}
      notifications={combinedNotifications}
      openAlertsCount={alertsCentre.alertList?.open_count ?? 0}
    >
      <div className="space-y-6">
        {/* Techfest Demonstration Mode Banner */}
        {demoMode && (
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
            onToggleDemoMode={() => setDemoMode((v) => !v)}
            onNavigateSection={setActiveSection}
          />
        )}
      </div>
    </CommandShell>
  );
}
