"use client";

import { useState, type FormEvent } from "react";
import { useEprLedger } from "@/hooks/useEprLedger";
import {
  getEprExportUrl,
  type EprBatchView,
  type EprExportScope,
  type EprFacilityView,
  type EprLocationSource,
  type EprProcessingStatus,
} from "@/services/api/epr";
import type { CityId } from "@/services/api/commandCentre";

interface EprLedgerPanelProps {
  defaultCity: CityId;
  onNavigateToField?: () => void;
}

const PROCESSING_STEPS: EprProcessingStatus[] = [
  "COLLECTED",
  "WEIGHED",
  "CLASSIFIED",
  "ROUTED",
  "RECEIVED",
  "PROCESSED",
];

const EXPORT_OPTIONS: { scope: EprExportScope; label: string }[] = [
  { scope: "all_batches", label: "All Batches CSV" },
  { scope: "weighed_batches", label: "Weighed Only CSV" },
  { scope: "unweighed_batches", label: "Unweighed Only CSV" },
  { scope: "category_breakdown", label: "Category Breakdown CSV" },
  { scope: "processing_status", label: "Processing Status CSV" },
  { scope: "audit_history", label: "SHA-256 Audit History CSV" },
];

const STATUS_BADGE: Record<EprProcessingStatus, string> = {
  COLLECTED: "border-slate-600 bg-slate-800/70 text-slate-200",
  WEIGHED: "border-cyan-400/40 bg-cyan-500/15 text-cyan-200",
  CLASSIFIED: "border-indigo-400/40 bg-indigo-500/15 text-indigo-200",
  ROUTED: "border-amber-400/40 bg-amber-500/15 text-amber-200",
  RECEIVED: "border-teal-400/40 bg-teal-500/15 text-teal-200",
  PROCESSED: "border-emerald-400/50 bg-emerald-500/20 text-emerald-200",
};

function shortHash(hash: string): string {
  if (!hash || hash === "GENESIS") return "GENESIS";
  return `${hash.slice(0, 10)}...${hash.slice(-6)}`;
}

