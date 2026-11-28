/* eslint-disable @next/next/no-img-element */
"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import {
  createEprBatchFromField,
  fetchEprOverview,
  type EprBatchView,
} from "@/services/api/epr";
import {
  fetchFieldStats,
  resolveFieldImageUrl,
  type FieldOperationsStats,
  type FieldSubmissionView,
} from "@/services/api/field";
import { RefreshIcon, SmartphoneIcon } from "@/components/ui/Icons";

interface FieldOperationsSectionProps {
  city: CityId;
  onOpenEprLedger?: () => void;
}

export function FieldOperationsSection({
  city,
  onOpenEprLedger,
}: FieldOperationsSectionProps) {
  const [scope, setScope] = useState<"city" | "all">("all");
  const [stats, setStats] = useState<FieldOperationsStats | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [linkedBatch, setLinkedBatch] = useState<EprBatchView | null>(null);
  const [creatingBatch, setCreatingBatch] = useState(false);
  const [batchWeightKg, setBatchWeightKg] = useState("");
  const [batchError, setBatchError] = useState<string | null>(null);

  const loadStats = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchFieldStats(scope === "city" ? city : undefined);
      setStats(data);
      if (data.recent_submissions.length > 0) {
        setSelectedId((prev) =>
          data.recent_submissions.some((s) => s.id === prev)
            ? prev
            : data.recent_submissions[0].id,
        );
      } else {
        setSelectedId(null);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load Field Operations statistics from FastAPI.",
      );
    } finally {
      setLoading(false);
    }
  }, [city, scope]);

  useEffect(() => {
    void loadStats();
  }, [loadStats]);

  const selected: FieldSubmissionView | null =
    stats?.recent_submissions.find((s) => s.id === selectedId) ?? null;

  useEffect(() => {
    if (!selected?.worker_confirmed) {
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const res = await fetchEprOverview({ search: selected.id });
        const found =
          res.batches.find((b) => b.field_submission_id === selected.id) ?? null;
        if (!cancelled) {
          setLinkedBatch(found);
        }
      } catch {
        // Ignore transient lookup errors.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selected?.id, selected?.worker_confirmed]);

  return (
    <div className="space-y-6">
      {/* Header Bar */}
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-teal-400/25 bg-[#0F172A]/90 p-5">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <SmartphoneIcon className="h-4 w-4 text-teal-300" />
            <h1 className="text-base font-semibold uppercase tracking-[0.14em] text-slate-100">
              Central Field Operations & Gemini AI Submissions
            </h1>
            <span className="rounded-full border border-teal-400/35 bg-teal-500/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-teal-200">
              Real Field Database Only
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Displays genuine submissions uploaded from the `/field` PWA. Simulated Stage 2 records are never mixed here.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-800 bg-[#0B1120] p-1 text-xs">
            <button
              type="button"
              onClick={() => setScope("all")}
              className={`rounded-lg px-2.5 py-1 font-medium ${
                scope === "all" ? "bg-cyan-500/20 text-cyan-200" : "text-slate-400"
              }`}
            >
              All Cities
            </button>
            <button
              type="button"
              onClick={() => setScope("city")}
              className={`rounded-lg px-2.5 py-1 font-medium ${
                scope === "city" ? "bg-cyan-500/20 text-cyan-200" : "text-slate-400"
              }`}
            >
              {city === "mumbai" ? "Mumbai" : "Jaipur"}
            </button>
          </div>

          <button
            type="button"
            onClick={() => void loadStats()}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-700 bg-[#0B1120] px-3 text-xs font-medium text-slate-200 hover:border-cyan-400/40"
          >
            <RefreshIcon className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>

          <Link
            href="/field"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-teal-400/40 bg-teal-500/15 px-3 text-xs font-semibold text-teal-100 hover:bg-teal-500/25"
          >
            Open /field PWA →
          </Link>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/30 p-4 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Real Field Operations KPIs */}
      {stats && (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
          {[
            { label: "Total Submissions", value: stats.total_submissions, tone: "text-slate-50" },
            { label: "Pending Confirm", value: stats.pending_confirmations, tone: "text-amber-300" },
            { label: "AI Completed", value: stats.ai_completed, tone: "text-cyan-300" },
            { label: "AI Unavail / Fail", value: stats.ai_unavailable_or_failed, tone: "text-slate-300" },
            { label: "Location Enabled", value: stats.location_enabled, tone: "text-teal-300" },
            { label: "Fouling Alerts", value: stats.fouling_alerts, tone: "text-amber-300" },
            { label: "Cat III Alerts", value: stats.cat3_alerts, tone: "text-rose-300" },
          ].map((item) => (
            <div
              key={item.label}
              className="rounded-xl border border-slate-800 bg-[#0F172A]/85 p-3.5"
            >
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {item.label}
              </p>
              <p className={`mt-1.5 font-mono text-2xl font-semibold ${item.tone}`}>
                {item.value}
              </p>
            </div>
          ))}
        </section>
      )}

      {/* Submissions List + Detail View */}
      <div className="grid gap-6 xl:grid-cols-[0.95fr_1.25fr]">
        {/* Recent Submissions List */}
        <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-[0.14em] text-slate-200">
            Recent Field Submissions
          </h2>

          {!stats || stats.recent_submissions.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-10 text-center text-xs text-slate-400">
              No real field submissions have been uploaded yet. Use{" "}
              <Link href="/field" className="text-teal-300 underline">
                /field
              </Link>{" "}
              on mobile or desktop to capture and submit a waste report.
            </div>
          ) : (
            <div className="space-y-2.5">
              {stats.recent_submissions.map((sub) => {
                const isSelected = selected?.id === sub.id;
                return (
                  <button
                    key={sub.id}
                    type="button"
                    onClick={() => setSelectedId(sub.id)}
                    className={`w-full rounded-xl border p-3 text-left transition ${
                      isSelected
                        ? "border-cyan-400/50 bg-cyan-500/10"
                        : "border-slate-800 bg-[#0B1120]/85 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-cyan-300">
                        {sub.id} · {sub.city.toUpperCase()} {sub.boom_id ?? ""}
                      </span>
                      <span className="font-mono text-[10px] text-slate-400">
                        {new Date(sub.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5 font-mono text-[10px]">
                      <span className="rounded border border-slate-700 bg-[#0F172A] px-2 py-0.5 text-slate-200">
                        {sub.worker_confirmed ? "MANUALLY CONFIRMED" : sub.submission_status}
                      </span>
                      <span className="rounded border border-slate-700 bg-[#0F172A] px-2 py-0.5 text-cyan-200">
                        AI: {sub.ai_analysis.data_label}
                      </span>
                      <span className="rounded border border-slate-700 bg-[#0F172A] px-2 py-0.5 text-teal-200">
                        GPS: {sub.location.location_source}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Submission Detail Inspector */}
        <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-[0.14em] text-slate-200">
            Submission Detail View
          </h2>

          {!selected ? (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-12 text-center text-xs text-slate-400">
              Select a field submission to inspect the original photograph, Gemini AI estimate, worker confirmation, GPS metadata, and routing advisory.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="overflow-hidden rounded-xl border border-slate-800 bg-black/40">
                <img
                  src={resolveFieldImageUrl(selected.image_url)}
                  alt={`Field submission ${selected.id}`}
                  className="max-h-72 w-full object-contain"
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3 text-xs">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">
                    GPS Coordinates ({selected.location.location_source})
                  </p>
                  <p className="mt-1 font-mono text-slate-100">
                    {selected.location.latitude !== null && selected.location.longitude !== null
                      ? `${selected.location.latitude.toFixed(6)}°, ${selected.location.longitude.toFixed(6)}°`
                      : "Location Unavailable"}
                  </p>
                  {selected.location.accuracy_m !== null && (
                    <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                      Accuracy: ±{selected.location.accuracy_m} m
                    </p>
                  )}
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3 text-xs">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">
                    Capture & Status
                  </p>
                  <p className="mt-1 font-mono text-slate-100">
                    {selected.submission_status}
                  </p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                    Captured: {new Date(selected.captured_at).toLocaleString()}
                  </p>
                </div>
              </div>

              {/* AI Analysis Box */}
              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-cyan-300">
                    Gemini Vision Analysis
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">
                    {selected.ai_analysis.data_label} · {selected.ai_analysis.status}
                  </span>
                </div>
                {selected.ai_analysis.estimated_composition ? (
                  <div className="mt-2 grid grid-cols-2 gap-1.5 font-mono text-[11px] text-slate-200 sm:grid-cols-3">
                    <span>Cat I: {selected.ai_analysis.estimated_composition.cat_1_rigid_plastics_pct}%</span>
                    <span>Cat II: {selected.ai_analysis.estimated_composition.cat_2_flexible_plastics_pct}%</span>
                    <span>Cat III: {selected.ai_analysis.estimated_composition.cat_3_mlp_wrappers_pct}%</span>
                    <span>Fouling: {selected.ai_analysis.estimated_composition.mud_algae_fouling_pct}%</span>
                    <span>Other: {selected.ai_analysis.estimated_composition.other_unclassifiable_pct}%</span>
                  </div>
                ) : (
                  <p className="mt-1.5 text-[11px] text-amber-200">
                    {selected.ai_analysis.error_detail ?? "No AI composition returned."}
                  </p>
                )}
              </div>

              {/* Worker Confirmed Box */}
              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-teal-300">
                    Worker-Confirmed Classification
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">
                    {selected.worker_confirmed ? "MANUALLY CONFIRMED" : "Pending"}
                  </span>
                </div>
                {selected.worker_classification ? (
                  <div className="mt-2 space-y-1.5">
                    <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px] text-slate-100 sm:grid-cols-3">
                      <span>Cat I: {selected.worker_classification.composition.cat_1_rigid_plastics_pct}%</span>
                      <span>Cat II: {selected.worker_classification.composition.cat_2_flexible_plastics_pct}%</span>
                      <span>Cat III: {selected.worker_classification.composition.cat_3_mlp_wrappers_pct}%</span>
                      <span>Fouling: {selected.worker_classification.composition.mud_algae_fouling_pct}%</span>
                      <span>Other: {selected.worker_classification.composition.other_unclassifiable_pct}%</span>
                    </div>
                    {selected.worker_classification.correction_note && (
                      <p className="text-[11px] text-slate-300">
                        Note: {selected.worker_classification.correction_note}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="mt-1.5 text-[11px] text-slate-400">
                    Awaiting field worker confirmation in `/field`.
                  </p>
                )}
              </div>

              {/* Routing Recommendation Box */}
              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 text-xs">
                <p className="font-semibold text-cyan-300">
                  Routing Recommendation ({selected.routing_recommendation.routing_status})
                </p>
                {selected.routing_recommendation.reasons.map((r, i) => (
                  <p key={i} className="mt-1 text-[11px] text-slate-300">
                    • {r}
                  </p>
                ))}
                {selected.routing_recommendation.recommended_destination_name && (
                  <p className="mt-1.5 font-mono text-[11px] text-teal-300">
                    Destination: {selected.routing_recommendation.recommended_destination_name} (
                    {selected.routing_recommendation.estimated_distance_km} km)
                  </p>
                )}
              </div>

              {/* Stage 8 EPR Batch Integration */}
              <div className="rounded-lg border border-teal-500/30 bg-[#0B1120] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-teal-200">
                    EPR Digital Ledger Batch
                  </span>
                  {onOpenEprLedger && (
                    <button
                      type="button"
                      onClick={onOpenEprLedger}
                      className="font-mono text-[10px] text-cyan-300 underline"
                    >
                      Open EPR Ledger
                    </button>
                  )}
                </div>

                {!selected.worker_confirmed ? (
                  <p className="mt-1 text-[11px] text-slate-400">
                    Worker must confirm the waste classification in Field Operations PWA
                    before an EPR waste batch can be generated.
                  </p>
                ) : linkedBatch && linkedBatch.field_submission_id === selected.id ? (
                  <div className="mt-1.5 space-y-0.5 font-mono text-[11px] text-emerald-200">
                    <p>Generated Batch ID: {linkedBatch.id}</p>
                    <p className="text-[10px] text-emerald-300/80">
                      Stage: {linkedBatch.processing_status} · Weight:{" "}
                      {linkedBatch.measured_weight_kg !== null
                        ? `${linkedBatch.measured_weight_kg.toFixed(1)} kg (WEIGHED)`
                        : "NOT WEIGHED"}
                    </p>
                  </div>
                ) : (
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <input
                      type="number"
                      step="0.1"
                      min="0.1"
                      value={batchWeightKg}
                      onChange={(e) => setBatchWeightKg(e.target.value)}
                      placeholder="Optional measured kg"
                      className="rounded border border-slate-700 bg-[#0F172A] px-2.5 py-1.5 font-mono text-[11px] text-slate-100"
                    />
                    <button
                      type="button"
                      disabled={creatingBatch}
                      onClick={async () => {
                        setCreatingBatch(true);
                        setBatchError(null);
                        try {
                          const existingCheck = await fetchEprOverview({
                            search: selected.id,
                          });
                          const existing = existingCheck.batches.find(
                            (b) => b.field_submission_id === selected.id,
                          );
                          if (existing) {
                            setLinkedBatch(existing);
                            return;
                          }
                          const weightVal = batchWeightKg.trim()
                            ? Number(batchWeightKg)
                            : null;
                          const created = await createEprBatchFromField(selected.id, {
                            destination_id:
                              selected.routing_recommendation
                                .recommended_destination_id,
                            initial_weight:
                              weightVal && weightVal > 0
                                ? {
                                    weight_kg: weightVal,
                                    measurement_method: "field_weighbridge",
                                  }
                                : null,
                          });
                          setLinkedBatch(created);
                          setBatchWeightKg("");
                        } catch (err) {
                          setBatchError(
                            err instanceof Error
                              ? err.message
                              : "Unable to create EPR batch.",
                          );
                        } finally {
                          setCreatingBatch(false);
                        }
                      }}
                      className="rounded border border-teal-400/50 bg-teal-500/20 px-3 py-1.5 font-semibold text-teal-100 disabled:opacity-45"
                    >
                      {creatingBatch ? "Creating..." : "Create Waste Batch"}
                    </button>
                    {batchError && (
                      <p className="w-full text-[11px] text-rose-300">{batchError}</p>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
