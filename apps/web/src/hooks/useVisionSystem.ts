"use client";

import { useCallback, useEffect, useState } from "react";
import type { CityId } from "@/services/api/commandCentre";
import {
  analyzeCameraRtspFrame,
  fetchCameras,
  fetchCleanupRecords,
  fetchRecentAnalyses,
  fetchVisionStatus,
  probeCameraStream,
  registerCamera,
  updateCameraConfig,
  uploadCleanupRecord,
  uploadImageForDetection,
  type CameraView,
  type CleanupRecordView,
  type DetectionAnalysisResponse,
  type VisionSystemStatus,
} from "@/services/api/vision";

export function useVisionSystem(city: CityId) {
  const [status, setStatus] = useState<VisionSystemStatus | null>(null);
  const [cameras, setCameras] = useState<CameraView[]>([]);
  const [analyses, setAnalyses] = useState<DetectionAnalysisResponse[]>([]);
  const [cleanupRecords, setCleanupRecords] = useState<CleanupRecordView[]>([]);
  const [latestAnalysis, setLatestAnalysis] =
    useState<DetectionAnalysisResponse | null>(null);
  const [backendAvailable, setBackendAvailable] = useState<boolean>(true);
  const [loading, setLoading] = useState<boolean>(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [visionStatus, camList, recentList, cleanupList] = await Promise.all([
        fetchVisionStatus(),
        fetchCameras(city),
        fetchRecentAnalyses(10),
        fetchCleanupRecords(city),
      ]);
      setStatus(visionStatus);
      setCameras(camList);
      setAnalyses(recentList);
      setCleanupRecords(cleanupList);
      setBackendAvailable(true);
    } catch {
      setBackendAvailable(false);
    } finally {
      setLoading(false);
    }
  }, [city]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const runImageDetection = useCallback(
    async (
      file: File,
      options: { cameraId?: string; boomId?: string; useBytetrack?: boolean },
    ) => {
      const result = await uploadImageForDetection(file, options);
      setLatestAnalysis(result);
      await refresh();
      return result;
    },
    [refresh],
  );

  const saveCameraRtsp = useCallback(
    async (cameraId: string, rtspUrl: string) => {
      const updated = await updateCameraConfig(cameraId, { rtsp_url: rtspUrl });
      await refresh();
      return updated;
    },
    [refresh],
  );

  const addCamera = useCallback(
    async (payload: {
      id: string;
      label: string;
      sector: string;
      city: CityId;
      boom_id?: string;
      rtsp_url?: string;
    }) => {
      const created = await registerCamera(payload);
      await refresh();
      return created;
    },
    [refresh],
  );

  const probeCamera = useCallback(
    async (cameraId: string) => {
      const res = await probeCameraStream(cameraId);
      await refresh();
      return res;
    },
    [refresh],
  );

  const analyzeCameraFrame = useCallback(
    async (cameraId: string) => {
      const res = await analyzeCameraRtspFrame(cameraId, true);
      setLatestAnalysis(res);
      await refresh();
      return res;
    },
    [refresh],
  );

  const addCleanupRecord = useCallback(
    async (params: {
      boomId: string;
      notes: string;
      beforeImage: File;
      afterImage: File;
    }) => {
      const created = await uploadCleanupRecord({
        ...params,
        city,
      });
      await refresh();
      return created;
    },
    [city, refresh],
  );

  return {
    status,
    cameras,
    analyses,
    cleanupRecords,
    latestAnalysis,
    backendAvailable,
    loading,
    refresh,
    runImageDetection,
    saveCameraRtsp,
    addCamera,
    probeCamera,
    analyzeCameraFrame,
    addCleanupRecord,
  };
}
