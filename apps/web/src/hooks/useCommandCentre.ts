"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchCommandCentreSnapshot,
  getLocalSimulatedSnapshot,
  type CityId,
  type CommandCentrePayload,
} from "@/services/api/commandCentre";

export function useCommandCentre(city: CityId, monsoon: boolean) {
  const [payload, setPayload] = useState<CommandCentrePayload>(() =>
    getLocalSimulatedSnapshot(city, monsoon),
  );
  const [source, setSource] = useState<"fastapi" | "local-fallback">("local-fallback");
  const [loading, setLoading] = useState<boolean>(true);

  const loadSnapshot = useCallback(async () => {
    setLoading(true);
    try {
      const remote = await fetchCommandCentreSnapshot(city, monsoon);
      setPayload(remote);
      setSource("fastapi");
    } catch {
      setPayload(getLocalSimulatedSnapshot(city, monsoon));
      setSource("local-fallback");
    } finally {
      setLoading(false);
    }
  }, [city, monsoon]);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  return { payload, source, loading, refresh: loadSnapshot };
}
