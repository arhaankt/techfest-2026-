"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import type { CityId } from "@/services/api/commandCentre";
import {
  createMobileCameraSession,
  getMobileWsIngestUrl,
  stopMobileCameraSession,
  uploadMobileFrameHttp,
} from "@/services/api/vision";
import { CommandGridIcon, TideLoopMark } from "@/components/ui/Icons";

interface FrameAck {
  ok: boolean;
  realtime_state?: string;
  detection_label?: string;
  frames_received?: number;
  last_frame_at?: string;
  detection_count?: number;
  boom_coverage_pct?: number | null;
  error?: string;
}

function MobileCameraClient() {
  const searchParams = useSearchParams();
  const initialSession = searchParams.get("session") ?? "";
  const initialToken = searchParams.get("token") ?? "";
  const initialCity = (searchParams.get("city") === "jaipur" ? "jaipur" : "mumbai") as CityId;
  const initialBoom = searchParams.get("boom") ?? (initialCity === "mumbai" ? "M01" : "J01");

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const captureTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const intentionalStopRef = useRef(false);

  const [sessionId, setSessionId] = useState(initialSession);
  const [ingestToken, setIngestToken] = useState(initialToken);
  const [viewerToken, setViewerToken] = useState("");
  const [city, setCity] = useState<CityId>(initialCity);
  const [boomId, setBoomId] = useState(initialBoom);
  const [label, setLabel] = useState("Android Live Test Camera");
  const [facingMode, setFacingMode] = useState<"environment" | "user">("environment");
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState("");
  const [captureFps, setCaptureFps] = useState(1.5);

  const [isSecureCtx, setIsSecureCtx] = useState(true);
  const [hasMediaApi, setHasMediaApi] = useState(true);
  const [cameraActive, setCameraActive] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [connStatus, setConnStatus] = useState<
    "NOT CONFIGURED" | "CONNECTING" | "CONNECTED" | "RECONNECTING" | "DISCONNECTED" | "ERROR"
  >(initialSession && initialToken ? "DISCONNECTED" : "NOT CONFIGURED");
  const [ack, setAck] = useState<FrameAck | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const secure = typeof window !== "undefined" ? window.isSecureContext : true;
    const mediaSupported =
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    const id = setTimeout(() => {
      setIsSecureCtx(secure);
      setHasMediaApi(mediaSupported);
    }, 0);
    return () => clearTimeout(id);
  }, []);

  const releaseAllResources = useCallback(() => {
    intentionalStopRef.current = true;
    if (captureTimerRef.current) {
      clearInterval(captureTimerRef.current);
      captureTimerRef.current = null;
    }
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      try {
        wsRef.current.close(1000, "Operator stopped mobile stream");
      } catch {
        // ignore close errors
      }
      wsRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraActive(false);
    setStreaming(false);
  }, []);

  useEffect(() => {
    return () => {
      releaseAllResources();
    };
  }, [releaseAllResources]);

  const startDeviceCamera = async (): Promise<MediaStream | null> => {
    setErrorMsg(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorMsg(
        "Browser camera API unavailable. Open over HTTPS or localhost (browsers block getUserMedia on plain HTTP LAN URLs).",
      );
      return null;
    }

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
    }

    try {
      const constraints: MediaStreamConstraints = {
        video: selectedDeviceId
          ? { deviceId: { exact: selectedDeviceId }, width: { ideal: 960 }, height: { ideal: 540 } }
          : { facingMode, width: { ideal: 960 }, height: { ideal: 540 } },
        audio: false,
      };
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      mediaStreamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      setCameraActive(true);

      const allDevices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
      setDevices(allDevices.filter((d) => d.kind === "videoinput"));
      return stream;
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? `Camera permission/open failed: ${err.message}`
          : "Unable to open phone camera.",
      );
      return null;
    }
  };

  const startFrameLoop = (sid: string, tok: string, fps: number) => {
    if (captureTimerRef.current) {
      clearInterval(captureTimerRef.current);
    }
    const intervalMs = Math.max(250, Math.round(1000 / Math.max(0.2, Math.min(4.0, fps))));
    captureTimerRef.current = setInterval(() => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      const ws = wsRef.current;
      if (!video || !canvas || video.videoWidth <= 0 || video.videoHeight <= 0) return;

      canvas.width = Math.min(640, video.videoWidth);
      canvas.height = Math.round((canvas.width / video.videoWidth) * video.videoHeight);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

      canvas.toBlob(
        (blob) => {
          if (!blob) return;
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(blob);
          } else if (ws === null && !intentionalStopRef.current) {
            void uploadMobileFrameHttp(sid, tok, blob).catch(() => {});
          }
        },
        "image/jpeg",
        0.78,
      );
    }, intervalMs);
  };

  const openWebSocket = (sid: string, tok: string, fps: number) => {
    const wsUrl = getMobileWsIngestUrl(sid, tok);
    setConnStatus("CONNECTING");
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      setConnStatus("CONNECTED");
      setStreaming(true);
      setErrorMsg(null);
      startFrameLoop(sid, tok, fps);
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as FrameAck;
        setAck(parsed);
        if (!parsed.ok && parsed.error) {
          setErrorMsg(parsed.error);
        }
      } catch {
        // ignore non-json message
      }
    };

    ws.onerror = () => {
      if (!intentionalStopRef.current) {
        setErrorMsg("WebSocket transport error; attempting safe reconnect.");
      }
    };

    ws.onclose = () => {
      if (captureTimerRef.current) {
        clearInterval(captureTimerRef.current);
        captureTimerRef.current = null;
      }
      wsRef.current = null;
      if (intentionalStopRef.current) {
        setConnStatus("DISCONNECTED");
        setStreaming(false);
        return;
      }
      setConnStatus("RECONNECTING");
      reconnectTimerRef.current = setTimeout(() => {
        if (!intentionalStopRef.current) {
          openWebSocket(sid, tok, fps);
        }
      }, 2500);
    };
  };

  const handleStartLiveStream = async () => {
    setErrorMsg(null);
    intentionalStopRef.current = false;

    const stream = mediaStreamRef.current ?? (await startDeviceCamera());
    if (!stream) return;

    let sid = sessionId.trim();
    let tok = ingestToken.trim();

    if (!sid || !tok) {
      try {
        const pair = await createMobileCameraSession({
          city,
          boom_id: boomId.trim() || null,
          label: label.trim() || "Android Mobile Camera",
          inference_fps: captureFps,
        });
        sid = pair.session.session_id;
        tok = pair.ingest_token;
        setSessionId(sid);
        setIngestToken(tok);
        setViewerToken(pair.viewer_token);
      } catch (err) {
        setErrorMsg(
          err instanceof Error ? err.message : "Failed to initialize backend mobile session.",
        );
        return;
      }
    }

    openWebSocket(sid, tok, captureFps);
  };

  const handleStopStream = async () => {
    const sid = sessionId.trim();
    const tok = ingestToken.trim() || viewerToken.trim();
    releaseAllResources();
    setConnStatus("DISCONNECTED");
    if (sid && tok) {
      try {
        await stopMobileCameraSession(sid, tok);
      } catch {
        // ignore cleanup network error
      }
    }
  };

  return (
    <div className="tideloop-grid-bg min-h-dvh bg-[#0B1120] text-slate-100">
      <div className="mx-auto flex min-h-dvh w-full max-w-lg flex-col border-x border-slate-800/80 bg-[#0B1120]/95">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-2 border-b border-slate-800 bg-[#0B1120]/95 px-4 py-3 backdrop-blur-md">
          <div className="flex items-center gap-2.5">
            <TideLoopMark className="h-8 w-8 shrink-0" />
            <div>
              <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-amber-300">
                LIVE TEST CAMERA · NOT MUNICIPAL CCTV
              </p>
              <p className="text-sm font-semibold text-slate-100">
                Android Mobile Live Stream
              </p>
            </div>
          </div>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#0F172A] px-2.5 py-1.5 text-[11px] font-medium text-slate-200"
          >
            <CommandGridIcon className="h-3.5 w-3.5 text-cyan-300" />
            <span>Dashboard</span>
          </Link>
        </header>

        <main className="flex-1 space-y-4 p-4">
          {(!isSecureCtx || !hasMediaApi) && (
            <div className="rounded-xl border border-rose-500/45 bg-rose-950/35 p-3 text-xs text-rose-100">
              <p className="font-semibold">HTTPS or Localhost Required for Camera Permission</p>
              <p className="mt-1 text-[11px] text-rose-200">
                Mobile browsers block <span className="font-mono">getUserMedia()</span> on plain HTTP LAN IPs.
                Use HTTPS (e.g., Cloudflare Tunnel / ngrok) or connect Android via USB with{" "}
                <span className="font-mono">adb reverse tcp:3000 tcp:3000</span> &amp;{" "}
                <span className="font-mono">adb reverse tcp:8000 tcp:8000</span> and open{" "}
                <span className="font-mono">http://localhost:3000/camera</span>.
              </p>
            </div>
          )}

          {/* Live Local Camera Viewport */}
          <section className="overflow-hidden rounded-2xl border border-slate-800 bg-[#060D1A]">
            <div className="relative aspect-[16/10] w-full bg-black">
              <video
                ref={videoRef}
                playsInline
                muted
                autoPlay
                className="h-full w-full object-cover"
              />
              {!cameraActive && (
                <div className="absolute inset-0 flex flex-col items-center justify-center p-4 text-center text-xs text-slate-400">
                  <p className="font-mono font-semibold text-slate-200">
                    CAMERA PERMISSION NOT ACTIVE
                  </p>
                  <p className="mt-1 text-[11px]">
                    Tap &ldquo;Start Live Camera Stream&rdquo; below to request browser camera permission.
                  </p>
                </div>
              )}
              <div className="absolute inset-x-2.5 top-2.5 flex items-center justify-between gap-2">
                <span className="rounded bg-black/75 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-300">
                  LIVE TEST CAMERA
                </span>
                <span className="rounded-full border border-slate-700 bg-black/80 px-2.5 py-0.5 font-mono text-[10px] text-cyan-200">
                  {connStatus}
                </span>
              </div>
            </div>
            <canvas ref={canvasRef} className="hidden" />
          </section>

          {/* Controls */}
          <section className="space-y-3 rounded-2xl border border-slate-800 bg-[#0F172A]/90 p-4 text-xs">
            <div className="grid grid-cols-2 gap-2.5">
              <label className="space-y-1">
                <span className="text-[11px] text-slate-400">Camera Lens</span>
                <select
                  value={facingMode}
                  onChange={(e) => setFacingMode(e.target.value as "environment" | "user")}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                >
                  <option value="environment">Rear Camera (environment)</option>
                  <option value="user">Front Camera (user)</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-[11px] text-slate-400">Send FPS ({captureFps})</span>
                <input
                  type="range"
                  min="0.5"
                  max="4"
                  step="0.5"
                  value={captureFps}
                  onChange={(e) => setCaptureFps(Number(e.target.value))}
                  className="mt-2 w-full"
                />
              </label>
            </div>

            {devices.length > 0 && (
              <label className="block space-y-1">
                <span className="text-[11px] text-slate-400">Hardware Device Override</span>
                <select
                  value={selectedDeviceId}
                  onChange={(e) => setSelectedDeviceId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                >
                  <option value="">Auto ({facingMode})</option>
                  {devices.map((d, i) => (
                    <option key={d.deviceId} value={d.deviceId}>
                      {d.label || `Camera ${i + 1}`}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {!initialSession && (
              <div className="grid grid-cols-2 gap-2.5">
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value as CityId)}
                  className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                >
                  <option value="mumbai">Mumbai</option>
                  <option value="jaipur">Jaipur</option>
                </select>
                <input
                  value={boomId}
                  onChange={(e) => setBoomId(e.target.value)}
                  placeholder="Boom ID (e.g. M01)"
                  className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 font-mono text-slate-100"
                />
                <input
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="Camera label"
                  className="col-span-2 rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-2 text-slate-100"
                />
              </div>
            )}

            {errorMsg && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-950/35 px-3 py-2 text-[11px] text-rose-200">
                {errorMsg}
              </div>
            )}

            <div className="flex gap-2">
              {!streaming ? (
                <button
                  type="button"
                  onClick={() => void handleStartLiveStream()}
                  className="min-h-12 flex-1 rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 font-semibold text-teal-100"
                >
                  Start Live Camera Stream
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void handleStopStream()}
                  className="min-h-12 flex-1 rounded-xl border border-rose-400/50 bg-rose-500/20 px-4 font-semibold text-rose-100"
                >
                  Stop Camera &amp; Release Resources
                </button>
              )}
            </div>
          </section>

          {/* Pairing & Telemetry */}
          {sessionId && (
            <section className="space-y-1.5 rounded-2xl border border-slate-800 bg-[#0F172A] p-4 font-mono text-[11px] text-slate-300">
              <p className="text-cyan-300">Session ID: {sessionId}</p>
              {viewerToken && (
                <p className="break-all text-amber-200">
                  Desktop Pair Viewer Token: {viewerToken}
                </p>
              )}
              {ack && (
                <>
                  <p>
                    Frames Sent: {ack.frames_received ?? 0} · Model:{" "}
                    {ack.detection_label ?? "DETECTION UNAVAILABLE"}
                  </p>
                  <p>
                    Detections: {ack.detection_count ?? 0} · CV Fill:{" "}
                    {ack.boom_coverage_pct !== null && ack.boom_coverage_pct !== undefined
                      ? `${ack.boom_coverage_pct}% (CV ESTIMATE)`
                      : "N/A"}
                  </p>
                </>
              )}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

export default function MobileCameraPage() {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-[#0B1120] p-6 text-xs text-slate-300">Loading mobile camera module...</div>}>
      <MobileCameraClient />
    </Suspense>
  );
}
