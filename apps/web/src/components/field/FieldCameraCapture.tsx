/* eslint-disable @next/next/no-img-element */
"use client";

import { useEffect, useRef, useState } from "react";
import { CameraIcon, RefreshIcon } from "@/components/ui/Icons";

interface FieldCameraCaptureProps {
  capturedFile: File | null;
  previewUrl: string | null;
  isSecureContext: boolean;
  onCaptureFile: (file: File | null, capturedAtIso: string | null) => void;
}

export function FieldCameraCapture({
  capturedFile,
  previewUrl,
  isSecureContext,
  onCaptureFile,
}: FieldCameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [cameraActive, setCameraActive] = useState<boolean>(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  useEffect(() => {
    return () => {
      stopStream();
    };
  }, []);

  const startCamera = async () => {
    setCameraError(null);
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setCameraError(
        "Live camera API is unavailable in this browser/context (requires HTTPS or localhost). Use the file-upload fallback below.",
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          void videoRef.current.play();
        }
      });
    } catch (err) {
      const detail =
        err instanceof Error ? err.message : "Camera permission denied or no camera found.";
      setCameraError(
        `Camera access unavailable (${detail}). Use the file-upload / phone camera picker below.`,
      );
    }
  };

  const snapPhoto = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return;

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `field-${Date.now()}.jpg`, {
          type: "image/jpeg",
        });
        onCaptureFile(file, new Date().toISOString());
        stopStream();
      },
      "image/jpeg",
      0.9,
    );
  };

  const handleFileChange = (file: File | null) => {
    if (!file) return;
    stopStream();
    setCameraError(null);
    onCaptureFile(file, new Date().toISOString());
  };

  return (
    <section
      aria-label="Mobile camera capture"
      className="space-y-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/90 p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-300">
            1. Waste Photograph
          </h2>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Use device camera or upload a photo (JPEG/PNG/WebP, max 10 MB)
          </p>
        </div>
        {capturedFile && (
          <span className="rounded-full border border-teal-400/35 bg-teal-500/15 px-2.5 py-0.5 font-mono text-[10px] text-teal-200">
            Ready
          </span>
        )}
      </div>

      {!isSecureContext && (
        <div className="rounded-xl border border-amber-400/35 bg-amber-950/30 px-3 py-2 text-[11px] text-amber-200">
          Browser camera and GPS APIs require a secure context (HTTPS or localhost). File upload remains available.
        </div>
      )}

      {/* Live Video Stream */}
      {cameraActive && (
        <div className="space-y-2.5">
          <div className="overflow-hidden rounded-xl border border-cyan-400/40 bg-black">
            <video
              ref={videoRef}
              playsInline
              muted
              className="max-h-72 w-full object-cover"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={snapPhoto}
              className="min-h-11 rounded-xl border border-teal-400/50 bg-teal-500/20 px-4 text-xs font-semibold text-teal-100"
            >
              Take Photograph
            </button>
            <button
              type="button"
              onClick={stopStream}
              className="min-h-11 rounded-xl border border-slate-700 bg-[#0B1120] px-4 text-xs font-medium text-slate-300"
            >
              Cancel Camera
            </button>
          </div>
        </div>
      )}

      {/* Captured Preview */}
      {!cameraActive && previewUrl && (
        <div className="space-y-2.5">
          <div className="overflow-hidden rounded-xl border border-slate-700 bg-black/40">
            <img
              src={previewUrl}
              alt="Captured waste photograph preview"
              className="max-h-64 w-full object-contain"
            />
          </div>
          <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
            <span className="truncate font-mono">{capturedFile?.name}</span>
            <span className="shrink-0 font-mono">
              {capturedFile ? `${(capturedFile.size / 1024).toFixed(0)} KB` : ""}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => {
                onCaptureFile(null, null);
                void startCamera();
              }}
              className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-cyan-400/35 bg-cyan-500/15 text-xs font-semibold text-cyan-100"
            >
              <RefreshIcon className="h-3.5 w-3.5" />
              <span>Retake Photo</span>
            </button>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="min-h-11 rounded-xl border border-slate-700 bg-[#0B1120] text-xs font-medium text-slate-200"
            >
              Choose Another File
            </button>
          </div>
        </div>
      )}

      {/* Initial Capture Controls */}
      {!cameraActive && !previewUrl && (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => void startCamera()}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-4 text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/25"
          >
            <CameraIcon className="h-4 w-4 text-cyan-300" />
            <span>Open Live Camera</span>
          </button>

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-slate-700 bg-[#0B1120] px-4 text-xs font-semibold text-slate-200 transition hover:border-teal-400/40"
          >
            <span>Upload / Phone Picker</span>
          </button>
        </div>
      )}

      {cameraError && (
        <p className="rounded-xl border border-amber-400/35 bg-amber-950/30 px-3 py-2 text-[11px] text-amber-200">
          {cameraError}
        </p>
      )}

      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        capture="environment"
        onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
        className="hidden"
      />
    </section>
  );
}
