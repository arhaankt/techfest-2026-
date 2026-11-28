"use client";

import { useState } from "react";
import type { LocationSource } from "@/services/api/field";
import { MapPinIcon } from "@/components/ui/Icons";

export interface GpsState {
  latitude: number | null;
  longitude: number | null;
  accuracyM: number | null;
  locationSource: LocationSource;
  acquiredAt: string | null;
}

interface FieldGpsSelectorProps {
  gps: GpsState;
  isSecureContext: boolean;
  onChangeGps: (next: GpsState) => void;
}

export function FieldGpsSelector({
  gps,
  isSecureContext,
  onChangeGps,
}: FieldGpsSelectorProps) {
  const [acquiring, setAcquiring] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [manualLat, setManualLat] = useState("");
  const [manualLng, setManualLng] = useState("");

  const requestBrowserGps = () => {
    setGpsError(null);
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGpsError(
        "Geolocation API is unavailable. You may submit with UNAVAILABLE location or enter coordinates manually.",
      );
      return;
    }

    setAcquiring(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setAcquiring(false);
        setManualOpen(false);
        onChangeGps({
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
          accuracyM:
            typeof pos.coords.accuracy === "number"
              ? Math.round(pos.coords.accuracy)
              : null,
          locationSource: "LIVE",
          acquiredAt: new Date(pos.timestamp || Date.now()).toISOString(),
        });
      },
      (err) => {
        setAcquiring(false);
        setGpsError(
          `GPS permission denied or unavailable (${err.message}). Submission is still allowed with Location Unavailable.`,
        );
        onChangeGps({
          latitude: null,
          longitude: null,
          accuracyM: null,
          locationSource: "UNAVAILABLE",
          acquiredAt: null,
        });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 },
    );
  };

  const applyManualCoordinates = () => {
    const lat = Number(manualLat);
    const lng = Number(manualLng);
    if (
      !manualLat.trim() ||
      !manualLng.trim() ||
      Number.isNaN(lat) ||
      Number.isNaN(lng) ||
      lat < -90 ||
      lat > 90 ||
      lng < -180 ||
      lng > 180
    ) {
      setGpsError("Enter valid latitude (-90..90) and longitude (-180..180).");
      return;
    }
    setGpsError(null);
    setManualOpen(false);
    onChangeGps({
      latitude: Number(lat.toFixed(6)),
      longitude: Number(lng.toFixed(6)),
      accuracyM: null,
      locationSource: "MANUALLY CONFIRMED",
      acquiredAt: new Date().toISOString(),
    });
  };

  const badgeTone =
    gps.locationSource === "LIVE"
      ? "border-teal-400/35 bg-teal-500/15 text-teal-200"
      : gps.locationSource === "MANUALLY CONFIRMED"
        ? "border-cyan-400/35 bg-cyan-500/15 text-cyan-200"
        : "border-slate-700 bg-slate-900 text-slate-300";

  return (
    <section
      aria-label="GPS location acquisition"
      className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-300">
            2. GPS Location
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Browser GPS requires user permission and HTTPS (or localhost)
          </p>
        </div>
        <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${badgeTone}`}>
          {gps.locationSource}
        </span>
      </div>

      {!isSecureContext && (
        <p className="text-[11px] text-amber-200">
          Non-secure HTTP context detected — browser geolocation may be blocked on phones.
        </p>
      )}

      {gps.latitude !== null && gps.longitude !== null ? (
        <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3 font-mono text-xs">
          <p className="text-slate-100">
            {gps.latitude.toFixed(6)}°, {gps.longitude.toFixed(6)}°
          </p>
          <p className="mt-1 text-[11px] text-slate-400">
            Accuracy: {gps.accuracyM !== null ? `±${gps.accuracyM} m` : "Manual entry"} · Source:{" "}
            {gps.locationSource}
          </p>
        </div>
      ) : (
        <p className="rounded-xl border border-slate-800 bg-[#0B1120] px-3 py-2 text-[11px] text-slate-400">
          No GPS coordinates acquired yet. Submissions remain allowed with UNAVAILABLE location.
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          disabled={acquiring}
          onClick={requestBrowserGps}
          className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-cyan-400/35 bg-cyan-500/15 px-3 text-xs font-semibold text-cyan-100 disabled:opacity-50"
        >
          <MapPinIcon className="h-3.5 w-3.5 text-cyan-300" />
          <span>{acquiring ? "Acquiring..." : "Acquire GPS"}</span>
        </button>

        <button
          type="button"
          onClick={() => setManualOpen((prev) => !prev)}
          className="min-h-11 rounded-xl border border-slate-700 bg-[#0B1120] px-3 text-xs font-medium text-slate-200"
        >
          {manualOpen ? "Close Manual Entry" : "Manual Override"}
        </button>
      </div>

      {manualOpen && (
        <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-3">
          <p className="text-[11px] text-cyan-200">
            Manual coordinates are explicitly tagged as MANUALLY CONFIRMED.
          </p>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="number"
              step="0.000001"
              value={manualLat}
              onChange={(e) => setManualLat(e.target.value)}
              placeholder="Latitude"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-xs text-slate-100"
            />
            <input
              type="number"
              step="0.000001"
              value={manualLng}
              onChange={(e) => setManualLng(e.target.value)}
              placeholder="Longitude"
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-2 font-mono text-xs text-slate-100"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={applyManualCoordinates}
              className="flex-1 rounded-lg border border-cyan-400/40 bg-cyan-500/20 py-2 text-xs font-semibold text-cyan-100"
            >
              Apply Manual Coordinates
            </button>
            <button
              type="button"
              onClick={() => {
                setManualOpen(false);
                onChangeGps({
                  latitude: null,
                  longitude: null,
                  accuracyM: null,
                  locationSource: "UNAVAILABLE",
                  acquiredAt: null,
                });
              }}
              className="rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-xs text-slate-300"
            >
              Clear
            </button>
          </div>
        </div>
      )}

      {gpsError && (
        <p className="rounded-xl border border-amber-400/35 bg-amber-950/30 px-3 py-2 text-[11px] text-amber-200">
          {gpsError}
        </p>
      )}
    </section>
  );
}
