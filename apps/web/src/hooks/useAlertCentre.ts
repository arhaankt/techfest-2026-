"use client";

import { useCallback, useEffect, useState } from "react";
import {
  acknowledgeAlert,
  fetchAlerts,
  fetchTelegramStatus,
  resolveAlert,
  sendTestTelegramMessage,
  type AlertListResponse,
  type AlertSeverity,
  type AlertStatus,
  type TelegramStatusResponse,
  type TelegramTestResponse,
} from "@/services/api/alerts";

export function useAlertCentre() {
  const [cityFilter, setCityFilter] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<AlertSeverity | "">("");
  const [statusFilter, setStatusFilter] = useState<AlertStatus | "">("");

  const [telegramStatus, setTelegramStatus] = useState<TelegramStatusResponse | null>(null);
  const [testResult, setTestResult] = useState<TelegramTestResponse | null>(null);
  const [testingTelegram, setTestingTelegram] = useState<boolean>(false);

  const [alertList, setAlertList] = useState<AlertListResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tg, list] = await Promise.all([
        fetchTelegramStatus(),
        fetchAlerts({
          city: cityFilter || undefined,
          severity: severityFilter || undefined,
          status: statusFilter || undefined,
          limit: 60,
        }),
      ]);
      setTelegramStatus(tg);
      setAlertList(list);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load Alert Centre from FastAPI.",
      );
    } finally {
      setLoading(false);
    }
  }, [cityFilter, severityFilter, statusFilter]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const runTelegramTest = useCallback(async () => {
    setTestingTelegram(true);
    try {
      const res = await sendTestTelegramMessage();
      setTestResult(res);
      const tg = await fetchTelegramStatus();
      setTelegramStatus(tg);
      return res;
    } finally {
      setTestingTelegram(false);
    }
  }, []);

  const acknowledge = useCallback(
    async (alertId: string, payload: { acknowledged_by?: string; note?: string }) => {
      const updated = await acknowledgeAlert(alertId, payload);
      await refresh();
      return updated;
    },
    [refresh],
  );

  const resolve = useCallback(
    async (alertId: string, payload: { resolved_by?: string; resolution_notes: string }) => {
      const updated = await resolveAlert(alertId, payload);
      await refresh();
      return updated;
    },
    [refresh],
  );

  return {
    cityFilter,
    setCityFilter,
    severityFilter,
    setSeverityFilter,
    statusFilter,
    setStatusFilter,
    telegramStatus,
    testResult,
    testingTelegram,
    alertList,
    loading,
    error,
    refresh,
    runTelegramTest,
    acknowledge,
    resolve,
  };
}
