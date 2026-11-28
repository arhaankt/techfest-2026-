/* eslint-disable @next/next/no-img-element */
"use client";

import { useEffect, useState, type FormEvent } from "react";
import { FieldCameraCapture } from "@/components/field/FieldCameraCapture";
import { FieldGpsSelector, type GpsState } from "@/components/field/FieldGpsSelector";
import { FieldSubmissionReview } from "@/components/field/FieldSubmissionReview";
import { FieldShell, type FieldTab } from "@/components/shell/FieldShell";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useFieldPwa } from "@/hooks/useFieldPwa";
import type { CityId } from "@/services/api/commandCentre";
import { resolveFieldImageUrl } from "@/services/api/field";

const CITY_BOOMS: Record<CityId, string[]> = {
  mumbai: ["M01", "M02", "M03", "M04"],
  jaipur: ["J01", "J02", "J03", "J04"],
};

export default function FieldPwaPage() {
  const { snapshot: healthSnapshot, refresh: refreshHealth } = useBackendHealth();
  const field = useFieldPwa();

  const [activeTab, setActiveTab] = useState<FieldTab>("capture");
  const [city, setCity] = useState<CityId>("mumbai");
  const [boomId, setBoomId] = useState<string>("M01");
  const [workerNote, setWorkerNote] = useState<string>("");
  const [capturedFile, setCapturedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [capturedAt, setCapturedAt] = useState<string | null>(null);
  const [gps, setGps] = useState<GpsState>({
    latitude: null,
    longitude: null,
    accuracyM: null,
    locationSource: "UNAVAILABLE",
    acquiredAt: null,
  });

  useEffect(() => {
    if (!capturedFile) {
      setPreviewUrl(null);
      return;
    }
    const objUrl = URL.createObjectURL(capturedFile);
    setPreviewUrl(objUrl);
    return () => URL.revokeObjectURL(objUrl);
  }, [capturedFile]);

  const handleCityChange = (nextCity: CityId) => {
    setCity(nextCity);
    setBoomId(CITY_BOOMS[nextCity][0]);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!capturedFile) return;

    const created = await field.submitReport({
      imageFile: capturedFile,
      city,
      boomId,
      capturedAt: capturedAt ?? new Date().toISOString(),
      gpsLat: gps.latitude,
      gpsLng: gps.longitude,
      gpsAccuracyM: gps.accuracyM,
      locationSource: gps.locationSource,
      workerNote,
    });

    if (created) {
      setCapturedFile(null);
      setWorkerNote("");
    }
  };

  return (
    <FieldShell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      isOnline={field.isOnline}
      pendingCount={field.pendingQueue.length}
      snapshot={healthSnapshot}
      onRefreshHealth={refreshHealth}
    >
      <div className="space-y-4">
        {/* Global Status Banner */}
        {field.statusNotice && (
          <div
            role="status"
            className={`rounded-xl border px-3.5 py-2.5 text-xs ${
              field.statusNotice.kind === "success"
                ? "border-teal-400/40 bg-teal-950/40 text-teal-100"
                : field.statusNotice.kind === "warning"
                  ? "border-amber-400/40 bg-amber-950/35 text-amber-100"
                  : "border-rose-500/40 bg-rose-950/40 text-rose-100"
            }`}
          >
            {field.statusNotice.text}
          </div>
        )}

        {/* TAB 1: CAPTURE & SUBMIT */}
        {activeTab === "capture" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-teal-400/25 bg-gradient-to-br from-[#0F172A] to-[#0B1120] p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-teal-300">
                    Field Worker Dashboard
                  </p>
                  <h1 className="mt-0.5 text-lg font-semibold text-slate-50">
                    Waste Capture & Gemini AI
                  </h1>
                </div>
                <span className="rounded-full border border-slate-700 bg-[#0B1120] px-2.5 py-1 font-mono text-[10px] text-slate-300">
                  {field.history.length} synced
                </span>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-2">
                <select
                  aria-label="Select field city"
                  value={city}
                  onChange={(e) => handleCityChange(e.target.value as CityId)}
                  className="min-h-10 rounded-xl border border-slate-700 bg-[#0B1120] px-3 text-xs font-semibold text-slate-100"
                >
                  <option value="mumbai">Mumbai Basin</option>
                  <option value="jaipur">Jaipur Basin</option>
                </select>

                <select
                  aria-label="Select boom location"
                  value={boomId}
                  onChange={(e) => setBoomId(e.target.value)}
                  className="min-h-10 rounded-xl border border-slate-700 bg-[#0B1120] px-3 font-mono text-xs font-semibold text-cyan-200"
                >
                  {CITY_BOOMS[city].map((b) => (
                    <option key={b} value={b}>
                      Boom {b}
                    </option>
                  ))}
                </select>
              </div>
            </section>

            {/* 1. Camera Capture */}
            <FieldCameraCapture
              capturedFile={capturedFile}
              previewUrl={previewUrl}
              isSecureContext={field.isSecure}
              onCaptureFile={(file, ts) => {
                setCapturedFile(file);
                setCapturedAt(ts);
              }}
            />

            {/* 2. GPS Acquisition */}
            <FieldGpsSelector
              gps={gps}
              isSecureContext={field.isSecure}
              onChangeGps={setGps}
            />

            {/* 3. Submit for AI Analysis */}
            <form
              onSubmit={handleSubmit}
              className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4"
            >
              <div>
                <h2 className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-300">
                  3. Submit Field Report
                </h2>
                <input
                  type="text"
                  value={workerNote}
                  onChange={(e) => setWorkerNote(e.target.value)}
                  placeholder="Optional field note (e.g. heavy wrappers near weir)"
                  className="mt-2 min-h-11 w-full rounded-xl border border-slate-700 bg-[#0B1120] px-3 text-xs text-slate-100 placeholder:text-slate-500"
                />
              </div>

              {field.submitting && (
                <div className="flex items-center gap-2 rounded-xl border border-cyan-400/30 bg-cyan-950/35 px-3 py-2.5 text-xs text-cyan-200">
                  <span className="h-2.5 w-2.5 animate-ping rounded-full bg-cyan-400" />
                  <span>Uploading photograph & running Gemini Vision analysis...</span>
                </div>
              )}

              <button
                type="submit"
                disabled={!capturedFile || field.submitting}
                className="min-h-12 w-full rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 text-xs font-semibold text-teal-100 transition hover:bg-teal-500/30 disabled:opacity-45"
              >
                {field.submitting
                  ? "Submitting..."
                  : field.isOnline
                    ? "Upload & Analyze with Gemini AI"
                    : "Save Offline to Pending Queue"}
              </button>
            </form>

            {/* 4. Active Submission AI Review & Worker Confirmation */}
            {field.activeSubmission && (
              <FieldSubmissionReview
                submission={field.activeSubmission}
                onConfirm={field.confirmClassification}
                onRetryAi={field.retryAiForSubmission}
              />
            )}
          </div>
        )}

        {/* TAB 2: OFFLINE PENDING QUEUE */}
        {activeTab === "queue" && (
          <section className="space-y-3">
            <div className="flex items-center justify-between gap-2 rounded-2xl border border-slate-800 bg-[#0F172A] p-4">
              <div>
                <h1 className="text-sm font-semibold text-slate-100">
                  Offline Submission Queue
                </h1>
                <p className="mt-0.5 text-[11px] text-slate-400">
                  Items here are stored locally on your device and have NOT reached the central server.
                </p>
              </div>
              <button
                type="button"
                disabled={field.syncingQueue || field.pendingQueue.length === 0}
                onClick={() => void field.retryPendingQueue()}
                className="shrink-0 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-100 disabled:opacity-45"
              >
                {field.syncingQueue ? "Syncing..." : "Retry All"}
              </button>
            </div>

            {field.pendingQueue.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-[#0F172A]/70 px-4 py-8 text-center text-xs text-slate-400">
                No unsent offline submissions waiting in local queue.
              </div>
            ) : (
              field.pendingQueue.map((item) => (
                <article
                  key={item.clientSubmissionToken}
                  className="space-y-2 rounded-2xl border border-amber-400/35 bg-[#0F172A] p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-amber-200">
                      UNSENT · {item.city.toUpperCase()} {item.boomId}
                    </span>
                    <button
                      type="button"
                      onClick={() => field.removeQueuedItem(item.clientSubmissionToken)}
                      className="text-[11px] text-rose-300"
                    >
                      Discard
                    </button>
                  </div>
                  <img
                    src={item.imageDataUrl}
                    alt="Queued offline capture"
                    className="h-32 w-full rounded-xl object-cover"
                  />
                  <p className="font-mono text-[10px] text-slate-400">
                    Saved: {new Date(item.queuedAt).toLocaleString()} · Location: {item.locationSource}
                  </p>
                </article>
              ))
            )}
          </section>
        )}

        {/* TAB 3: SUBMISSION HISTORY */}
        {activeTab === "history" && (
          <section className="space-y-3">
            <div className="flex items-center justify-between rounded-2xl border border-slate-800 bg-[#0F172A] p-4">
              <div>
                <h1 className="text-sm font-semibold text-slate-100">
                  Submitted Field Reports
                </h1>
                <p className="text-[11px] text-slate-400">
                  Synced with the central FastAPI database
                </p>
              </div>
              <button
                type="button"
                onClick={() => void field.refreshHistory()}
                className="rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-1.5 text-xs text-slate-200"
              >
                Refresh
              </button>
            </div>

            {field.history.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-[#0F172A]/70 px-4 py-8 text-center text-xs text-slate-400">
                No field reports submitted yet.
              </div>
            ) : (
              field.history.map((sub) => (
                <article
                  key={sub.id}
                  onClick={() => {
                    field.setActiveSubmission(sub);
                    setActiveTab("capture");
                  }}
                  className="cursor-pointer space-y-2 rounded-2xl border border-slate-800 bg-[#0F172A]/90 p-3.5 transition hover:border-cyan-400/40"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-cyan-300">
                      {sub.id} · {sub.city.toUpperCase()} {sub.boom_id ?? ""}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${
                        sub.worker_confirmed
                          ? "border-teal-400/35 bg-teal-500/15 text-teal-200"
                          : "border-amber-400/35 bg-amber-500/15 text-amber-200"
                      }`}
                    >
                      {sub.worker_confirmed ? "MANUALLY CONFIRMED" : sub.ai_analysis.data_label}
                    </span>
                  </div>
                  <div className="flex gap-3">
                    <img
                      src={resolveFieldImageUrl(sub.image_url)}
                      alt={`Submission ${sub.id}`}
                      className="h-16 w-20 shrink-0 rounded-lg border border-slate-800 object-cover"
                    />
                    <div className="min-w-0 flex-1 text-[11px] text-slate-300">
                      <p>GPS: {sub.location.location_source}</p>
                      <p className="mt-0.5 text-slate-400">
                        AI: {sub.ai_analysis.status} · Tap to inspect / confirm
                      </p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                        {new Date(sub.created_at).toLocaleString()}
                      </p>
                    </div>
                  </div>
                </article>
              ))
            )}
          </section>
        )}
      </div>
    </FieldShell>
  );
}
