/* eslint-disable @next/next/no-img-element */
"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { getApiBaseUrl } from "@/services/api/client";
import type { BoomLocation, CityId } from "@/services/api/commandCentre";
import {
  createMobileCameraSession,
  fetchMobileSessionDetail,
  stopMobileCameraSession,
  type MobileCameraSessionView,
  type MobileSessionPairResponse,
} from "@/services/api/vision";

interface MobileCameraDesktopPanelProps {
  city: CityId;
  booms: BoomLocation[];
}

export function MobileCameraDesktopPanel({
  city,
  booms,
}: MobileCameraDesktopPanelProps) {
  const [label, setLabel] = useState("Android Field Phone Test");
  const [boomId, setBoomId] = useState(booms[0]?.id ?? "");
  const [fps, setFps] = useState("1.5");
  const [thresholdPct, setThresholdPct] = useState("80");

  const [paired, setPaired] = useState<MobileSessionPairResponse | null>(null);
  const [viewerToken, setViewerToken] = useState("");
  const [manualSid, setManualSid] = useState("");
  const [manualToken, setManualToken] = useState("");
  const [sessionView, setSessionView] = useState<MobileCameraSessionView | null>(null);
  const [origin, setOrigin] = useState("http://localhost:3000");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const id = setTimeout(() => setOrigin(window.location.origin), 0);
      return () => clearTimeout(id);
    }
    return undefined;
  }, []);

  const activeSid = sessionView?.session_id ?? paired?.session.session_id ?? "";

  useEffect(() => {
    if (!activeSid || !viewerToken || sessionView?.stream_active === false) {
      return;
    }
    let cancelled = false;
    const poll = async () => {
      try {
        const fresh = await fetchMobileSessionDetail(activeSid, viewerToken);
        if (!cancelled) setSessionView(fresh);
      } catch {
        // ignore transient poll error
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), 2000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeSid, viewerToken, sessionView?.stream_active]);

  const handleCreateSession = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const res = await createMobileCameraSession({
        city,
        boom_id: boomId || null,
        label: label.trim() || "Android Mobile Camera",
        inference_fps: Number(fps) || 1.5,
        alert_coverage_threshold_pct: Number(thresholdPct) || 80,
      });
      setPaired(res);
      setViewerToken(res.viewer_token);
      setSessionView(res.session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create mobile camera session.");
    } finally {
      setBusy(false);
    }
  };

  const handleAttachExisting = async (e: FormEvent) => {
    e.preventDefault();
    if (!manualSid.trim() || !manualToken.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const view = await fetchMobileSessionDetail(manualSid.trim(), manualToken.trim());
      setViewerToken(manualToken.trim());
      setSessionView(view);
      setPaired(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid mobile session ID or viewer token.");
    } finally {
      setBusy(false);
    }
  };

  const handleStopSession = async () => {
    if (!activeSid || !viewerToken) return;
    setBusy(true);
    try {
      const stopped = await stopMobileCameraSession(activeSid, viewerToken);
      setSessionView(stopped);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to stop session.");
    } finally {
      setBusy(false);
    }
  };

  const mobileFullUrl = paired ? `${origin}${paired.mobile_connect_path}` : "";
  const mjpegStreamUrl =
    activeSid && viewerToken && sessionView?.realtime_state === "CONNECTED" && sessionView.stream_active
      ? `${getApiBaseUrl()}/api/v1/vision/mobile-sessions/${encodeURIComponent(activeSid)}/stream?token=${encodeURIComponent(viewerToken)}`
      : null;

  return (
    <div className="space-y-4 text-xs">
      {/* Intro + Pairing Controls */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <form
          onSubmit={handleCreateSession}
          className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 xl:col-span-7"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-amber-200">
              LIVE TEST CAMERA
            </span>
            <h3 className="text-sm font-semibold text-slate-100">
              Connect Android Mobile Browser as Temporary Live Camera
            </h3>
          </div>
          <p className="text-slate-400">
            Streams real camera frames over an authenticated WebSocket directly to the FastAPI
            VisionEngine. Distinct from municipal RTSP CCTV hardware.
          </p>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Device Label (e.g. Android Phone)"
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            />
            <select
              value={boomId}
              onChange={(e) => setBoomId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
            >
              <option value="">No boom tag</option>
              {booms.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.id} — {b.name}
                </option>
              ))}
            </select>
            <label className="text-[11px] text-slate-400">
              YOLO Inference FPS (0.2–5)
              <input
                type="number"
                step="0.5"
                min="0.2"
                max="5"
                value={fps}
                onChange={(e) => setFps(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
            <label className="text-[11px] text-slate-400">
              Alert Coverage Threshold (%)
              <input
                type="number"
                step="5"
                min="10"
                max="100"
                value={thresholdPct}
                onChange={(e) => setThresholdPct(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 font-mono text-slate-100"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={busy}
              className="rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 py-2 font-semibold text-teal-100 hover:bg-teal-500/30 disabled:opacity-45"
            >
              Generate Paired Mobile Camera Link
            </button>
            <Link
              href="/camera"
              className="rounded-xl border border-slate-700 bg-[#0B1120] px-3 py-2 text-slate-200 hover:border-cyan-400/40"
            >
              Open Local /camera Test Page
            </Link>
          </div>

          {paired && (
            <div className="space-y-2 rounded-xl border border-teal-500/35 bg-[#0B1120] p-3">
              <p className="font-mono text-[11px] font-semibold text-teal-200">
                Session {paired.session.session_id} Created (Token Protected)
              </p>
              <p className="break-all rounded border border-slate-800 bg-black/50 p-2 font-mono text-[10px] text-cyan-200">
                {mobileFullUrl}
              </p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(mobileFullUrl);
                    setCopied(true);
                  }}
                  className="rounded border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-semibold text-cyan-100"
                >
                  {copied ? "Copied Link!" : "Copy Phone Link"}
                </button>
                <a
                  href={paired.mobile_connect_path}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-200"
                >
                  Open in Tab
                </a>
              </div>
              <p className="text-[10px] text-slate-400">
                Note for Android over Wi-Fi: Mobile browsers block camera access on plain HTTP LAN
                addresses. Open via HTTPS (tunnel/reverse proxy) or use USB{" "}
                <span className="font-mono">adb reverse tcp:3000 tcp:3000</span> +{" "}
                <span className="font-mono">adb reverse tcp:8000 tcp:8000</span> with{" "}
                <span className="font-mono">http://localhost:3000/camera?...</span>.
              </p>
            </div>
          )}
        </form>

        {/* Attach Phone-Initiated Session */}
        <form
          onSubmit={handleAttachExisting}
          className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5 xl:col-span-5"
        >
          <p className="font-semibold text-slate-200">
            Or Pair Session Started Directly on Phone
          </p>
          <p className="text-[11px] text-slate-400">
            Feeds are never public. Paste the Session ID and Viewer Token displayed on your phone
            browser to authorize viewing here.
          </p>
          <input
            value={manualSid}
            onChange={(e) => setManualSid(e.target.value)}
            placeholder="Session ID (MOB-XXXXXXXX)"
            className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
          />
          <input
            value={manualToken}
            onChange={(e) => setManualToken(e.target.value)}
            placeholder="Viewer Token"
            className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
          />
          <button
            type="submit"
            disabled={busy || !manualSid.trim() || !manualToken.trim()}
            className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-2 font-semibold text-cyan-100 disabled:opacity-45"
          >
            Authorize &amp; View Stream
          </button>
          {error && <p className="text-rose-300">{error}</p>}
        </form>
      </div>

      {/* Live Annotated Mobile Stream Monitor */}
      {sessionView && (
        <section className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-200">
                  {sessionView.source_label}
                </span>
                <span className="font-mono font-semibold text-slate-100">
                  {sessionView.session_id} · {sessionView.label}
                </span>
                <span className="rounded-full border border-slate-700 bg-[#0B1120] px-2.5 py-0.5 font-mono text-[10px] text-cyan-200">
                  {sessionView.realtime_state}
                </span>
              </div>
              <p className="mt-1 font-mono text-[11px] text-slate-400">
                YOLO: {sessionView.detection_label} · Frames Received: {sessionView.frames_received} ·
                Last Frame:{" "}
                {sessionView.last_frame_at
                  ? new Date(sessionView.last_frame_at).toLocaleTimeString()
                  : "Waiting for mobile browser..."}
              </p>
            </div>
            {sessionView.stream_active && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleStopSession()}
                className="rounded-lg border border-rose-400/45 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-100"
              >
                Stop Mobile Session
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="relative aspect-video overflow-hidden rounded-xl border border-slate-800 bg-[#060D1A] lg:col-span-7">
              {mjpegStreamUrl ? (
                <img
                  src={mjpegStreamUrl}
                  alt="Authenticated live mobile test camera feed"
                  className="h-full w-full object-contain"
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center p-4 text-center text-slate-400">
                  <p className="font-mono font-semibold text-slate-200">
                    {sessionView.realtime_state === "CONNECTING"
                      ? "AWAITING ANDROID BROWSER FRAMES..."
                      : "LIVE TEST CAMERA DISCONNECTED"}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {sessionView.last_error ??
                      "Open the paired /camera link on your phone and press Start Live Camera Stream."}
                  </p>
                </div>
              )}
            </div>

            <div className="space-y-2.5 rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 font-mono text-[11px] lg:col-span-5">
              <p className="text-cyan-300">Live Detection &amp; Tracking Telemetry</p>
              <p>
                Detections:{" "}
                <span className="text-slate-100">
                  {sessionView.latest_analysis?.detection_count ?? 0}
                </span>
              </p>
              <p>
                Measured Stream FPS:{" "}
                <span className="text-slate-100">
                  {sessionView.measured_fps !== null ? `${sessionView.measured_fps} fps` : "—"}
                </span>
              </p>
              <p className="text-teal-300">
                Boom Coverage (CV ESTIMATE):{" "}
                {sessionView.latest_analysis?.boom_fill_estimate
                  .estimated_surface_coverage_pct !== null &&
                sessionView.latest_analysis?.boom_fill_estimate
                  .estimated_surface_coverage_pct !== undefined
                  ? `${sessionView.latest_analysis.boom_fill_estimate.estimated_surface_coverage_pct}%`
                  : "Awaiting Weights"}
              </p>
              <p className="text-[10px] text-slate-500">
                Supported Classes:{" "}
                {sessionView.supported_classes.length > 0
                  ? sessionView.supported_classes.join(", ")
                  : "None (DETECTION UNAVAILABLE)"}
              </p>
              {sessionView.latest_analysis && sessionView.latest_analysis.detections.length > 0 && (
                <div className="max-h-36 space-y-1 overflow-y-auto border-t border-slate-800 pt-2">
                  {sessionView.latest_analysis.detections.map((d, i) => (
                    <p key={i} className="text-[10px] text-teal-200">
                      {d.track_id !== null ? `#${d.track_id} ` : ""}
                      {d.label} ({Math.round(d.confidence * 100)}%)
                    </p>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
