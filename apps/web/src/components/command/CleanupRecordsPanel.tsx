/* eslint-disable @next/next/no-img-element */
"use client";

import { useState, type FormEvent } from "react";
import type { BoomLocation } from "@/services/api/commandCentre";
import {
  resolveVisionMediaUrl,
  type CleanupRecordView,
} from "@/services/api/vision";
import { LedgerIcon } from "@/components/ui/Icons";

interface CleanupRecordsPanelProps {
  booms: BoomLocation[];
  records: CleanupRecordView[];
  backendAvailable: boolean;
  onCreateRecord: (params: {
    boomId: string;
    notes: string;
    beforeImage: File;
    afterImage: File;
  }) => Promise<CleanupRecordView>;
}

export function CleanupRecordsPanel({
  booms,
  records,
  backendAvailable,
  onCreateRecord,
}: CleanupRecordsPanelProps) {
  const [boomId, setBoomId] = useState<string>(booms[0]?.id ?? "M01");
  const [notes, setNotes] = useState<string>("");
  const [beforeFile, setBeforeFile] = useState<File | null>(null);
  const [afterFile, setAfterFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!beforeFile || !afterFile) {
      setError("Both Before and After cleanup images are required.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await onCreateRecord({
        boomId,
        notes,
        beforeImage: beforeFile,
        afterImage: afterFile,
      });
      setNotes("");
      setBeforeFile(null);
      setAfterFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save cleanup record.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      aria-label="Before and after cleanup image records"
      className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5 shadow-lg shadow-black/20"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <LedgerIcon className="h-4 w-4 text-teal-300" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-slate-100">
              Before & After Cleanup Image Records
            </h2>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Photographic verification pairs stored in the FastAPI SQLite ledger. Surface coverage estimates (when YOLO weights exist) never represent physical mass.
          </p>
        </div>
        <span className="font-mono text-xs text-slate-400">
          {records.length} recorded pair{records.length === 1 ? "" : "s"}
        </span>
      </div>

      {/* Upload Form */}
      <form
        onSubmit={handleSubmit}
        className="mb-5 grid gap-3 rounded-xl border border-slate-800 bg-[#0B1120]/85 p-4 md:grid-cols-4"
      >
        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Boom Site
          </label>
          <select
            value={boomId}
            onChange={(e) => setBoomId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-xs text-slate-100"
          >
            {booms.map((b) => (
              <option key={b.id} value={b.id}>
                {b.id} — {b.waterway}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Before Cleanup Photo
          </label>
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(e) => setBeforeFile(e.target.files?.[0] ?? null)}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-[11px] text-slate-300"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            After Cleanup Photo
          </label>
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(e) => setAfterFile(e.target.files?.[0] ?? null)}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-[11px] text-slate-300"
          />
        </div>

        <div className="flex flex-col justify-between gap-2">
          <div>
            <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Operator Notes
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g. Skimmer sweep complete"
              className="mt-1 w-full rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 text-xs text-slate-100 placeholder:text-slate-500"
            />
          </div>
          <button
            type="submit"
            disabled={submitting || !backendAvailable}
            className="rounded-lg border border-teal-400/35 bg-teal-500/15 px-3 py-2 text-xs font-semibold text-teal-100 transition hover:bg-teal-500/25 disabled:opacity-50"
          >
            {submitting ? "Uploading Pair..." : "Log Cleanup Pair"}
          </button>
        </div>

        {error && (
          <p className="md:col-span-4 text-xs text-rose-300">{error}</p>
        )}
      </form>

      {/* Persisted Records */}
      {records.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-6 text-center text-xs text-slate-400">
          No before-and-after cleanup image pairs logged yet for this basin.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {records.map((rec) => {
            const beforeSrc = resolveVisionMediaUrl(rec.before_image_url);
            const afterSrc = resolveVisionMediaUrl(rec.after_image_url);
            return (
              <article
                key={rec.id}
                className="rounded-xl border border-slate-800 bg-[#0B1120]/85 p-3.5"
              >
                <div className="mb-2.5 flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-cyan-300">
                    {rec.id} · Boom {rec.boom_id}
                  </span>
                  <span className="font-mono text-[10px] text-slate-500">
                    {new Date(rec.created_at).toLocaleString()}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <p className="mb-1 font-mono text-[10px] uppercase text-amber-300">
                      Before{" "}
                      {rec.before_coverage_pct !== null
                        ? `(${rec.before_coverage_pct}% ROI)`
                        : ""}
                    </p>
                    {beforeSrc && (
                      <img
                        src={beforeSrc}
                        alt={`Before cleanup at ${rec.boom_id}`}
                        className="h-32 w-full rounded-lg border border-slate-800 object-cover"
                      />
                    )}
                  </div>
                  <div>
                    <p className="mb-1 font-mono text-[10px] uppercase text-teal-300">
                      After{" "}
                      {rec.after_coverage_pct !== null
                        ? `(${rec.after_coverage_pct}% ROI)`
                        : ""}
                    </p>
                    {afterSrc && (
                      <img
                        src={afterSrc}
                        alt={`After cleanup at ${rec.boom_id}`}
                        className="h-32 w-full rounded-lg border border-slate-800 object-cover"
                      />
                    )}
                  </div>
                </div>

                {rec.notes && (
                  <p className="mt-2.5 text-xs text-slate-300">{rec.notes}</p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