export function EprLedgerPanel({
  defaultCity,
  onNavigateToField,
}: EprLedgerPanelProps) {
  const epr = useEprLedger();
  const [showCreateBatch, setShowCreateBatch] = useState(false);
  const [showCreateFacility, setShowCreateFacility] = useState(false);

  // Manual batch creation form state
  const [batchCity, setBatchCity] = useState<CityId>(defaultCity);
  const [batchSource, setBatchSource] = useState<"boom" | "manual_entry">("boom");
  const [boomId, setBoomId] = useState(defaultCity === "mumbai" ? "M01" : "J01");
  const [collectionLocation, setCollectionLocation] = useState("");
  const [gpsLat, setGpsLat] = useState("");
  const [gpsLng, setGpsLng] = useState("");
  const [locationSource, setLocationSource] = useState<EprLocationSource>("UNAVAILABLE");
  const [cat1, setCat1] = useState("40");
  const [cat2, setCat2] = useState("25");
  const [cat3, setCat3] = useState("20");
  const [contaminated, setContaminated] = useState("10");
  const [otherPct, setOtherPct] = useState("5");
  const [initialWeightKg, setInitialWeightKg] = useState("");
  const [initialWeightMethod, setInitialWeightMethod] = useState("weighbridge_scale");
  const [initialWeightOp, setInitialWeightOp] = useState("");
  const [initialDestId, setInitialDestId] = useState("");
  const [batchActor, setBatchActor] = useState("");
  const [batchNotes, setBatchNotes] = useState("");

  // Facility registration form state
  const [facName, setFacName] = useState("");
  const [facCity, setFacCity] = useState<CityId>(defaultCity);
  const [facType, setFacType] = useState<
    "pwd_bitumen_plant" | "paver_block_unit" | "cement_coprocessing"
  >("pwd_bitumen_plant");
  const [facLat, setFacLat] = useState("19.105");
  const [facLng, setFacLng] = useState("72.885");
  const [facVerified, setFacVerified] = useState(false);
  const [facNotes, setFacNotes] = useState("");

  const stats = epr.overview?.stats;
  const batches = epr.overview?.batches ?? [];
  const facilities = epr.overview?.facilities ?? [];
  const verification = epr.verification ?? stats?.ledger_integrity;

  const pctTotal =
    (Number(cat1) || 0) +
    (Number(cat2) || 0) +
    (Number(cat3) || 0) +
    (Number(contaminated) || 0) +
    (Number(otherPct) || 0);

  const handleCreateBatch = async (event: FormEvent) => {
    event.preventDefault();
    const latNum = gpsLat.trim() ? Number(gpsLat) : null;
    const lngNum = gpsLng.trim() ? Number(gpsLng) : null;
    const weightNum = initialWeightKg.trim() ? Number(initialWeightKg) : null;

    const created = await epr.createBatch({
      city: batchCity,
      collection_source: batchSource,
      boom_id: batchSource === "boom" && boomId.trim() ? boomId.trim() : null,
      collection_location: collectionLocation.trim(),
      gps_lat: latNum,
      gps_lng: lngNum,
      location_source: latNum !== null && lngNum !== null ? locationSource : "UNAVAILABLE",
      material_categories: {
        cat_1_rigid_pct: Number(cat1) || 0,
        cat_2_flexible_pct: Number(cat2) || 0,
        cat_3_multilayer_pct: Number(cat3) || 0,
        contaminated_pct: Number(contaminated) || 0,
        other_unclassified_pct: Number(otherPct) || 0,
        classification_provenance: "MANUAL ENTRY",
      },
      destination_id: initialDestId || null,
      initial_weight:
        weightNum && weightNum > 0
          ? {
              weight_kg: weightNum,
              measurement_method: initialWeightMethod.trim() || "weighbridge_scale",
              operator_confirmation: initialWeightOp.trim() || null,
            }
          : null,
      actor: batchActor.trim() || null,
      notes: batchNotes.trim(),
    });

    if (created) {
      setShowCreateBatch(false);
      setCollectionLocation("");
      setInitialWeightKg("");
      setBatchNotes("");
    }
  };

  const handleCreateFacility = async (event: FormEvent) => {
    event.preventDefault();
    const ok = await epr.addFacility({
      name: facName.trim(),
      city: facCity,
      facility_type: facType,
      accepted_categories: ["Cat I", "Cat II", "Cat III"],
      lat: Number(facLat),
      lng: Number(facLng),
      is_verified: facVerified,
      notes: facNotes.trim(),
    });
    if (ok) {
      setShowCreateFacility(false);
      setFacName("");
      setFacNotes("");
    }
  };

  return (
    <div className="space-y-4">
      {/* Header + Honest Compliance Disclaimer */}
      <section className="rounded-xl border border-slate-800/90 bg-[#111C2E]/95 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-cyan-300">
              Stage 8 · Municipal Waste Traceability & Weighbridge Audit Ledger
            </p>
            <h2 className="mt-1 text-lg font-semibold text-slate-100">
              EPR Digital Ledger
            </h2>
            <p className="mt-1 max-w-3xl text-xs text-slate-400">
              {stats?.compliance_disclaimer ??
                "Internal waste traceability and audit ledger only. Does not claim CPCB integration or issue legally recognized EPR credits."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void epr.refresh()}
              disabled={epr.busy}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-slate-500 disabled:opacity-50"
            >
              Refresh
            </button>
            <button
              type="button"
              onClick={() => void epr.runIntegrityVerification()}
              disabled={epr.busy}
              className="rounded-lg border border-teal-400/50 bg-teal-500/15 px-3 py-1.5 text-xs font-semibold text-teal-100 hover:bg-teal-500/25 disabled:opacity-50"
            >
              Verify Entire Ledger
            </button>
            <button
              type="button"
              onClick={() => setShowCreateBatch((v) => !v)}
              className="rounded-lg border border-cyan-400/50 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-100 hover:bg-cyan-500/25"
            >
              {showCreateBatch ? "Close New Batch" : "+ New Manual Batch"}
            </button>
            <button
              type="button"
              onClick={() => setShowCreateFacility((v) => !v)}
              className="rounded-lg border border-indigo-400/40 bg-indigo-500/15 px-3 py-1.5 text-xs font-semibold text-indigo-100 hover:bg-indigo-500/25"
            >
              {showCreateFacility ? "Close Facility Form" : "+ Register Facility"}
            </button>
          </div>
        </div>

        {/* SHA-256 Chain Verification Banner */}
        {verification && (
          <div
            className={`mt-3 rounded-lg border px-3 py-2.5 text-xs ${
              verification.integrity_status === "TAMPER_DETECTED"
                ? "border-rose-500/60 bg-rose-950/40 text-rose-100"
                : verification.integrity_status === "VALID"
                  ? "border-emerald-500/40 bg-emerald-950/25 text-emerald-100"
                  : "border-slate-700 bg-slate-900/70 text-slate-300"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="rounded bg-black/30 px-2 py-0.5 font-mono text-[10px] font-bold uppercase">
                  SHA-256 CHAIN: {verification.integrity_status}
                </span>
                <span>{verification.summary}</span>
              </div>
              <span className="font-mono text-[10px] opacity-80">
                Checked {verification.total_records_checked} events · Verified{" "}
                {verification.verified_at.slice(0, 19).replace("T", " ")} UTC
              </span>
            </div>
            {verification.corrupted_event_ids.length > 0 && (
              <p className="mt-1 font-mono text-[11px] text-rose-200">
                Corrupted / broken events: {verification.corrupted_event_ids.join(", ")}
              </p>
            )}
            <p className="mt-1 text-[10px] opacity-75">{verification.security_disclaimer}</p>
          </div>
        )}

        {epr.error && (
          <div className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-rose-500/45 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
            <span>{epr.error}</span>
            <button
              type="button"
              onClick={() => epr.setError(null)}
              className="font-mono text-[10px] underline"
            >
              Dismiss
            </button>
          </div>
        )}
      </section>

      {/* Real Database KPI Cards */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <KpiCard
          label="Total Recorded Batches"
          value={String(stats?.total_batches ?? 0)}
          sub="Database rows only"
        />
        <KpiCard
          label="Measured Weight Total"
          value={`${(stats?.total_actually_weighed_kg ?? 0).toFixed(1)} kg`}
          sub="Weighbridge / scale only"
          accent="teal"
        />
        <KpiCard
          label="Cat I Rigid (Weighed)"
          value={`${(stats?.cat_1_weighed_kg ?? 0).toFixed(1)} kg`}
          sub={`Cat II: ${(stats?.cat_2_weighed_kg ?? 0).toFixed(1)} kg`}
        />
        <KpiCard
          label="Cat III MLP (Weighed)"
          value={`${(stats?.cat_3_weighed_kg ?? 0).toFixed(1)} kg`}
          sub="Weighed batches only"
        />
        <KpiCard
          label="Unweighed Batches"
          value={String(stats?.unweighed_batches ?? 0)}
          sub="Marked NOT WEIGHED"
          accent="amber"
        />
        <KpiCard
          label="Processing Queue"
          value={`${stats?.processing_completed ?? 0} / ${stats?.total_batches ?? 0}`}
          sub={`Pending: ${stats?.processing_pending ?? 0} · Verified facs: ${stats?.verified_destination_count ?? 0}`}
        />
      </section>

      {/* Collapsible Manual Batch Form */}
      {showCreateBatch && (
        <form
          onSubmit={handleCreateBatch}
          className="space-y-3 rounded-xl border border-cyan-500/35 bg-[#111C2E] p-4 text-xs"
        >
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-cyan-200">
              Create New Waste Batch (Manual / Boom Entry)
            </h3>
            <span className="font-mono text-[10px] text-slate-400">
              Mix total: {pctTotal.toFixed(1)}% (must be ~100%)
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">City</span>
              <select
                value={batchCity}
                onChange={(e) => setBatchCity(e.target.value as CityId)}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
              >
                <option value="mumbai">Mumbai</option>
                <option value="jaipur">Jaipur</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Collection Source</span>
              <select
                value={batchSource}
                onChange={(e) =>
                  setBatchSource(e.target.value as "boom" | "manual_entry")
                }
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
              >
                <option value="boom">Boom Capture</option>
                <option value="manual_entry">Manual Municipal Entry</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Boom ID (optional)</span>
              <input
                value={boomId}
                onChange={(e) => setBoomId(e.target.value)}
                placeholder="M01 / J01"
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Collection Location *</span>
              <input
                required
                value={collectionLocation}
                onChange={(e) => setCollectionLocation(e.target.value)}
                placeholder="e.g. Mithi River Boom M01"
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <PctField label="Cat I Rigid %" value={cat1} onChange={setCat1} />
            <PctField label="Cat II Flex %" value={cat2} onChange={setCat2} />
            <PctField label="Cat III MLP %" value={cat3} onChange={setCat3} />
            <PctField
              label="Contaminated %"
              value={contaminated}
              onChange={setContaminated}
            />
            <PctField label="Other %" value={otherPct} onChange={setOtherPct} />
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">GPS Lat (optional)</span>
              <input
                type="number"
                step="any"
                value={gpsLat}
                onChange={(e) => setGpsLat(e.target.value)}
                placeholder="Blank = UNAVAILABLE"
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">GPS Lng (optional)</span>
              <input
                type="number"
                step="any"
                value={gpsLng}
                onChange={(e) => setGpsLng(e.target.value)}
                placeholder="Blank = UNAVAILABLE"
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Location Provenance</span>
              <select
                value={locationSource}
                onChange={(e) => setLocationSource(e.target.value as EprLocationSource)}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
              >
                <option value="UNAVAILABLE">UNAVAILABLE</option>
                <option value="MANUALLY CONFIRMED">MANUALLY CONFIRMED</option>
                <option value="LIVE">LIVE</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">
                Measured Weight kg (optional)
              </span>
              <input
                type="number"
                step="0.1"
                min="0.1"
                value={initialWeightKg}
                onChange={(e) => setInitialWeightKg(e.target.value)}
                placeholder="Leave blank if unweighed"
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Weighing Method</span>
              <input
                value={initialWeightMethod}
                onChange={(e) => setInitialWeightMethod(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] text-slate-400">Destination (optional)</span>
              <select
                value={initialDestId}
                onChange={(e) => setInitialDestId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
              >
                <option value="">Unassigned</option>
                {facilities.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({f.verification_status})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <input
              value={initialWeightOp}
              onChange={(e) => setInitialWeightOp(e.target.value)}
              placeholder="Weighbridge operator confirmation (optional)"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
            />
            <input
              value={batchActor}
              onChange={(e) => setBatchActor(e.target.value)}
              placeholder="Operator / officer name (audit actor)"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
            />
            <input
              value={batchNotes}
              onChange={(e) => setBatchNotes(e.target.value)}
              placeholder="Notes / evidence reference"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
            />
          </div>

          <button
            type="submit"
            disabled={epr.busy || Math.abs(pctTotal - 100) > 2}
            className="rounded-lg border border-teal-400/50 bg-teal-500/20 px-4 py-2 font-semibold text-teal-100 hover:bg-teal-500/30 disabled:opacity-45"
          >
            Create Unique Batch & Write Genesis Ledger Event
          </button>
        </form>
      )}

      {/* Collapsible Facility Registration Form */}
      {showCreateFacility && (
        <form
          onSubmit={handleCreateFacility}
          className="space-y-3 rounded-xl border border-indigo-500/35 bg-[#111C2E] p-4 text-xs"
        >
          <h3 className="font-semibold text-indigo-200">
            Register Processing Facility (Verified vs Unverified)
          </h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <input
              required
              value={facName}
              onChange={(e) => setFacName(e.target.value)}
              placeholder="Facility name *"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100 md:col-span-2"
            />
            <select
              value={facCity}
              onChange={(e) => setFacCity(e.target.value as CityId)}
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            >
              <option value="mumbai">Mumbai</option>
              <option value="jaipur">Jaipur</option>
            </select>
            <select
              value={facType}
              onChange={(e) =>
                setFacType(
                  e.target.value as
                    | "pwd_bitumen_plant"
                    | "paver_block_unit"
                    | "cement_coprocessing",
                )
              }
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            >
              <option value="pwd_bitumen_plant">PWD Bitumen Plant</option>
              <option value="paver_block_unit">Paver Block Unit</option>
              <option value="cement_coprocessing">Cement Co-Processing</option>
            </select>
            <label className="flex items-center gap-2 rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-200">
              <input
                type="checkbox"
                checked={facVerified}
                onChange={(e) => setFacVerified(e.target.checked)}
              />
              <span>Explicitly Verified</span>
            </label>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <input
              type="number"
              step="any"
              required
              value={facLat}
              onChange={(e) => setFacLat(e.target.value)}
              placeholder="Latitude"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
            />
            <input
              type="number"
              step="any"
              required
              value={facLng}
              onChange={(e) => setFacLng(e.target.value)}
              placeholder="Longitude"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
            />
            <input
              value={facNotes}
              onChange={(e) => setFacNotes(e.target.value)}
              placeholder="Authorization / agreement reference"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
            />
          </div>
          <button
            type="submit"
            disabled={epr.busy || !facName.trim()}
            className="rounded-lg border border-indigo-400/50 bg-indigo-500/20 px-4 py-2 font-semibold text-indigo-100 hover:bg-indigo-500/30 disabled:opacity-45"
          >
            Save Facility
          </button>
        </form>
      )}

      {/* Search, Filters, and 6-Scope CSV Exports */}
      <section className="space-y-3 rounded-xl border border-slate-800/90 bg-[#111C2E]/90 p-4 text-xs">
        <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-6">
          <input
            value={epr.filters.search ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({ ...f, search: e.target.value }))
            }
            placeholder="Search ID / location / facility"
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100 lg:col-span-2"
          />
          <select
            value={epr.filters.city ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({ ...f, city: e.target.value as CityId | "" }))
            }
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Cities</option>
            <option value="mumbai">Mumbai</option>
            <option value="jaipur">Jaipur</option>
          </select>
          <select
            value={epr.filters.material_category ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({ ...f, material_category: e.target.value }))
            }
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Categories</option>
            <option value="cat1">Cat I Rigid</option>
            <option value="cat2">Cat II Flexible</option>
            <option value="cat3">Cat III MLP</option>
            <option value="contaminated">Contaminated</option>
          </select>
          <select
            value={epr.filters.processing_status ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({
                ...f,
                processing_status: e.target.value as EprProcessingStatus | "",
              }))
            }
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Stages</option>
            {PROCESSING_STEPS.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
          <select
            value={epr.filters.measurement_status ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({
                ...f,
                measurement_status: e.target.value as "WEIGHED" | "NOT WEIGHED" | "",
              }))
            }
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">Weighed + Unweighed</option>
            <option value="WEIGHED">Weighed Only</option>
            <option value="NOT WEIGHED">Not Weighed Only</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 font-mono text-[10px] uppercase text-slate-400">
              CSV Exports:
            </span>
            {EXPORT_OPTIONS.map((opt) => (
              <a
                key={opt.scope}
                href={getEprExportUrl(opt.scope)}
                target="_blank"
                rel="noreferrer"
                className="rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-[10px] text-cyan-200 hover:border-cyan-400/50"
              >
                {opt.label}
              </a>
            ))}
          </div>
          <input
            value={epr.filters.date_prefix ?? ""}
            onChange={(e) =>
              epr.setFilters((f) => ({ ...f, date_prefix: e.target.value }))
            }
            placeholder="Date filter YYYY-MM-DD"
            className="rounded border border-slate-700 bg-[#0B1120] px-2 py-1 font-mono text-[11px] text-slate-200"
          />
        </div>
      </section>

      {/* Main 2-Column Workspace */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Batch Table (Left 5 cols) */}
        <section className="rounded-xl border border-slate-800/90 bg-[#111C2E]/95 p-4 xl:col-span-5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-cyan-300">
              Waste Batches ({batches.length})
            </h3>
            {epr.loading && (
              <span className="font-mono text-[10px] text-slate-400">Loading...</span>
            )}
          </div>

          {batches.length === 0 ? (
            <div className="mt-4 space-y-3 rounded-lg border border-slate-800 bg-[#0B1120] p-5 text-center text-xs text-slate-400">
              <p>No real waste batches recorded matching current filters.</p>
              <p className="text-[11px] text-slate-500">
                Confirm a Field Operations waste report or create a manual/boom batch to
                begin traceability logging.
              </p>
              <div className="flex justify-center gap-2">
                {onNavigateToField && (
                  <button
                    type="button"
                    onClick={onNavigateToField}
                    className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-[11px] font-semibold text-cyan-100"
                  >
                    Open Field Operations
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setShowCreateBatch(true)}
                  className="rounded-lg border border-teal-400/40 bg-teal-500/15 px-3 py-1.5 text-[11px] font-semibold text-teal-100"
                >
                  + Create Batch
                </button>
              </div>
            </div>
          ) : (
            <div className="mt-3 space-y-2 max-h-[680px] overflow-y-auto pr-1">
              {batches.map((b) => {
                const isSelected = epr.selectedBatch?.id === b.id;
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => void epr.selectBatch(b.id)}
                    className={`w-full rounded-lg border p-3 text-left transition ${
                      isSelected
                        ? "border-cyan-400/60 bg-cyan-950/25"
                        : "border-slate-800 bg-[#0B1120]/90 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-100">
                        {b.id}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                          STATUS_BADGE[b.processing_status]
                        }`}
                      >
                        {b.processing_status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-300">{b.collection_location}</p>
                    <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-slate-400">
                      <span>
                        {b.city.toUpperCase()} · {b.collection_source}
                      </span>
                      <span
                        className={
                          b.measurement_status === "WEIGHED"
                            ? "text-teal-300 font-semibold"
                            : "text-amber-300"
                        }
                      >
                        {b.measured_weight_kg !== null
                          ? `${b.measured_weight_kg.toFixed(1)} kg (WEIGHED)`
                          : "NOT WEIGHED"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Batch Inspector + Operations + Audit Trail (Right 7 cols) */}
        <section className="rounded-xl border border-slate-800/90 bg-[#111C2E]/95 p-4 xl:col-span-7">
          {!epr.selectedBatch ? (
            <div className="flex h-64 items-center justify-center text-xs text-slate-400">
              Select a batch record on the left to inspect weighbridge records, processing
              journey, and SHA-256 ledger trail.
            </div>
          ) : (
            <BatchInspector
              key={epr.selectedBatch.id}
              batch={epr.selectedBatch}
              facilities={facilities}
              busy={epr.busy}
              onRecordWeight={(payload) =>
                epr.recordWeight(epr.selectedBatch!.id, payload)
              }
              onUpdateProcessing={(payload) =>
                epr.updateProcessing(epr.selectedBatch!.id, payload)
              }
              onAppendCorrection={(payload) =>
                epr.appendCorrection(epr.selectedBatch!.id, payload)
              }
            />
          )}
        </section>
      </div>
    </div>
  );
}

function BatchInspector({
  batch,
  facilities,
  busy,
  onRecordWeight,
  onUpdateProcessing,
  onAppendCorrection,
}: {
  batch: EprBatchView;
  facilities: EprFacilityView[];
  busy: boolean;
  onRecordWeight: (payload: {
    weight_kg: number;
    measurement_method: string;
    operator_confirmation?: string | null;
    evidence_attachment?: string | null;
  }) => Promise<void>;
  onUpdateProcessing: (payload: {
    processing_status: EprProcessingStatus;
    destination_id?: string | null;
    receipt_confirmed_at?: string | null;
    processed_weight_kg?: number | null;
    evidence_document?: string | null;
    processing_notes?: string;
    actor?: string | null;
  }) => Promise<void>;
  onAppendCorrection: (payload: {
    correction_reason: string;
    weight_correction?: {
      weight_kg: number;
      measurement_method: string;
      operator_confirmation?: string | null;
    } | null;
    notes?: string | null;
    actor?: string | null;
  }) => Promise<void>;
}) {
  const [weightKg, setWeightKg] = useState("");
  const [weightMethod, setWeightMethod] = useState("weighbridge_scale");
  const [weightOp, setWeightOp] = useState("");
  const [weightRef, setWeightRef] = useState("");

  const [nextStage, setNextStage] = useState<EprProcessingStatus>(batch.processing_status);
  const [destId, setDestId] = useState(batch.destination_id ?? "");
  const [receiptConfirmedAt, setReceiptConfirmedAt] = useState(
    batch.receipt_confirmed_at ?? "",
  );
  const [processedKg, setProcessedKg] = useState("");
  const [procEvidence, setProcEvidence] = useState("");
  const [procNotes, setProcNotes] = useState("");
  const [procActor, setProcActor] = useState("");

  const [corrReason, setCorrReason] = useState("");
  const [corrWeight, setCorrWeight] = useState("");
  const [corrActor, setCorrActor] = useState("");

  const cityFacilities = facilities.filter((f) => f.city === batch.city);
  const currentStepIdx = PROCESSING_STEPS.indexOf(batch.processing_status);

  return (
    <div className="space-y-4 text-xs">
      {/* Header + Location */}
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-bold text-slate-100">{batch.id}</span>
            <span
              className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                STATUS_BADGE[batch.processing_status]
              }`}
            >
              {batch.processing_status}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                batch.measurement_status === "WEIGHED"
                  ? "border-teal-400/40 bg-teal-500/15 text-teal-200"
                  : "border-amber-400/40 bg-amber-500/15 text-amber-200"
              }`}
            >
              {batch.measurement_status}
            </span>
          </div>
          <p className="mt-1 text-slate-300">
            {batch.collection_location} · Collected{" "}
            {batch.collection_timestamp.slice(0, 19).replace("T", " ")} UTC
          </p>
          <p className="mt-0.5 font-mono text-[11px] text-slate-400">
            GPS:{" "}
            {batch.gps_lat !== null && batch.gps_lng !== null
              ? `${batch.gps_lat.toFixed(5)}, ${batch.gps_lng.toFixed(5)} (${batch.location_source})`
              : `Not recorded (${batch.location_source})`}
            {batch.field_submission_id ? ` · Field: ${batch.field_submission_id}` : ""}
            {batch.boom_id ? ` · Boom: ${batch.boom_id}` : ""}
          </p>
        </div>
      </div>

      {/* Separated Confirmed Categories vs AI Visual Estimates */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-teal-500/30 bg-[#0B1120] p-3">
          <p className="font-mono text-[10px] uppercase text-teal-300">
            Material Composition · {batch.material_categories.classification_provenance}
          </p>
          <div className="mt-2 grid grid-cols-2 gap-1 font-mono text-[11px] text-slate-200">
            <span>Cat I Rigid: {batch.material_categories.cat_1_rigid_pct}%</span>
            <span>Cat II Flex: {batch.material_categories.cat_2_flexible_pct}%</span>
            <span>Cat III MLP: {batch.material_categories.cat_3_multilayer_pct}%</span>
            <span>Contam: {batch.material_categories.contaminated_pct}%</span>
            <span>Other: {batch.material_categories.other_unclassified_pct}%</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-700 bg-[#0B1120] p-3">
          <p className="font-mono text-[10px] uppercase text-cyan-300">
            AI Visual Estimate Snapshot ({batch.ai_estimates ? "AI ESTIMATE" : "NONE"})
          </p>
          {batch.ai_estimates ? (
            <>
              <div className="mt-2 grid grid-cols-2 gap-1 font-mono text-[11px] text-slate-300">
                <span>Cat I: {batch.ai_estimates.cat_1_rigid_pct}%</span>
                <span>Cat II: {batch.ai_estimates.cat_2_flexible_pct}%</span>
                <span>Cat III: {batch.ai_estimates.cat_3_multilayer_pct}%</span>
                <span>Fouling: {batch.ai_estimates.fouling_pct}%</span>
              </div>
              <p className="mt-1.5 text-[10px] text-slate-500">
                {batch.ai_estimates.disclaimer}
              </p>
            </>
          ) : (
            <p className="mt-2 text-[11px] text-slate-500">
              No Gemini visual estimate attached. Percentages are never converted to kg.
            </p>
          )}
        </div>
      </div>

      {/* Processing Journey Stepper & Facility Verification */}
      <div className="space-y-2.5 rounded-lg border border-slate-800 bg-[#0B1120] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-semibold text-slate-200">Processing Journey</span>
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
              batch.facility_verification_status === "VERIFIED"
                ? "border-emerald-400/50 bg-emerald-500/15 text-emerald-200"
                : batch.facility_verification_status === "UNVERIFIED"
                  ? "border-amber-400/50 bg-amber-500/15 text-amber-200"
                  : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            Facility: {batch.destination_name ?? "Unassigned"} (
            {batch.facility_verification_status})
          </span>
        </div>

        <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
          {PROCESSING_STEPS.map((st, idx) => (
            <div
              key={st}
              className={`rounded border px-2 py-1 text-center font-mono text-[10px] ${
                idx <= currentStepIdx
                  ? "border-teal-400/50 bg-teal-500/20 text-teal-100"
                  : "border-slate-800 bg-slate-950/70 text-slate-500"
              }`}
            >
              {st}
            </div>
          ))}
        </div>

        {/* Advance Processing Form */}
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await onUpdateProcessing({
              processing_status: nextStage,
              destination_id: destId || null,
              receipt_confirmed_at: receiptConfirmedAt.trim() || null,
              processed_weight_kg: processedKg.trim() ? Number(processedKg) : null,
              evidence_document: procEvidence.trim() || null,
              processing_notes: procNotes.trim(),
              actor: procActor.trim() || null,
            });
            setProcNotes("");
            setProcEvidence("");
          }}
          className="grid grid-cols-1 gap-2 border-t border-slate-800/80 pt-2.5 md:grid-cols-3"
        >
          <select
            value={nextStage}
            onChange={(e) => setNextStage(e.target.value as EprProcessingStatus)}
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          >
            {PROCESSING_STEPS.map((st) => (
              <option key={st} value={st}>
                Stage: {st}
              </option>
            ))}
          </select>
          <select
            value={destId}
            onChange={(e) => setDestId(e.target.value)}
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          >
            <option value="">No destination assigned</option>
            {cityFacilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} ({f.verification_status})
              </option>
            ))}
          </select>
          <input
            type="number"
            step="0.1"
            min="0.1"
            value={processedKg}
            onChange={(e) => setProcessedKg(e.target.value)}
            placeholder="Processed weight kg (if PROCESSED)"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-slate-100"
          />
          <input
            value={procEvidence}
            onChange={(e) => setProcEvidence(e.target.value)}
            placeholder="Receipt / dispatch doc ref"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          />
          {nextStage === "RECEIVED" && (
            <div className="flex gap-1 md:col-span-3">
              <input
                value={receiptConfirmedAt}
                onChange={(e) => setReceiptConfirmedAt(e.target.value)}
                placeholder="Receipt confirmed timestamp ISO UTC (required for RECEIVED)"
                className="w-full rounded border border-teal-500/40 bg-[#0F172A] px-2 py-1.5 font-mono text-slate-100"
              />
              <button
                type="button"
                onClick={() => setReceiptConfirmedAt(new Date().toISOString())}
                className="shrink-0 rounded border border-teal-400/40 bg-teal-500/15 px-2.5 py-1 text-[10px] font-semibold text-teal-100"
              >
                Stamp UTC Now
              </button>
            </div>
          )}
          <input
            value={procNotes}
            onChange={(e) => setProcNotes(e.target.value)}
            placeholder="Processing handoff note"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          />
          <div className="flex gap-1.5">
            <input
              value={procActor}
              onChange={(e) => setProcActor(e.target.value)}
              placeholder="Actor"
              className="w-full rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
            />
            <button
              type="submit"
              disabled={busy}
              className="shrink-0 rounded border border-cyan-400/50 bg-cyan-500/20 px-3 py-1.5 font-semibold text-cyan-100 disabled:opacity-45"
            >
              Update Stage
            </button>
          </div>
        </form>
      </div>

      {/* Weighbridge Measurement Section */}
      <div className="space-y-2 rounded-lg border border-slate-800 bg-[#0B1120] p-3">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-slate-200">
            Weighbridge & Scale Measurements ({batch.weight_records.length})
          </span>
          <span className="font-mono text-[11px] text-teal-300">
            Current Measured:{" "}
            {batch.measured_weight_kg !== null
              ? `${batch.measured_weight_kg.toFixed(2)} kg`
              : "NOT WEIGHED"}
          </span>
        </div>

        {batch.weight_records.length > 0 && (
          <div className="space-y-1">
            {batch.weight_records.map((w) => (
              <div
                key={w.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 font-mono text-[10px] text-slate-300"
              >
                <span>
                  {w.id} · {w.weight_kg.toFixed(2)} kg · {w.measurement_method}
                  {w.is_correction ? " (CORRECTION)" : ""}
                </span>
                <span className="text-slate-400">
                  {w.operator_confirmation ? `Op: ${w.operator_confirmation} · ` : ""}
                  {w.measured_at.slice(0, 19).replace("T", " ")}
                </span>
              </div>
            ))}
          </div>
        )}

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!weightKg.trim()) return;
            await onRecordWeight({
              weight_kg: Number(weightKg),
              measurement_method: weightMethod.trim() || "weighbridge_scale",
              operator_confirmation: weightOp.trim() || null,
              evidence_attachment: weightRef.trim() || null,
            });
            setWeightKg("");
            setWeightRef("");
          }}
          className="grid grid-cols-1 gap-2 border-t border-slate-800/80 pt-2 md:grid-cols-5"
        >
          <input
            type="number"
            step="0.1"
            min="0.1"
            required
            value={weightKg}
            onChange={(e) => setWeightKg(e.target.value)}
            placeholder="Measured kg *"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-slate-100"
          />
          <input
            required
            value={weightMethod}
            onChange={(e) => setWeightMethod(e.target.value)}
            placeholder="Method"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-slate-100"
          />
          <input
            value={weightOp}
            onChange={(e) => setWeightOp(e.target.value)}
            placeholder="Operator"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          />
          <input
            value={weightRef}
            onChange={(e) => setWeightRef(e.target.value)}
            placeholder="Slip / ticket ref"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
          />
          <button
            type="submit"
            disabled={busy || !weightKg.trim()}
            className="rounded border border-teal-400/50 bg-teal-500/20 px-3 py-1.5 font-semibold text-teal-100 disabled:opacity-45"
          >
            Record Weight
          </button>
        </form>
      </div>

      {/* Append-Only Correction Section */}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (corrReason.trim().length < 3) return;
          await onAppendCorrection({
            correction_reason: corrReason.trim(),
            weight_correction: corrWeight.trim()
              ? {
                  weight_kg: Number(corrWeight),
                  measurement_method: "recalibrated_weighbridge",
                  operator_confirmation: corrActor.trim() || null,
                }
              : null,
            actor: corrActor.trim() || null,
          });
          setCorrReason("");
          setCorrWeight("");
        }}
        className="space-y-2 rounded-lg border border-amber-500/25 bg-[#0B1120] p-3"
      >
        <p className="font-semibold text-amber-200">
          Append-Only Correction (Original Events Never Overwritten)
        </p>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-4">
          <input
            required
            minLength={3}
            value={corrReason}
            onChange={(e) => setCorrReason(e.target.value)}
            placeholder="Correction reason * (min 3 chars)"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100 md:col-span-2"
          />
          <input
            type="number"
            step="0.1"
            min="0.1"
            value={corrWeight}
            onChange={(e) => setCorrWeight(e.target.value)}
            placeholder="Corrected kg (optional)"
            className="rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 font-mono text-slate-100"
          />
          <div className="flex gap-1.5">
            <input
              value={corrActor}
              onChange={(e) => setCorrActor(e.target.value)}
              placeholder="Officer"
              className="w-full rounded border border-slate-700 bg-[#0F172A] px-2 py-1.5 text-slate-100"
            />
            <button
              type="submit"
              disabled={busy || corrReason.trim().length < 3}
              className="shrink-0 rounded border border-amber-400/50 bg-amber-500/15 px-3 py-1.5 font-semibold text-amber-100 disabled:opacity-45"
            >
              Append
            </button>
          </div>
        </div>
      </form>

      {/* SHA-256 Hash-Chained Audit Ledger */}
      <div className="space-y-2 rounded-lg border border-slate-800 bg-[#0B1120] p-3">
        <p className="font-semibold text-slate-200">
          SHA-256 Audit Ledger Events ({batch.ledger_events.length})
        </p>
        <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
          {batch.ledger_events.map((ev) => (
            <div
              key={ev.id}
              className="rounded border border-slate-800 bg-slate-950/70 p-2 font-mono text-[10px]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-cyan-200">
                <span>
                  #{ev.seq} · {ev.event_type} · {ev.id}
                </span>
                <span className="text-slate-400">
                  {ev.actor ? `${ev.actor} · ` : ""}
                  {ev.event_timestamp.slice(0, 19).replace("T", " ")}
                </span>
              </div>
              <p className="mt-1 text-slate-400">
                prev={shortHash(ev.previous_hash)} → hash={shortHash(ev.event_hash)}
              </p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: "teal" | "amber";
}) {
  const accentClass =
    accent === "teal"
      ? "text-teal-300"
      : accent === "amber"
        ? "text-amber-300"
        : "text-slate-100";
  return (
    <div className="rounded-xl border border-slate-800/90 bg-[#111C2E]/95 p-3">
      <p className="text-[11px] text-slate-400">{label}</p>
      <p className={`mt-1 font-mono text-lg font-semibold ${accentClass}`}>{value}</p>
      <p className="mt-0.5 text-[10px] text-slate-500">{sub}</p>
    </div>
  );
}

function PctField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (next: string) => void;
}) {
  return (
    <label className="space-y-1">
      <span className="text-[11px] text-slate-400">{label}</span>
      <input
        type="number"
        min="0"
        max="100"
        step="1"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
      />
    </label>
  );
}
