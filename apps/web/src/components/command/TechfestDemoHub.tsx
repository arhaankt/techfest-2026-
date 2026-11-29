"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import type { CommandNavSection } from "@/components/shell/CommandShell";
import {
  fetchTechfestReadiness,
  runDemoSampleVideo,
  type HealthStatusTag,
  type ReadinessStatus,
  type TechfestReadinessResponse,
} from "@/services/api/demo";
import { verifyEprLedger, type EprLedgerVerificationResult } from "@/services/api/epr";

interface TechfestDemoHubProps {
  city: CityId;
  demoMode: boolean;
  presentationMode?: boolean;
  onToggleDemoMode: () => void;
  onTogglePresentationMode?: () => void;
  onNavigateSection: (section: CommandNavSection) => void;
}

type DemoSubTab = "walkthrough" | "readiness" | "architecture";

const STATUS_BADGE_CLASS: Record<ReadinessStatus, string> = {
  CONNECTED: "border-emerald-400/50 bg-emerald-500/15 text-emerald-200",
  AVAILABLE: "border-cyan-400/50 bg-cyan-500/15 text-cyan-200",
  SIMULATED: "border-amber-400/45 bg-amber-500/15 text-amber-200",
  UNAVAILABLE: "border-slate-600 bg-slate-800/80 text-slate-300",
  "PENDING HARDWARE": "border-rose-400/45 bg-rose-950/50 text-rose-200",
};

const HEALTH_TAG_ORDER: HealthStatusTag[] = [
  "LIVE",
  "RECORDED",
  "AI ESTIMATE",
  "SIMULATED",
  "UNAVAILABLE",
  "PENDING HARDWARE",
];

const HEALTH_TAG_CLASS: Record<HealthStatusTag, string> = {
  LIVE: "border-emerald-400/55 bg-emerald-500/15 text-emerald-200",
  RECORDED: "border-cyan-400/55 bg-cyan-500/15 text-cyan-200",
  "AI ESTIMATE": "border-indigo-400/55 bg-indigo-500/15 text-indigo-200",
  SIMULATED: "border-amber-400/55 bg-amber-500/15 text-amber-200",
  UNAVAILABLE: "border-slate-600 bg-slate-800/80 text-slate-300",
  "PENDING HARDWARE": "border-rose-400/55 bg-rose-950/55 text-rose-200",
};

