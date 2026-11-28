"use client";

import { useEffect, useState, type FormEvent } from "react";
import type {
  AlertListResponse,
  AlertSeverity,
  AlertStatus,
  AlertView,
  TelegramStatusResponse,
  TelegramTestResponse,
} from "@/services/api/alerts";
import { BellIcon, RefreshIcon, SignalIcon } from "@/components/ui/Icons";

interface AlertCentreSectionProps {
  cityFilter: string;
  onCityFilterChange: (city: string) => void;
  severityFilter: AlertSeverity | "";
  onSeverityFilterChange: (sev: AlertSeverity | "") => void;
  statusFilter: AlertStatus | "";
  onStatusFilterChange: (st: AlertStatus | "") => void;
  telegramStatus: TelegramStatusResponse | null;
  testResult: TelegramTestResponse | null;
  testingTelegram: boolean;
  alertList: AlertListResponse | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onTestTelegram: () => Promise<TelegramTestResponse>;
  onAcknowledge: (
    alertId: string,
    payload: { acknowledged_by?: string; note?: string },
  ) => Promise<AlertView>;
  onResolve: (
    alertId: string,
    payload: { resolved_by?: string; resolution_notes: string },
  ) => Promise<AlertView>;
}

const SEVERITY_BADGE: Record<AlertSeverity, string> = {
  CRITICAL: "border-rose-400/45 bg-rose-950/60 text-rose-200",
  HIGH: "border-amber-400/45 bg-amber-950/55 text-amber-200",
  WARNING: "border-cyan-400/35 bg-cyan-950/45 text-cyan-200",
  INFO: "border-teal-400/35 bg-teal-950/45 text-teal-200",
};

const PROVENANCE_BADGE: Record<string, string> = {
  LIVE: "border-teal-400/40 bg-teal-500/15 text-teal-200",
  "AI ESTIMATE": "border-cyan-400/40 bg-cyan-500/15 text-cyan-200",
  SIMULATED: "border-amber-400/45 bg-amber-500/20 text-amber-200",
  UNAVAILABLE: "border-slate-700 bg-slate-900 text-slate-400",
};

const TELEGRAM_DELIVERY_BADGE: Record<string, { label: string; classes: string }> = {
  delivered: {
    label: "Telegram Delivered",
    classes: "border-teal-400/35 bg-teal-500/15 text-teal-200",
  },
  failed: {
    label: "Telegram Delivery Failed",
    classes: "border-rose-400/45 bg-rose-950/55 text-rose-200",
  },
  not_configured: {
    label: "Telegram Not Configured",
    classes: "border-slate-700 bg-slate-900 text-slate-400",
  },
  cooldown_skipped: {
    label: "Cooldown Skipped",
    classes: "border-cyan-400/30 bg-cyan-950/40 text-cyan-200",
  },
  rate_limited: {
    label: "Rate Limited",
    classes: "border-amber-400/35 bg-amber-950/40 text-amber-200",
  },
};

