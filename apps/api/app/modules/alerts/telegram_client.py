"""Real Telegram Bot API integration with credential protection, retries, and rate limiting."""

from __future__ import annotations

import html
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from app.core.config import Settings
from app.modules.alerts.schemas import (
    TelegramDeliveryStatus,
    TelegramStatusResponse,
)

# Sliding window of outgoing Telegram timestamps (epoch seconds) for rate limiting
_OUTGOING_TIMESTAMPS: deque[float] = deque()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_telegram_error(text: str, token: str, chat_id: str) -> str:
    cleaned = text
    if token:
        cleaned = cleaned.replace(token, "[REDACTED_TOKEN]")
    if chat_id:
        cleaned = cleaned.replace(chat_id, "[REDACTED_CHAT_ID]")
    return cleaned[:350]


def reset_telegram_rate_limiter() -> None:
    """Clear sliding rate limit window (used by test isolation)."""
    _OUTGOING_TIMESTAMPS.clear()


@dataclass
class TelegramDispatchResult:
    """Outcome of attempting to deliver a message via Telegram Bot API."""

    sent: bool
    delivery_status: TelegramDeliveryStatus
    telegram_message_id: int | None
    detail: str
    sent_at: str


def verify_telegram_connection(settings: Settings) -> TelegramStatusResponse:
    """Verify bot credentials via Telegram's official getMe endpoint."""
    token = settings.telegram_bot_token.strip()
    chat_id = settings.telegram_chat_id.strip()
    now_iso = _utc_now_iso()

    token_present = bool(token)
    chat_present = bool(chat_id)

    if not token_present:
        return TelegramStatusResponse(
            status="NOT CONFIGURED",
            token_configured=False,
            chat_id_configured=chat_present,
            checked_at=now_iso,
            detail="TELEGRAM_BOT_TOKEN is not configured in apps/api/.env.",
        )

    base = settings.telegram_api_base_url.rstrip("/")
    url = f"{base}/bot{token}/getMe"

    try:
        with httpx.Client(timeout=float(settings.telegram_timeout_seconds)) as client:
            response = client.get(url)
        payload = response.json() if response.content else {}
    except (httpx.HTTPError, ValueError) as exc:
        return TelegramStatusResponse(
            status="ERROR",
            token_configured=True,
            chat_id_configured=chat_present,
            checked_at=now_iso,
            detail=f"Telegram getMe request failed: {_sanitize_telegram_error(str(exc), token, chat_id)}",
        )

    if response.status_code != 200 or not payload.get("ok"):
        desc = payload.get("description") or f"HTTP {response.status_code}"
        return TelegramStatusResponse(
            status="ERROR",
            token_configured=True,
            chat_id_configured=chat_present,
            checked_at=now_iso,
            detail=f"Telegram getMe rejected credentials: {_sanitize_telegram_error(str(desc), token, chat_id)}",
        )

    bot_info = payload.get("result") or {}
    username = bot_info.get("username")
    bot_id = bot_info.get("id")

    if not chat_present:
        return TelegramStatusResponse(
            status="NOT CONFIGURED",
            token_configured=True,
            chat_id_configured=False,
            bot_username=f"@{username}" if username else None,
            bot_id=int(bot_id) if bot_id is not None else None,
            checked_at=now_iso,
            detail="Bot token verified via getMe, but TELEGRAM_CHAT_ID is not configured in apps/api/.env.",
        )

    return TelegramStatusResponse(
        status="CONNECTED",
        token_configured=True,
        chat_id_configured=True,
        bot_username=f"@{username}" if username else None,
        bot_id=int(bot_id) if bot_id is not None else None,
        checked_at=now_iso,
        detail=f"Verified bot @{username} via Telegram getMe; target chat configured.",
    )


