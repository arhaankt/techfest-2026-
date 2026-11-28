"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  createEprBatchFromField,
  fetchEprOverview,
  type EprBatchView,
} from "@/services/api/epr";
import type {
  FieldSubmissionView,
  WasteComposition,
} from "@/services/api/field";

interface FieldSubmissionReviewProps {
  submission: FieldSubmissionView;
  onConfirm: (
    submissionId: string,
    payload: WasteComposition & { correction_note: string },
  ) => Promise<unknown>;
  onRetryAi: (submissionId: string) => Promise<unknown>;
}

const DEFAULT_COMPOSITION: WasteComposition = {
  cat_1_rigid_plastics_pct: 20,
  cat_2_flexible_plastics_pct: 20,
  cat_3_mlp_wrappers_pct: 30,
  mud_algae_fouling_pct: 20,
  other_unclassifiable_pct: 10,
};

export function FieldSubmissionReview({
  submission,
  onConfirm,
  onRetryAi,
}: FieldSubmissionReviewProps) {
  const initialComp =
    submission.worker_classification?.composition ??
    submission.ai_analysis.estimated_composition ??
    DEFAULT_COMPOSITION;

  const [cat1, setCat1] = useState(String(initialComp.cat_1_rigid_plastics_pct));
  const [cat2, setCat2] = useState(String(initialComp.cat_2_flexible_plastics_pct));
  const [cat3, setCat3] = useState(String(initialComp.cat_3_mlp_wrappers_pct));
  const [fouling, setFouling] = useState(String(initialComp.mud_algae_fouling_pct));
  const [other, setOther] = useState(String(initialComp.other_unclassifiable_pct));
  const [note, setNote] = useState(submission.worker_classification?.correction_note ?? "");
  const [saving, setSaving] = useState(false);
  const [retryingAi, setRetryingAi] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [eprBatch, setEprBatch] = useState<EprBatchView | null>(null);
  const [creatingBatch, setCreatingBatch] = useState(false);
  const [batchWeightKg, setBatchWeightKg] = useState("");
  const [batchLocation, setBatchLocation] = useState("");
  const [batchError, setBatchError] = useState<string | null>(null);

  useEffect(() => {
    if (!submission.worker_confirmed) {
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const res = await fetchEprOverview({ search: submission.id });
        const found =
          res.batches.find((b) => b.field_submission_id === submission.id) ?? null;
        if (!cancelled) {
          setEprBatch(found);
        }
      } catch {
        // Ignore transient lookup errors.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [submission.id, submission.worker_confirmed]);

  useEffect(() => {
    const nextComp =
      submission.worker_classification?.composition ??
      submission.ai_analysis.estimated_composition ??
      DEFAULT_COMPOSITION;
    setCat1(String(nextComp.cat_1_rigid_plastics_pct));
    setCat2(String(nextComp.cat_2_flexible_plastics_pct));
    setCat3(String(nextComp.cat_3_mlp_wrappers_pct));
    setFouling(String(nextComp.mud_algae_fouling_pct));
    setOther(String(nextComp.other_unclassifiable_pct));
    setNote(submission.worker_classification?.correction_note ?? "");
  }, [submission]);

  const totalPct =
    (Number(cat1) || 0) +
    (Number(cat2) || 0) +
    (Number(cat3) || 0) +
    (Number(fouling) || 0) +
    (Number(other) || 0);

  const handleConfirm = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (Math.abs(totalPct - 100) > 2) {
      setError(`Category percentages must sum to 100% (±2%). Currently ${totalPct.toFixed(1)}%.`);
      return;
    }
    setSaving(true);
    try {
      await onConfirm(submission.id, {
        cat_1_rigid_plastics_pct: Number(cat1) || 0,
        cat_2_flexible_plastics_pct: Number(cat2) || 0,
        cat_3_mlp_wrappers_pct: Number(cat3) || 0,
        mud_algae_fouling_pct: Number(fouling) || 0,
        other_unclassifiable_pct: Number(other) || 0,
        correction_note: note,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save confirmation.");
    } finally {
      setSaving(false);
    }
  };

  const { ai_analysis: ai, routing_recommendation: routing } = submission;

  return (
    <section
      aria-label="AI waste analysis and worker confirmation"
      className="space-y-4 rounded-2xl border border-cyan-400/25 bg-[#0F172A]/95 p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-mono text-[11px] font-semibold text-cyan-300">
            Report {submission.id}
          </p>
          <h2 className="text-sm font-semibold text-slate-100">
            AI Analysis & Worker Confirmation
          </h2>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
            ai.data_label === "AI ESTIMATE"
              ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-200"
              : "border-amber-400/35 bg-amber-500/15 text-amber-200"
          }`}
        >
          {ai.data_label}
        </span>
      </div>

      {/* Gemini AI Result or Unavailability Notice */}
      {ai.status === "completed" && ai.estimated_composition && (
        <div className="space-y-2.5 rounded-xl border border-slate-800 bg-[#0B1120] p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-slate-400">
            <span>
              {ai.provider} · {ai.model}
            </span>
            <span>{ai.analyzed_at ? new Date(ai.analyzed_at).toLocaleTimeString() : ""}</span>
          </div>

          {ai.detected_categories.length > 0 && (
            <p className="text-teal-300">
              Detected: {ai.detected_categories.join(", ")}
            </p>
          )}

          {ai.visual_observations.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-slate-300">
              {ai.visual_observations.map((obs, idx) => (
                <li key={idx}>{obs}</li>
              ))}
            </ul>
          )}

          {ai.fouling_estimate_note && (
            <p className="text-[11px] text-amber-200">
              Fouling note: {ai.fouling_estimate_note}
            </p>
          )}

          {ai.confidence_or_uncertainty && (
            <p className="text-[11px] text-slate-400">
              Uncertainty: {ai.confidence_or_uncertainty}
            </p>
          )}

          <p className="text-[10px] text-slate-500">{ai.disclaimer}</p>
        </div>
      )}

      {ai.status === "unclear_image" && (
        <div className="rounded-xl border border-amber-400/40 bg-amber-950/35 p-3 text-xs text-amber-100">
          <p className="font-semibold">Unclear Image — Retake Recommended</p>
          <p className="mt-1 text-[11px]">
            {ai.image_quality_warnings.join(" ") ||
              "Please capture another photograph with better lighting and focus."}
          </p>
        </div>
      )}

      {(ai.status === "unavailable" || ai.status === "failed") && (
        <div className="space-y-2 rounded-xl border border-amber-400/35 bg-amber-950/25 p-3 text-xs text-amber-200">
          <p className="font-semibold">AI Analysis UNAVAILABLE</p>
          <p className="text-[11px]">{ai.error_detail}</p>
          <button
            type="button"
            disabled={retryingAi}
            onClick={async () => {
              setRetryingAi(true);
              try {
                await onRetryAi(submission.id);
              } finally {
                setRetryingAi(false);
              }
            }}
            className="rounded-lg border border-amber-400/40 bg-amber-500/20 px-3 py-1.5 text-[11px] font-semibold text-amber-100"
          >
            {retryingAi ? "Retrying Gemini..." : "Retry Gemini Analysis"}
          </button>
        </div>
      )}

      {/* Worker Confirmation & Correction Form */}
      <form onSubmit={handleConfirm} className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120] p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-100">
            Worker Confirmation / Correction (%)
          </span>
          <span
            className={`font-mono text-[11px] ${
              Math.abs(totalPct - 100) <= 2 ? "text-teal-300" : "text-amber-300"
            }`}
          >
            Total: {totalPct.toFixed(0)}%
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2 text-xs">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Cat I — Rigid</span>
            <input
              type="number"
              min="0"
              max="100"
              step="1"
              value={cat1}
              onChange={(e) => setCat1(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Cat II — Flexible</span>
            <input
              type="number"
              min="0"
              max="100"
              step="1"
              value={cat2}
              onChange={(e) => setCat2(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Cat III — MLP Wrappers</span>
            <input
              type="number"
              min="0"
              max="100"
              step="1"
              value={cat3}
              onChange={(e) => setCat3(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Mud / Algae Fouling</span>
            <input
              type="number"
              min="0"
              max="100"
              step="1"
              value={fouling}
              onChange={(e) => setFouling(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="col-span-2 space-y-1">
            <span className="text-[11px] text-slate-400">Other / Unclassifiable</span>
            <input
              type="number"
              min="0"
              max="100"
              step="1"
              value={other}
              onChange={(e) => setOther(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
        </div>

        <input
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Worker verification / correction note (optional)"
          className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-100"
        />

        {error && <p className="text-xs text-rose-300">{error}</p>}

        <button
          type="submit"
          disabled={saving}
          className="min-h-11 w-full rounded-xl border border-teal-400/45 bg-teal-500/20 text-xs font-semibold text-teal-100 transition hover:bg-teal-500/30 disabled:opacity-50"
        >
          {saving
            ? "Saving Confirmation..."
            : submission.worker_confirmed
              ? "Update Confirmed Classification (MANUALLY CONFIRMED)"
              : "Confirm Classification (MANUALLY CONFIRMED)"}
        </button>
      </form>

      {/* Operational Routing Advisory */}
      <div className="space-y-1.5 rounded-xl border border-slate-800 bg-[#0B1120] p-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-semibold text-cyan-300">Routing Advisory</span>
          <span className="font-mono text-[10px] uppercase text-slate-400">
            {routing.routing_status}
          </span>
        </div>
        {routing.reasons.map((r, i) => (
          <p key={i} className="text-[11px] text-slate-300">
            • {r}
          </p>
        ))}
        {routing.recommended_destination_name && (
          <p className="font-mono text-[11px] text-teal-300">
            Target: {routing.recommended_destination_name}
            {routing.destination_is_demonstration ? " (Demo Facility)" : ""} ·{" "}
            {routing.estimated_distance_km} km
          </p>
        )}
        <p className="text-[10px] text-slate-500">{routing.compliance_disclaimer}</p>
      </div>

      {/* Stage 8 EPR Traceability Batch Creation */}
      {submission.worker_confirmed && (
        <div className="space-y-2.5 rounded-xl border border-teal-500/35 bg-[#0B1120] p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-teal-200">
              EPR Traceability Waste Batch
            </span>
            <span className="font-mono text-[10px] uppercase text-slate-400">
              {eprBatch ? "BATCH CREATED" : "READY AFTER CONFIRMATION"}
            </span>
          </div>

          {eprBatch && eprBatch.field_submission_id === submission.id ? (
            <div className="space-y-1 rounded-lg border border-emerald-400/40 bg-emerald-950/30 p-2.5 font-mono text-[11px] text-emerald-100">
              <p className="font-bold">Batch ID: {eprBatch.id}</p>
              <p className="text-[10px] text-emerald-200">
                Status: {eprBatch.processing_status} · Weight:{" "}
                {eprBatch.measured_weight_kg !== null
                  ? `${eprBatch.measured_weight_kg.toFixed(1)} kg (WEIGHED)`
                  : "NOT WEIGHED"}
              </p>
              <p className="text-[10px] text-emerald-300/80">
                GPS: {eprBatch.location_source} · Synced to Desktop EPR Digital Ledger
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-[11px] text-slate-400">
                Create a unique SHA-256 traced EPR batch from this confirmed submission.
                Leave site weight blank if no scale measurement was taken.
              </p>
              <input
                type="text"
                value={batchLocation}
                onChange={(e) => setBatchLocation(e.target.value)}
                placeholder="Collection point label (optional)"
                className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-slate-100"
              />
              <input
                type="number"
                step="0.1"
                min="0.1"
                value={batchWeightKg}
                onChange={(e) => setBatchWeightKg(e.target.value)}
                placeholder="Optional site scale weight (kg)"
                className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-slate-100"
              />
              {batchError && <p className="text-[11px] text-rose-300">{batchError}</p>}
              <button
                type="button"
                disabled={creatingBatch}
                onClick={async () => {
                  setCreatingBatch(true);
                  setBatchError(null);
                  try {
                    const weightVal = batchWeightKg.trim()
                      ? Number(batchWeightKg)
                      : null;
                    const created = await createEprBatchFromField(submission.id, {
                      collection_location: batchLocation.trim() || null,
                      destination_id:
                        submission.routing_recommendation.recommended_destination_id,
                      initial_weight:
                        weightVal && weightVal > 0
                          ? {
                              weight_kg: weightVal,
                              measurement_method: "portable_field_scale",
                            }
                          : null,
                    });
                    setEprBatch(created);
                  } catch (err) {
                    setBatchError(
                      err instanceof Error
                        ? err.message
                        : "Unable to create EPR waste batch.",
                    );
                  } finally {
                    setCreatingBatch(false);
                  }
                }}
                className="min-h-11 w-full rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 text-xs font-semibold text-teal-100 disabled:opacity-45"
              >
                {creatingBatch ? "Creating Waste Batch..." : "Create EPR Waste Batch"}
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