export function AlertCentreSection({
  cityFilter,
  onCityFilterChange,
  severityFilter,
  onSeverityFilterChange,
  statusFilter,
  onStatusFilterChange,
  telegramStatus,
  testResult,
  testingTelegram,
  alertList,
  loading,
  error,
  onRefresh,
  onTestTelegram,
  onAcknowledge,
  onResolve,
}: AlertCentreSectionProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [operatorName, setOperatorName] = useState<string>("");
  const [ackNote, setAckNote] = useState<string>("");
  const [resolutionNotes, setResolutionNotes] = useState<string>("");
  const [actionBusy, setActionBusy] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    if (alertList?.alerts.length) {
      setSelectedId((prev) =>
        alertList.alerts.some((a) => a.id === prev) ? prev : alertList.alerts[0].id,
      );
    } else {
      setSelectedId(null);
    }
  }, [alertList]);

  const selected: AlertView | null =
    alertList?.alerts.find((a) => a.id === selectedId) ?? null;

  const tgState = telegramStatus?.status ?? "NOT CONFIGURED";
  const tgBadgeClass =
    tgState === "CONNECTED"
      ? "border-teal-400/40 bg-teal-500/15 text-teal-200"
      : tgState === "ERROR"
        ? "border-rose-400/45 bg-rose-950/50 text-rose-200"
        : "border-slate-700 bg-slate-900 text-slate-300";

  const handleAcknowledge = async () => {
    if (!selected) return;
    setActionError(null);
    setActionBusy(true);
    try {
      await onAcknowledge(selected.id, {
        acknowledged_by: operatorName.trim() || undefined,
        note: ackNote.trim() || undefined,
      });
      setAckNote("");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Acknowledge failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleResolve = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    if (resolutionNotes.trim().length < 3) {
      setActionError("Enter resolution notes (minimum 3 characters) before resolving.");
      return;
    }
    setActionError(null);
    setActionBusy(true);
    try {
      await onResolve(selected.id, {
        resolved_by: operatorName.trim() || undefined,
        resolution_notes: resolutionNotes.trim(),
      });
      setResolutionNotes("");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Resolution failed.");
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Telegram Bot Integration Status & Test Control */}
      <section
        aria-label="Telegram Bot API integration status"
        className="rounded-2xl border border-cyan-400/25 bg-[#0F172A]/90 p-5 shadow-lg shadow-black/20"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <SignalIcon className="h-4 w-4 text-cyan-300" />
              <h1 className="text-base font-semibold uppercase tracking-[0.14em] text-slate-100">
                Alert Centre & Telegram Bot Integration
              </h1>
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${tgBadgeClass}`}
              >
                Telegram: {tgState}
              </span>
            </div>
            <p className="text-xs text-slate-300">
              {telegramStatus?.detail ?? "Checking Telegram Bot API getMe status..."}
            </p>
            {telegramStatus?.bot_username && (
              <p className="font-mono text-[11px] text-teal-300">
                Verified Bot: {telegramStatus.bot_username} (ID {telegramStatus.bot_id})
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-700 bg-[#0B1120] px-3 text-xs font-medium text-slate-200 hover:border-cyan-400/40"
            >
              <RefreshIcon className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>

            <button
              type="button"
              disabled={testingTelegram}
              onClick={() => void onTestTelegram()}
              className="inline-flex h-9 items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3.5 text-xs font-semibold text-cyan-100 transition hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <BellIcon className="h-3.5 w-3.5 text-cyan-300" />
              <span>{testingTelegram ? "Sending Test..." : "Send Test Telegram Alert"}</span>
            </button>
          </div>
        </div>

        {testResult && (
          <div
            role="status"
            className={`mt-3 rounded-xl border px-3.5 py-2.5 text-xs ${
              testResult.sent
                ? "border-teal-400/40 bg-teal-950/35 text-teal-100"
                : "border-amber-400/40 bg-amber-950/30 text-amber-100"
            }`}
          >
            <strong>{testResult.sent ? "Telegram Test Delivered:" : "Telegram Test Not Sent:"}</strong>{" "}
            {testResult.detail}
            {testResult.telegram_message_id ? ` (message_id=${testResult.telegram_message_id})` : ""}
          </div>
        )}
      </section>

      {error && (
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/30 p-4 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Summary Counts & Filters */}
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-4">
        <div className="flex flex-wrap gap-2 font-mono text-xs">
          <span className="rounded-lg border border-slate-800 bg-[#0B1120] px-3 py-1.5 text-slate-200">
            Total: {alertList?.total ?? 0}
          </span>
          <span className="rounded-lg border border-rose-400/30 bg-rose-950/35 px-3 py-1.5 text-rose-200">
            Open: {alertList?.open_count ?? 0}
          </span>
          <span className="rounded-lg border border-cyan-400/30 bg-cyan-950/35 px-3 py-1.5 text-cyan-200">
            Acknowledged: {alertList?.acknowledged_count ?? 0}
          </span>
          <span className="rounded-lg border border-teal-400/30 bg-teal-950/35 px-3 py-1.5 text-teal-200">
            Resolved: {alertList?.resolved_count ?? 0}
          </span>
          {(alertList?.telegram_failed_count ?? 0) > 0 && (
            <span className="rounded-lg border border-amber-400/40 bg-amber-950/40 px-3 py-1.5 text-amber-200">
              TG Failed: {alertList?.telegram_failed_count}
            </span>
          )}
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          <select
            aria-label="Filter alerts by status"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value as AlertStatus | "")}
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Statuses</option>
            <option value="Open">Open</option>
            <option value="Acknowledged">Acknowledged</option>
            <option value="Resolved">Resolved</option>
          </select>

          <select
            aria-label="Filter alerts by severity"
            value={severityFilter}
            onChange={(e) => onSeverityFilterChange(e.target.value as AlertSeverity | "")}
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="WARNING">WARNING</option>
            <option value="INFO">INFO</option>
          </select>

          <select
            aria-label="Filter alerts by city"
            value={cityFilter}
            onChange={(e) => onCityFilterChange(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#0B1120] px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Cities</option>
            <option value="mumbai">Mumbai</option>
            <option value="jaipur">Jaipur</option>
          </select>
        </div>
      </section>

      {/* Alert Cards + Municipal Response Detail View */}
      <div className="grid gap-6 xl:grid-cols-[0.95fr_1.25fr]">
        {/* Chronological Alert Cards */}
        <section className="space-y-2.5 rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-4">
          <h2 className="text-xs font-semibold uppercase tracking-[0.15em] text-slate-300">
            Municipal Alerts (Chronological)
          </h2>

          {!alertList || alertList.alerts.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-10 text-center text-xs text-slate-400">
              No persisted alerts match the current filters. Alerts are generated automatically by real risk, boom fill, field AI, routing, or camera disconnect events.
            </div>
          ) : (
            alertList.alerts.map((alert) => {
              const isSelected = selected?.id === alert.id;
              const tgInfo =
                TELEGRAM_DELIVERY_BADGE[alert.telegram_delivery_status] ??
                TELEGRAM_DELIVERY_BADGE.not_configured;

              return (
                <button
                  key={alert.id}
                  type="button"
                  onClick={() => setSelectedId(alert.id)}
                  className={`w-full space-y-2 rounded-xl border p-3.5 text-left transition ${
                    isSelected
                      ? "border-cyan-400/55 bg-cyan-500/10"
                      : "border-slate-800 bg-[#0B1120]/85 hover:border-slate-700"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          SEVERITY_BADGE[alert.severity]
                        }`}
                      >
                        {alert.severity}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          PROVENANCE_BADGE[alert.data_provenance] ?? PROVENANCE_BADGE.UNAVAILABLE
                        }`}
                      >
                        {alert.data_provenance}
                      </span>
                    </div>
                    <span className="font-mono text-[10px] text-slate-400">
                      {new Date(alert.event_timestamp).toLocaleString()}
                    </span>
                  </div>

                  <p className="text-xs font-semibold text-slate-100">{alert.title}</p>
                  <p className="font-mono text-[11px] text-cyan-300">
                    {alert.city.toUpperCase()}
                    {alert.asset_id ? ` · ${alert.asset_id}` : ""} ·{" "}
                    {alert.measured_or_estimated_value}
                  </p>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[10px]">
                    <span className="font-mono text-slate-300">Status: {alert.status}</span>
                    <span className={`rounded-full border px-2 py-0.5 font-mono ${tgInfo.classes}`}>
                      {tgInfo.label}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </section>

        {/* Selected Alert Detail & Municipal Response Controls */}
        <section className="rounded-2xl border border-slate-800/90 bg-[#0F172A]/85 p-5">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-[0.15em] text-slate-300">
            Alert Detail & Municipal Response
          </h2>

          {!selected ? (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120]/70 px-4 py-12 text-center text-xs text-slate-400">
              Select an alert to view details, Telegram delivery audit, and acknowledge/resolve controls.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-cyan-300">
                    {selected.id} · {selected.event_type}
                  </span>
                  <span className="font-mono text-slate-400">Status: {selected.status}</span>
                </div>
                <h3 className="text-sm font-semibold text-slate-100">{selected.title}</h3>
                <p className="leading-relaxed text-slate-300">{selected.explanation}</p>
                <div className="grid gap-2 pt-1 sm:grid-cols-2">
                  <div>
                    <p className="text-[10px] uppercase text-slate-500">Reading / Estimate</p>
                    <p className="font-mono text-slate-100">{selected.measured_or_estimated_value}</p>
                  </div>
                  <div>
                    <p className="text-[10px] uppercase text-slate-500">Provenance & Source</p>
                    <p className="font-mono text-teal-300">
                      {selected.data_provenance} · {selected.source}
                    </p>
                  </div>
                </div>
                <div className="rounded-lg border border-cyan-400/20 bg-cyan-950/20 px-3 py-2 text-[11px] text-cyan-100">
                  <strong>Recommended Action:</strong> {selected.recommended_action}
                </div>
              </div>

              {/* Telegram Delivery Audit */}
              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 text-xs">
                <p className="font-semibold text-slate-200">Telegram Delivery Status</p>
                <p className="mt-1 font-mono text-[11px] text-slate-300">
                  State: {selected.telegram_delivery_status}
                  {selected.telegram_message_id
                    ? ` · message_id=${selected.telegram_message_id}`
                    : ""}
                  {selected.telegram_sent_at
                    ? ` · ${new Date(selected.telegram_sent_at).toLocaleString()}`
                    : ""}
                </p>
                {selected.telegram_error && (
                  <p className="mt-1 text-[11px] text-amber-200">{selected.telegram_error}</p>
                )}
              </div>

              {/* Acknowledge & Resolve Forms */}
              {selected.status !== "Resolved" && (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120] p-4 text-xs">
                  <input
                    type="text"
                    value={operatorName}
                    onChange={(e) => setOperatorName(e.target.value)}
                    placeholder="Responder identity (optional — left blank if not provided)"
                    className="w-full rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100 placeholder:text-slate-500"
                  />

                  {selected.status === "Open" && (
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={ackNote}
                        onChange={(e) => setAckNote(e.target.value)}
                        placeholder="Acknowledgement note (optional)"
                        className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100"
                      />
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handleAcknowledge()}
                        className="shrink-0 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3.5 py-2 font-semibold text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-50"
                      >
                        Acknowledge
                      </button>
                    </div>
                  )}

                  <form onSubmit={handleResolve} className="flex gap-2">
                    <input
                      type="text"
                      value={resolutionNotes}
                      onChange={(e) => setResolutionNotes(e.target.value)}
                      placeholder="Resolution notes (required to resolve)"
                      className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-[#0F172A] px-3 py-2 text-slate-100"
                    />
                    <button
                      type="submit"
                      disabled={actionBusy}
                      className="shrink-0 rounded-lg border border-teal-400/40 bg-teal-500/15 px-3.5 py-2 font-semibold text-teal-100 hover:bg-teal-500/25 disabled:opacity-50"
                    >
                      Resolve
                    </button>
                  </form>

                  {actionError && <p className="text-rose-300">{actionError}</p>}
                </div>
              )}

              {/* Response Metadata + Event History */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-3.5 text-xs">
                <p className="font-semibold text-slate-200">Response & Event History</p>
                {selected.acknowledged_at && (
                  <p className="font-mono text-[11px] text-cyan-300">
                    Acknowledged: {new Date(selected.acknowledged_at).toLocaleString()}
                    {selected.acknowledged_by ? ` by ${selected.acknowledged_by}` : " (identity not specified)"}
                  </p>
                )}
                {selected.resolved_at && (
                  <p className="font-mono text-[11px] text-teal-300">
                    Resolved: {new Date(selected.resolved_at).toLocaleString()} — {selected.resolution_notes}
                  </p>
                )}
                <div className="space-y-1.5 pt-1">
                  {selected.history.map((h) => (
                    <div
                      key={h.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-[#0F172A] px-2.5 py-1.5 text-[11px]"
                    >
                      <span className="text-slate-200">
                        <strong className="font-mono text-cyan-300">{h.action}</strong>
                        {h.actor ? ` (${h.actor})` : ""}: {h.note}
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">
                        {new Date(h.created_at).toLocaleTimeString()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
