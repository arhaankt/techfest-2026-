"""Pydantic schemas for Stage 7 Telegram Alerts & Municipal Response Management."""

from typing import Literal

from pydantic import BaseModel, Field

TelegramConnectionState = Literal["CONNECTED", "NOT CONFIGURED", "ERROR"]
AlertSeverity = Literal["INFO", "WARNING", "HIGH", "CRITICAL"]
AlertStatus = Literal["Open", "Acknowledged", "Resolved"]
AlertProvenance = Literal["LIVE", "AI ESTIMATE", "SIMULATED", "UNAVAILABLE"]
TelegramDeliveryStatus = Literal[
    "delivered",
    "failed",
    "not_configured",
    "cooldown_skipped",
    "rate_limited",
]


class TelegramStatusResponse(BaseModel):
    """Sanitized Telegram Bot API connection status (no token or raw chat ID exposed)."""

    status: TelegramConnectionState
    token_configured: bool
    chat_id_configured: bool
    bot_username: str | None = None
    bot_id: int | None = None
    checked_at: str
    detail: str


class TelegramTestResponse(BaseModel):
    """Result of an explicit user-triggered Telegram test message."""

    sent: bool
    connection_status: TelegramConnectionState
    delivery_status: TelegramDeliveryStatus
    telegram_message_id: int | None = None
    detail: str
    sent_at: str


class AlertHistoryView(BaseModel):
    """Single chronological event in an alert's lifecycle."""

    id: str
    alert_id: str
    action: str
    actor: str | None = None
    note: str
    created_at: str


class AlertView(BaseModel):
    """Municipal alert record returned to the Command Centre Alert Centre."""

    id: str
    dedup_key: str
    event_type: str
    severity: AlertSeverity
    city: str
    asset_id: str | None = None
    title: str
    measured_or_estimated_value: str
    data_provenance: AlertProvenance
    source: str
    explanation: str
    recommended_action: str
    status: AlertStatus
    acknowledged_by: str | None = None
    acknowledged_at: str | None = None
    resolved_at: str | None = None
    resolution_notes: str | None = None
    telegram_delivery_status: str
    telegram_message_id: int | None = None
    telegram_error: str | None = None
    telegram_sent_at: str | None = None
    event_timestamp: str
    created_at: str
    updated_at: str
    history: list[AlertHistoryView] = []


class AlertListResponse(BaseModel):
    """Filtered alerts plus lifecycle counts."""

    total: int
    open_count: int
    acknowledged_count: int
    resolved_count: int
    telegram_failed_count: int
    alerts: list[AlertView]


class AlertAcknowledgePayload(BaseModel):
    """Acknowledge an open alert (actor identity optional; never fabricated)."""

    acknowledged_by: str | None = Field(default=None, max_length=120)
    note: str = Field(default="", max_length=500)


class AlertResolvePayload(BaseModel):
    """Resolve an alert with mandatory municipal resolution notes."""

    resolved_by: str | None = Field(default=None, max_length=120)
    resolution_notes: str = Field(min_length=3, max_length=1000)
