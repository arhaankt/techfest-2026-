"use client";

import { useCallback, useEffect, useState } from "react";
import {
  addEprBatchWeight,
  correctEprBatch,
  createEprBatch,
  fetchEprBatchDetail,
  fetchEprOverview,
  registerEprFacility,
  updateEprBatchProcessing,
  verifyEprLedger,
  type EprBatchCorrectionPayload,
  type EprBatchCreatePayload,
  type EprBatchView,
  type EprFacilityCreatePayload,
  type EprFilterParams,
  type EprLedgerOverviewResponse,
  type EprLedgerVerificationResult,
  type EprProcessingUpdatePayload,
  type EprWeightCreatePayload,
} from "@/services/api/epr";

export function useEprLedger() {
  const [filters, setFilters] = useState<EprFilterParams>({
    search: "",
    city: "",
    date_prefix: "",
    material_category: "",
    processing_status: "",
    measurement_status: "",
  });
  const [overview, setOverview] = useState<EprLedgerOverviewResponse | null>(null);
  const [selectedBatch, setSelectedBatch] = useState<EprBatchView | null>(null);
  const [verification, setVerification] =
    useState<EprLedgerVerificationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const data = await fetchEprOverview(filters);
      setOverview(data);
      setVerification(data.stats.ledger_integrity);
      setError(null);
      setSelectedBatch((prev) => {
        if (prev) {
          const match = data.batches.find((b) => b.id === prev.id);
          if (match) return match;
        }
        return data.batches[0] ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load EPR Digital Ledger.");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectBatch = useCallback(async (batchId: string) => {
    setBusy(true);
    try {
      const detail = await fetchEprBatchDetail(batchId);
      setSelectedBatch(detail);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load batch detail.");
    } finally {
      setBusy(false);
    }
  }, []);

  const createBatch = useCallback(
    async (payload: EprBatchCreatePayload): Promise<EprBatchView | null> => {
      setBusy(true);
      try {
        const created = await createEprBatch(payload);
        setSelectedBatch(created);
        await refresh();
        return created;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to create waste batch.");
        return null;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  const recordWeight = useCallback(
    async (batchId: string, payload: EprWeightCreatePayload) => {
      setBusy(true);
      try {
        const updated = await addEprBatchWeight(batchId, payload);
        setSelectedBatch(updated);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to record weighbridge weight.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  const updateProcessing = useCallback(
    async (batchId: string, payload: EprProcessingUpdatePayload) => {
      setBusy(true);
      try {
        const updated = await updateEprBatchProcessing(batchId, payload);
        setSelectedBatch(updated);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to update processing stage.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  const appendCorrection = useCallback(
    async (batchId: string, payload: EprBatchCorrectionPayload) => {
      setBusy(true);
      try {
        const updated = await correctEprBatch(batchId, payload);
        setSelectedBatch(updated);
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to append correction.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  const runIntegrityVerification = useCallback(async () => {
    setBusy(true);
    try {
      const result = await verifyEprLedger();
      setVerification(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to verify SHA-256 chain.");
    } finally {
      setBusy(false);
    }
  }, []);

  const addFacility = useCallback(
    async (payload: EprFacilityCreatePayload): Promise<boolean> => {
      setBusy(true);
      try {
        await registerEprFacility(payload);
        await refresh();
        return true;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to register facility.");
        return false;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  return {
    filters,
    setFilters,
    overview,
    selectedBatch,
    verification,
    loading,
    busy,
    error,
    setError,
    refresh,
    selectBatch,
    createBatch,
    recordWeight,
    updateProcessing,
    appendCorrection,
    runIntegrityVerification,
    addFacility,
  };
}