export function TechfestDemoHub({
  city,
  demoMode,
  presentationMode = false,
  onToggleDemoMode,
  onTogglePresentationMode,
  onNavigateSection,
}: TechfestDemoHubProps) {
  const [subTab, setSubTab] = useState<DemoSubTab>("walkthrough");
  const [readiness, setReadiness] = useState<TechfestReadinessResponse | null>(null);
  const [completedSteps, setCompletedSteps] = useState<Record<number, boolean>>({});
  const [sampleResult, setSampleResult] = useState<string | null>(null);
  const [ledgerVerify, setLedgerVerify] = useState<EprLedgerVerificationResult | null>(null);
  const [busySample, setBusySample] = useState(false);
  const [busyVerify, setBusyVerify] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReadiness = useCallback(async () => {
    try {
      const data = await fetchTechfestReadiness();
      setReadiness(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load system readiness snapshot.");
    }
  }, []);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness]);

  const toggleStepDone = (num: number) => {
    setCompletedSteps((prev) => ({ ...prev, [num]: !prev[num] }));
  };

  const handleRunSampleVideo = async () => {
    setBusySample(true);
    setError(null);
    try {
      const boomId = city === "mumbai" ? "M01" : "J01";
      const res = await runDemoSampleVideo(city, boomId);
      setSampleResult(
        `${res.video_analysis.id} (${res.sample_label}): ${res.message}`,
      );
      setCompletedSteps((prev) => ({ ...prev, 1: true, 2: true }));
      await loadReadiness();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sample video run failed.");
    } finally {
      setBusySample(false);
    }
  };

  const handleVerifyLedger = async () => {
    setBusyVerify(true);
    try {
      const res = await verifyEprLedger();
      setLedgerVerify(res);
      setCompletedSteps((prev) => ({ ...prev, 7: true }));
      await loadReadiness();
    } catch (err) {
      setError(err instanceof Error ? err.message : "SHA-256 verification failed.");
    } finally {
      setBusyVerify(false);
    }
  };

  const stepsDoneCount = Object.values(completedSteps).filter(Boolean).length;

  return (
    <div className="space-y-5 text-xs">
      {/* Top Presentation Header */}
      <section className="rounded-2xl border border-cyan-500/35 bg-[#0F172A]/95 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-200">
                STAGE 11 · TECHFEST PRESENTATION HUB
              </span>
              <span className="rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-200">
                {readiness?.overall_demo_status ?? "SYNCING READINESS..."}
              </span>
            </div>
            <h1 className="text-lg font-semibold text-slate-100">
              TideLoop OS 2.0 (SEA_CURE) — Demonstration Mode, Architecture &amp; System Readiness
            </h1>
            <p className="max-w-3xl text-slate-400">
              Demonstrate the complete end-to-end river cleanup workflow cleanly without physical
              CCTV cameras, USB phone pairing, or river visits. Every subsystem displays its true
              provenance label (`LIVE`, `RECORDED VIDEO ANALYSIS`, `AI ESTIMATE`, `MANUALLY CONFIRMED`,
              `MEASURED`, `SIMULATED`, or `PENDING HARDWARE`).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onTogglePresentationMode && (
              <button
                type="button"
                onClick={onTogglePresentationMode}
                className={`rounded-xl border px-3.5 py-2 font-semibold transition ${
                  presentationMode
                    ? "border-teal-400/60 bg-teal-500/20 text-teal-100"
                    : "border-indigo-400/50 bg-indigo-500/20 text-indigo-100 hover:bg-indigo-500/30"
                }`}
              >
                {presentationMode ? "Exit Full-Screen Presentation" : "Launch Full-Screen Presentation"}
              </button>
            )}
            <button
              type="button"
              onClick={onToggleDemoMode}
              className={`rounded-xl border px-3.5 py-2 font-semibold transition ${
                demoMode
                  ? "border-amber-400/60 bg-amber-500/20 text-amber-100"
                  : "border-slate-700 bg-[#0B1120] text-slate-200 hover:border-cyan-400/40"
              }`}
            >
              Demo Mode: {demoMode ? "ON" : "OFF"}
            </button>
            <button
              type="button"
              onClick={() => void loadReadiness()}
              className="rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 font-semibold text-cyan-100 hover:bg-cyan-500/25"
            >
              Refresh Live Status
            </button>
          </div>
        </div>

        {/* Sub-tab navigation */}
        <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-800 pt-3">
          <button
            type="button"
            onClick={() => setSubTab("walkthrough")}
            className={`rounded-xl px-4 py-2 font-semibold transition ${
              subTab === "walkthrough"
                ? "border border-cyan-400/50 bg-cyan-500/20 text-cyan-100"
                : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
            }`}
          >
            1. Guided Demo Walkthrough ({stepsDoneCount}/8)
          </button>
          <button
            type="button"
            onClick={() => setSubTab("readiness")}
            className={`rounded-xl px-4 py-2 font-semibold transition ${
              subTab === "readiness"
                ? "border border-teal-400/50 bg-teal-500/20 text-teal-100"
                : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
            }`}
          >
            2. System Readiness Panel
          </button>
          <button
            type="button"
            onClick={() => setSubTab("architecture")}
            className={`rounded-xl px-4 py-2 font-semibold transition ${
              subTab === "architecture"
                ? "border border-indigo-400/50 bg-indigo-500/20 text-indigo-100"
                : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
            }`}
          >
            3. System Architecture &amp; Deployment
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-rose-500/45 bg-rose-950/35 px-3 py-2 text-rose-200">
            {error}
          </div>
        )}
      </section>

      {/* TAB 1: GUIDED 8-STEP WALKTHROUGH */}
      {subTab === "walkthrough" && (
        <section className="space-y-3">
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {/* Step 1 */}
            <WalkthroughCard
              step={1}
              title="Recorded River Video Upload (Primary CV Demo)"
              badge="RECORDED VIDEO ANALYSIS"
              done={Boolean(completedSteps[1])}
              onToggleDone={() => toggleStepDone(1)}
              description={`Upload an MP4 or click below to analyze a built-in labeled sample MP4 for ${city.toUpperCase()} without physical cameras. Current stored runs: ${readiness?.total_recorded_videos ?? 0}.`}
            >
              <button
                type="button"
                disabled={busySample}
                onClick={() => void handleRunSampleVideo()}
                className="rounded-lg border border-teal-400/50 bg-teal-500/20 px-3 py-1.5 font-semibold text-teal-100 disabled:opacity-45"
              >
                {busySample ? "Generating & Processing MP4..." : "Analyze Built-in Sample MP4"}
              </button>
              <button
                type="button"
                onClick={() => onNavigateSection("cctv")}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-100"
              >
                Open CCTV Monitoring →
              </button>
            </WalkthroughCard>

            {/* Step 2 */}
            <WalkthroughCard
              step={2}
              title="Computer Vision & Honest Model Status"
              badge={readiness?.yolo_detection_label ?? "DETECTION UNAVAILABLE"}
              done={Boolean(completedSteps[2])}
              onToggleDone={() => toggleStepDone(2)}
              description="VisionEngine extracts real video frames via OpenCV and checks YOLO_MODEL_PATH. When trained waste weights are absent, it honestly displays DETECTION UNAVAILABLE with zero fake boxes."
            >
              <button
                type="button"
                onClick={() => onNavigateSection("cctv")}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-100"
              >
                Inspect Model Banner →
              </button>
            </WalkthroughCard>

            {/* Step 3 */}
            <WalkthroughCard
              step={3}
              title="Field Worker Submission & Gemini Vision"
              badge={readiness?.gemini_configured ? "AI ESTIMATE" : "UNAVAILABLE"}
              done={Boolean(completedSteps[3])}
              onToggleDone={() => toggleStepDone(3)}
              description={`Open /field on desktop or phone to upload a waste photograph, acquire browser GPS (when permitted), and run Gemini Vision estimates. Stored submissions: ${readiness?.total_field_submissions ?? 0}.`}
            >
              <Link
                href="/field"
                className="rounded-lg border border-teal-400/45 bg-teal-500/20 px-3 py-1.5 font-semibold text-teal-100"
              >
                Open Field PWA (/field) →
              </Link>
              <Link
                href="/camera"
                className="rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 font-semibold text-amber-100"
              >
                Optional /camera Test →
              </Link>
            </WalkthroughCard>

            {/* Step 4 */}
            <WalkthroughCard
              step={4}
              title="Worker Classification Confirmation"
              badge="MANUALLY CONFIRMED"
              done={Boolean(completedSteps[4])}
              onToggleDone={() => toggleStepDone(4)}
              description="Workers verify or adjust Cat I / II / III & fouling % before downstream EPR batch creation is unlocked. AI visual estimates remain separated from confirmed compositions."
            >
              <button
                type="button"
                onClick={() => onNavigateSection("field")}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-100"
              >
                Open Field Operations →
              </button>
            </WalkthroughCard>

            {/* Step 5 */}
            <WalkthroughCard
              step={5}
              title="Unique EPR Waste Batch Creation"
              badge="EPR-{CITY}-..."
              done={Boolean(completedSteps[5])}
              onToggleDone={() => toggleStepDone(5)}
              description={`Confirmed field submissions generate unique non-overwriting EPR batch IDs synced directly to the SQLite/PostgreSQL ledger. Recorded batches: ${readiness?.total_epr_batches ?? 0}.`}
            >
              <button
                type="button"
                onClick={() => onNavigateSection("epr")}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-100"
              >
                Open EPR Digital Ledger →
              </button>
            </WalkthroughCard>

            {/* Step 6 */}
            <WalkthroughCard
              step={6}
              title="Measured Weighbridge Entry (No Fake Weight)"
              badge="MEASURED vs NOT WEIGHED"
              done={Boolean(completedSteps[6])}
              onToggleDone={() => toggleStepDone(6)}
              description="Batches stay explicitly labeled NOT WEIGHED until an operator enters an actual scale or weighbridge measurement. Pixel area & AI % are never converted into kilograms."
            >
              <button
                type="button"
                onClick={() => onNavigateSection("epr")}
                className="rounded-lg border border-teal-400/45 bg-teal-500/15 px-3 py-1.5 font-semibold text-teal-100"
              >
                Record Scale Weight →
              </button>
            </WalkthroughCard>

            {/* Step 7 */}
            <WalkthroughCard
              step={7}
              title="Processing Journey & SHA-256 Chain Verification"
              badge={readiness?.ledger_integrity_status ?? "EMPTY"}
              done={Boolean(completedSteps[7])}
              onToggleDone={() => toggleStepDone(7)}
              description="Track COLLECTED → PROCESSED stages across VERIFIED or UNVERIFIED demo destinations, export CSVs, and verify the tamper-evident SHA-256 event chain."
            >
              <button
                type="button"
                disabled={busyVerify}
                onClick={() => void handleVerifyLedger()}
                className="rounded-lg border border-emerald-400/45 bg-emerald-500/15 px-3 py-1.5 font-semibold text-emerald-100 disabled:opacity-45"
              >
                {busyVerify ? "Verifying Chain..." : "Verify SHA-256 Chain Live"}
              </button>
              <button
                type="button"
                onClick={() => onNavigateSection("epr")}
                className="rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-1.5 text-slate-200"
              >
                Inspect Audit Trail →
              </button>
            </WalkthroughCard>

            {/* Step 8 */}
            <WalkthroughCard
              step={8}
              title="Risk Prediction & Telegram Alert Workflow"
              badge={readiness?.telegram_configured ? "TELEGRAM CONFIGURED" : "NOT CONFIGURED"}
              done={Boolean(completedSteps[8])}
              onToggleDone={() => toggleStepDone(8)}
              description="Combine live Open-Meteo weather with optional Monsoon Simulation overrides (SIMULATED) and verify deduplicated alerts in the Alert Centre."
            >
              <button
                type="button"
                onClick={() => onNavigateSection("risk")}
                className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-100"
              >
                Open Risk Prediction →
              </button>
              <button
                type="button"
                onClick={() => onNavigateSection("alerts")}
                className="rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 font-semibold text-amber-100"
              >
                Open Alert Centre →
              </button>
            </WalkthroughCard>
          </div>

          {sampleResult && (
            <div className="rounded-xl border border-teal-400/45 bg-teal-950/35 px-4 py-3 font-mono text-[11px] text-teal-100">
              {sampleResult}
            </div>
          )}

          {ledgerVerify && (
            <div className="rounded-xl border border-emerald-400/45 bg-emerald-950/35 px-4 py-3 font-mono text-[11px] text-emerald-100">
              SHA-256 Verification: {ledgerVerify.integrity_status} — {ledgerVerify.summary}
            </div>
          )}
        </section>
      )}

      {/* TAB 2: SYSTEM READINESS & HEALTH REPORT */}
      {subTab === "readiness" && (
        <div className="space-y-4">
          {/* 6-Status System Health Provenance Summary */}
          <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/95 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300">
                  System Health &amp; Truthfulness Report (6 Canonical Provenance Statuses)
                </h3>
                <p className="mt-0.5 text-[11px] text-slate-400">
                  Accurately distinguishes live feeds, prerecorded clips, AI estimates, simulations, unconfigured keys, and pending field hardware.
                </p>
              </div>
              {readiness?.generated_at && (
                <span className="font-mono text-[10px] text-slate-400">
                  Checked: {new Date(readiness.generated_at).toLocaleString()}
                </span>
              )}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {HEALTH_TAG_ORDER.map((tag) => (
                <span
                  key={tag}
                  className={`rounded-full border px-3 py-1 font-mono text-[10px] font-bold ${HEALTH_TAG_CLASS[tag]}`}
                >
                  {tag}: {readiness?.health_status_counts?.[tag] ?? 0}
                </span>
              ))}
            </div>
          </section>

          <section className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {(readiness?.components ?? []).map((comp) => (
              <article
                key={comp.key}
                className="flex flex-col justify-between space-y-2.5 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold text-slate-100">{comp.name}</h3>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${
                          HEALTH_TAG_CLASS[comp.health_status_tag] ??
                          STATUS_BADGE_CLASS[comp.status]
                        }`}
                      >
                        {comp.health_status_tag}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-semibold ${
                          STATUS_BADGE_CLASS[comp.status]
                        }`}
                      >
                        {comp.status}
                      </span>
                    </div>
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-cyan-300">
                    Label: {comp.provenance_label}
                  </p>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">
                    {comp.detail}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigateSection(comp.target_section as CommandNavSection)}
                  className="self-start rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:border-cyan-400/40"
                >
                  Open Module →
                </button>
              </article>
            ))}
          </section>

          {/* Deployment & Security Readiness Checklist */}
          <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5">
            <h3 className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-300">
              Deployment &amp; Security Readiness Checks
            </h3>
            <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {(readiness?.deployment_checklist ?? []).map((chk) => (
                <div
                  key={chk.item}
                  className="rounded-xl border border-slate-800 bg-[#0B1120] p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{chk.item}</span>
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold ${
                        chk.status === "OK" || chk.status === "CONFIGURED"
                          ? "border-emerald-400/45 bg-emerald-500/15 text-emerald-200"
                          : "border-amber-400/45 bg-amber-500/15 text-amber-200"
                      }`}
                    >
                      {chk.status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{chk.detail}</p>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: SYSTEM ARCHITECTURE & DATA FLOW */}
      {subTab === "architecture" && (
        <section className="space-y-4 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              TideLoop OS 2.0 — End-to-End Modular Architecture
            </h3>
            <p className="mt-1 text-slate-400">
              How field captures, recorded MP4 footage, environmental APIs, GIS routing, Telegram alerts, and the SHA-256 EPR Digital Ledger connect.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <ArchBox
              layer="1. Capture & Edge Inputs"
              tone="cyan"
              items={[
                "Recorded MP4 Upload (Primary CV Demo)",
                "Field PWA (/field) Photo + GPS",
                "Optional Mobile Live Camera (/camera WS)",
                "Optional Municipal RTSP Streams",
              ]}
            />
            <ArchBox
              layer="2. FastAPI Intelligence Core"
              tone="teal"
              items={[
                "VisionEngine (OpenCV / YOLO / ByteTrack)",
                "Gemini Vision REST (Backend Key Only)",
                "Environmental Risk (Open-Meteo + Rules)",
                "GIS Routing (OSRM / Haversine + Zones)",
              ]}
            />
            <ArchBox
              layer="3. Persistence & Audit Integrity"
              tone="indigo"
              items={[
                "SQLAlchemy ORM (SQLite -> PostgreSQL)",
                "Field -> Worker Confirm -> EPR Batch",
                "Weighbridge MEASURED Tonnage Table",
                "Append-Only SHA-256 Hash-Chained Ledger",
              ]}
            />
            <ArchBox
              layer="4. Municipal Control & Outputs"
              tone="amber"
              items={[
                "Command Centre (/) Unified Dashboard",
                "Alert Centre + Deduplicated Telegram Bot",
                "6-Scope EPR CSV & Video Report Exports",
                "Strict Provenance Labels Everywhere",
              ]}
            />
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-4">
            <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              Strict Data Truthfulness Guarantee
            </p>
            <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 text-[11px] text-slate-300">
              <p><strong className="text-teal-300">LIVE / CONNECTED:</strong> Open-Meteo observations, verified GPS, live verified frames.</p>
              <p><strong className="text-cyan-300">AI ESTIMATE / CV ESTIMATE:</strong> Gemini % breakdown &amp; 2D ROI coverage — never kg.</p>
              <p><strong className="text-emerald-300">MEASURED / MANUALLY CONFIRMED:</strong> Physical weighbridge kg &amp; worker sign-off.</p>
              <p><strong className="text-amber-300">SIMULATED / SAMPLE:</strong> Monsoon test scenarios, seeded booms, and demo clips.</p>
              <p><strong className="text-slate-300">RECORDED VIDEO ANALYSIS:</strong> Prerecorded MP4 timestamps — never live wall-clock time.</p>
              <p><strong className="text-rose-300">DETECTION UNAVAILABLE / PENDING HARDWARE:</strong> Missing .pt weights or offline CCTV slots.</p>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

function WalkthroughCard({
  step,
  title,
  badge,
  description,
  done,
  onToggleDone,
  children,
}: {
  step: number;
  title: string;
  badge: string;
  description: string;
  done: boolean;
  onToggleDone: () => void;
  children: React.ReactNode;
}) {
  return (
    <article
      className={`flex flex-col justify-between space-y-3 rounded-2xl border p-4 transition ${
        done
          ? "border-emerald-500/45 bg-emerald-950/15"
          : "border-slate-800/90 bg-[#0F172A]/90"
      }`}
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full border border-cyan-400/50 bg-cyan-500/20 font-mono text-[11px] font-bold text-cyan-100">
              {step}
            </span>
            <h3 className="font-semibold text-slate-100">{title}</h3>
          </div>
          <span className="rounded border border-slate-700 bg-[#0B1120] px-2 py-0.5 font-mono text-[10px] text-cyan-200">
            {badge}
          </span>
        </div>
        <p className="text-[11px] leading-relaxed text-slate-300">{description}</p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2.5">
        <div className="flex flex-wrap gap-2">{children}</div>
        <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-400">
          <input type="checkbox" checked={done} onChange={onToggleDone} />
          <span>{done ? "Presented" : "Mark done"}</span>
        </label>
      </div>
    </article>
  );
}

function ArchBox({
  layer,
  tone,
  items,
}: {
  layer: string;
  tone: "cyan" | "teal" | "indigo" | "amber";
  items: string[];
}) {
  const toneClass =
    tone === "cyan"
      ? "border-cyan-500/40 text-cyan-200"
      : tone === "teal"
        ? "border-teal-500/40 text-teal-200"
        : tone === "indigo"
          ? "border-indigo-500/40 text-indigo-200"
          : "border-amber-500/40 text-amber-200";
  return (
    <div className={`rounded-xl border bg-[#0B1120] p-3.5 ${toneClass}`}>
      <p className="font-mono text-[11px] font-bold uppercase tracking-wider">{layer}</p>
      <ul className="mt-2 space-y-1 text-[11px] text-slate-300">
        {items.map((it) => (
          <li key={it}>• {it}</li>
        ))}
      </ul>
    </div>
  );
}
