"use client";

import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import {
  confirmFieldClassification,
  fetchFieldSubmissions,
  rerunFieldAiAnalysis,
  submitFieldReport,
  type FieldSubmissionView,
  type LocationSource,
  type WasteComposition,
} from "@/services/api/field";

const QUEUE_STORAGE_KEY = "tideloop_field_pending_queue_v1";

export interface QueuedFieldSubmission {
  clientSubmissionToken: string;
  imageDataUrl: string;
  imageName: string;
  imageType: string;
  city: CityId;
  boomId: string;
  capturedAt: string;
  gpsLat: number | null;
  gpsLng: number | null;
  gpsAccuracyM: number | null;
  locationSource: LocationSource;
  workerNote: string;
  queuedAt: string;
}

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Failed to serialize image for offline queue."));
    reader.readAsDataURL(file);
  });
}

async function dataUrlToFile(dataUrl: string, filename: string, mimeType: string): Promise<File> {
  const res = await fetch(dataUrl);
  const blob = await res.blob();
  return new File([blob], filename, { type: mimeType || blob.type || "image/jpeg" });
}

function loadQueue(): QueuedFieldSubmission[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(QUEUE_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveQueue(items: QueuedFieldSubmission[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(QUEUE_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Storage quota exceeded — ignore gracefully
  }
}

export function useFieldPwa() {
  const [isOnline, setIsOnline] = useState<boolean>(true);
  const [isSecure, setIsSecure] = useState<boolean>(true);
  const [pendingQueue, setPendingQueue] = useState<QueuedFieldSubmission[]>([]);
  const [history, setHistory] = useState<FieldSubmissionView[]>([]);
  const [activeSubmission, setActiveSubmission] = useState<FieldSubmissionView | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [syncingQueue, setSyncingQueue] = useState<boolean>(false);
  const [statusNotice, setStatusNotice] = useState<{
    kind: "success" | "warning" | "error";
    text: string;
  } | null>(null);

  const refreshHistory = useCallback(async () => {
    try {
      const items = await fetchFieldSubmissions(undefined, 25);
      setHistory(items);
    } catch {
      // Offline or backend unavailable — preserve existing history
    }
  }, []);

  const retryPendingQueue = useCallback(async () => {
    const current = loadQueue();
    if (current.length === 0) return;

    setSyncingQueue(true);
    const remaining: QueuedFieldSubmission[] = [];
    let syncedCount = 0;

    for (const item of current) {
      try {
        const file = await dataUrlToFile(item.imageDataUrl, item.imageName, item.imageType);
        const submitted = await submitFieldReport({
          imageFile: file,
          city: item.city,
          boomId: item.boomId || undefined,
          capturedAt: item.capturedAt,
          gpsLat: item.gpsLat,
          gpsLng: item.gpsLng,
          gpsAccuracyM: item.gpsAccuracyM,
          locationSource: item.locationSource,
          workerNote: item.workerNote,
          clientSubmissionToken: item.clientSubmissionToken,
          runAi: true,
        });
        setActiveSubmission(submitted);
        syncedCount += 1;
      } catch {
        remaining.push(item);
      }
    }

    saveQueue(remaining);
    setPendingQueue(remaining);
    setSyncingQueue(false);

    if (syncedCount > 0) {
      await refreshHistory();
      setStatusNotice({
        kind: "success",
        text: `Synced ${syncedCount} queued field report${syncedCount > 1 ? "s" : ""} to the central backend.`,
      });
    } else if (remaining.length > 0) {
      setStatusNotice({
        kind: "warning",
        text: "Still unable to reach backend. Queued reports remain preserved locally on device.",
      });
    }
  }, [refreshHistory]);

  useEffect(() => {
    setIsOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
    setIsSecure(typeof window !== "undefined" ? window.isSecureContext : true);
    setPendingQueue(loadQueue());

    if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }

    void refreshHistory();

    const handleOnline = () => {
      setIsOnline(true);
      void retryPendingQueue();
    };
    const handleOffline = () => {
      setIsOnline(false);
    };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [refreshHistory, retryPendingQueue]);

  const submitReport = useCallback(
    async (params: {
      imageFile: File;
      city: CityId;
      boomId: string;
      capturedAt: string;
      gpsLat: number | null;
      gpsLng: number | null;
      gpsAccuracyM: number | null;
      locationSource: LocationSource;
      workerNote: string;
    }) => {
      setSubmitting(true);
      setStatusNotice(null);
      const token =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `fld-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;

      const queueLocally = async (reason: string) => {
        const dataUrl = await fileToDataUrl(params.imageFile);
        const queuedItem: QueuedFieldSubmission = {
          clientSubmissionToken: token,
          imageDataUrl: dataUrl,
          imageName: params.imageFile.name || "capture.jpg",
          imageType: params.imageFile.type || "image/jpeg",
          city: params.city,
          boomId: params.boomId,
          capturedAt: params.capturedAt,
          gpsLat: params.gpsLat,
          gpsLng: params.gpsLng,
          gpsAccuracyM: params.gpsAccuracyM,
          locationSource: params.locationSource,
          workerNote: params.workerNote,
          queuedAt: new Date().toISOString(),
        };
        const updated = [queuedItem, ...loadQueue()];
        saveQueue(updated);
        setPendingQueue(updated);
        setStatusNotice({
          kind: "warning",
          text: `${reason} Saved locally in Pending Queue — NOT sent to server yet.`,
        });
      };

      if (!navigator.onLine) {
        await queueLocally("Device is offline.");
        setSubmitting(false);
        return null;
      }

      try {
        const created = await submitFieldReport({
          ...params,
          clientSubmissionToken: token,
          runAi: true,
        });
        setActiveSubmission(created);
        await refreshHistory();
        setStatusNotice({
          kind: created.ai_analysis.status === "completed" ? "success" : "warning",
          text:
            created.ai_analysis.status === "completed"
              ? `Submitted (${created.id}). Review Gemini AI estimate and confirm below.`
              : `Submitted (${created.id}) to backend. AI analysis unavailable — please classify manually below.`,
        });
        return created;
      } catch (err) {
        if (err instanceof TypeError) {
          await queueLocally("Backend unreachable.");
        } else {
          setStatusNotice({
            kind: "error",
            text: err instanceof Error ? err.message : "Failed to submit report.",
          });
        }
        return null;
      } finally {
        setSubmitting(false);
      }
    },
    [refreshHistory],
  );

  const confirmClassification = useCallback(
    async (
      submissionId: string,
      payload: WasteComposition & { correction_note: string },
    ) => {
      const updated = await confirmFieldClassification(submissionId, payload);
      setActiveSubmission(updated);
      await refreshHistory();
      setStatusNotice({
        kind: "success",
        text: `Classification confirmed (${updated.id}) and saved to central database.`,
      });
      return updated;
    },
    [refreshHistory],
  );

  const retryAiForSubmission = useCallback(
    async (submissionId: string) => {
      const updated = await rerunFieldAiAnalysis(submissionId);
      setActiveSubmission(updated);
      await refreshHistory();
      return updated;
    },
    [refreshHistory],
  );

  const removeQueuedItem = useCallback((token: string) => {
    const next = loadQueue().filter((item) => item.clientSubmissionToken !== token);
    saveQueue(next);
    setPendingQueue(next);
  }, []);

  return {
    isOnline,
    isSecure,
    pendingQueue,
    history,
    activeSubmission,
    setActiveSubmission,
    submitting,
    syncingQueue,
    statusNotice,
    submitReport,
    confirmClassification,
    retryAiForSubmission,
    retryPendingQueue,
    removeQueuedItem,
    refreshHistory,
  };
}