def format_alert_telegram_html(
    *,
    alert_id: str,
    severity: str,
    city: str,
    asset_id: str | None,
    title: str,
    value_str: str,
    provenance: str,
    source: str,
    explanation: str,
    recommended_action: str,
    timestamp: str,
) -> str:
    """Format a clean, readable HTML alert message for Telegram."""
    sev_tag = html.escape(severity)
    city_tag = html.escape(city.title())
    asset_line = f"\n<b>Asset:</b> {html.escape(asset_id)}" if asset_id else ""
    sim_banner = "\n<b>[SIMULATED EVENT]</b>" if provenance == "SIMULATED" else ""

    return (
        f"<b>SEA_CURE · TideLoop OS 2.0</b>{sim_banner}\n"
        f"<b>Severity:</b> {sev_tag} | <b>City:</b> {city_tag}{asset_line}\n"
        f"<b>Alert:</b> {html.escape(title)} (<code>{html.escape(alert_id)}</code>)\n"
        f"<b>Reading:</b> {html.escape(value_str)}\n"
        f"<b>Provenance:</b> {html.escape(provenance)} ({html.escape(source)})\n"
        f"<b>Details:</b> {html.escape(explanation)}\n"
        f"<b>Action:</b> {html.escape(recommended_action)}\n"
        f"<b>Time:</b> <code>{html.escape(timestamp)}</code>"
    )


def send_telegram_message(
    text: str,
    settings: Settings,
    *,
    max_retries: int = 2,
) -> TelegramDispatchResult:
    """Send a Telegram message via sendMessage with rate limiting and retry handling."""
    token = settings.telegram_bot_token.strip()
    chat_id = settings.telegram_chat_id.strip()
    now_iso = _utc_now_iso()

    if not token or not chat_id:
        return TelegramDispatchResult(
            sent=False,
            delivery_status="not_configured",
            telegram_message_id=None,
            detail="TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not configured.",
            sent_at=now_iso,
        )

    # Sliding-window rate limit check (per minute)
    now_mono = time.monotonic()
    while _OUTGOING_TIMESTAMPS and (now_mono - _OUTGOING_TIMESTAMPS[0]) > 60.0:
        _OUTGOING_TIMESTAMPS.popleft()
    if len(_OUTGOING_TIMESTAMPS) >= max(1, settings.alert_rate_limit_max_per_minute):
        return TelegramDispatchResult(
            sent=False,
            delivery_status="rate_limited",
            telegram_message_id=None,
            detail="Outgoing Telegram rate limit reached; message suppressed to protect quota.",
            sent_at=now_iso,
        )

    base = settings.telegram_api_base_url.rstrip("/")
    url = f"{base}/bot{token}/sendMessage"
    body = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    last_err = "Unknown Telegram error"
    for attempt in range(max_retries + 1):
        try:
            with httpx.Client(timeout=float(settings.telegram_timeout_seconds)) as client:
                response = client.post(url, json=body)
            payload = response.json() if response.content else {}

            if response.status_code == 200 and payload.get("ok"):
                _OUTGOING_TIMESTAMPS.append(time.monotonic())
                msg_id = (payload.get("result") or {}).get("message_id")
                return TelegramDispatchResult(
                    sent=True,
                    delivery_status="delivered",
                    telegram_message_id=int(msg_id) if msg_id is not None else None,
                    detail="Telegram Bot API confirmed message delivery.",
                    sent_at=_utc_now_iso(),
                )

            desc = payload.get("description") or f"HTTP {response.status_code}"
            last_err = _sanitize_telegram_error(str(desc), token, chat_id)
            if response.status_code == 429 and attempt < max_retries:
                retry_after = float(((payload.get("parameters") or {}).get("retry_after")) or 1)
                time.sleep(min(retry_after, 2.0))
                continue
            if response.status_code >= 500 and attempt < max_retries:
                time.sleep(0.5)
                continue
            break
        except (httpx.HTTPError, ValueError) as exc:
            last_err = _sanitize_telegram_error(str(exc), token, chat_id)
            if attempt < max_retries:
                time.sleep(0.5)
                continue
            break

    return TelegramDispatchResult(
        sent=False,
        delivery_status="failed",
        telegram_message_id=None,
        detail=f"Telegram delivery failed: {last_err}",
        sent_at=_utc_now_iso(),
    )
