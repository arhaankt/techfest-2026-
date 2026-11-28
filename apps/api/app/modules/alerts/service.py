"""Municipal alert lifecycle, deduplication, cooldown, and Telegram dispatch orchestration."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.models import AlertHistoryRecord, AlertRecord
from app.modules.alerts.schemas import (
    AlertAcknowledgePayload,
    AlertHistoryView,
    AlertListResponse,
    AlertProvenance,
    AlertResolvePayload,
    AlertSeverity,
    AlertStatus,
    AlertView,
    TelegramStatusResponse,
    TelegramTestResponse,
)
from app.modules.alerts.telegram_client import (
    format_alert_telegram_html,
    send_telegram_message,
    verify_telegram_connection,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso(ts: str) -> datetime:
    parsed = datetime.fromisoformat(ts)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _record_history(
    db: Session,
    alert_id: str,
    action: str,
    note: str,
    actor: str | None = None,
) -> None:
    db.add(
        AlertHistoryRecord(
            id=f"AH-{uuid.uuid4().hex[:8].upper()}",
            alert_id=alert_id,
            action=action,
            actor=actor.strip() if (actor and actor.strip()) else None,
            note=note,
            created_at=_utc_now_iso(),
        )
    )


def _to_alert_view(
    record: AlertRecord,
    history_rows: list[AlertHistoryRecord] | None = None,
) -> AlertView:
    return AlertView(
        id=record.id,
        dedup_key=record.dedup_key,
        event_type=record.event_type,
        severity=record.severity,  # type: ignore[arg-type]
        city=record.city,
        asset_id=record.asset_id,
        title=record.title,
        measured_or_estimated_value=record.measured_or_estimated_value,
        data_provenance=record.data_provenance,  # type: ignore[arg-type]
        source=record.source,
        explanation=record.explanation,
        recommended_action=record.recommended_action,
        status=record.status,  # type: ignore[arg-type]
        acknowledged_by=record.acknowledged_by,
        acknowledged_at=record.acknowledged_at,
        resolved_at=record.resolved_at,
        resolution_notes=record.resolution_notes,
        telegram_delivery_status=record.telegram_delivery_status,
        telegram_message_id=record.telegram_message_id,
        telegram_error=record.telegram_error,
        telegram_sent_at=record.telegram_sent_at,
        event_timestamp=record.event_timestamp,
        created_at=record.created_at,
        updated_at=record.updated_at,
        history=[
            AlertHistoryView(
                id=h.id,
                alert_id=h.alert_id,
                action=h.action,
                actor=h.actor,
                note=h.note,
                created_at=h.created_at,
            )
            for h in (history_rows or [])
        ],
    )


def process_alert_candidate(
    db: Session,
    settings: Settings,
    *,
    dedup_key: str,
    event_type: str,
    severity: AlertSeverity,
    city: str,
    asset_id: str | None,
    title: str,
    measured_or_estimated_value: str,
    data_provenance: AlertProvenance,
    source: str,
    explanation: str,
    recommended_action: str,
    event_timestamp: str | None = None,
) -> AlertView | None:
    """Create a municipal alert with cooldown/deduplication and optional Telegram delivery."""
    if data_provenance == "UNAVAILABLE":
        return None

    now_dt = _utc_now()
    now_iso = now_dt.isoformat()
    ev_ts = event_timestamp or now_iso

    # Deduplicate unchanged active condition within cooldown window
    existing = db.scalar(
        select(AlertRecord)
        .where(AlertRecord.dedup_key == dedup_key)
        .order_by(AlertRecord.created_at.desc())
        .limit(1)
    )

    if existing is not None:
        age_seconds = (now_dt - _parse_iso(existing.created_at)).total_seconds()
        unchanged_value = (
            existing.measured_or_estimated_value == measured_or_estimated_value
            and existing.severity == severity
        )
        if existing.status in {"Open", "Acknowledged"} and unchanged_value:
            return get_alert_detail(db, existing.id)
        if age_seconds < max(0, settings.alert_telegram_cooldown_seconds) and unchanged_value:
            return get_alert_detail(db, existing.id)

    alert_id = f"ALT-{uuid.uuid4().hex[:8].upper()}"

    # Check whether any recent alert with the same event_type+city+asset sent Telegram within cooldown
    cooldown_cutoff_s = max(0, settings.alert_telegram_cooldown_seconds)
    recent_telegram = db.scalar(
        select(AlertRecord)
        .where(
            AlertRecord.dedup_key == dedup_key,
            AlertRecord.telegram_delivery_status == "delivered",
        )
        .order_by(AlertRecord.created_at.desc())
        .limit(1)
    )
    within_telegram_cooldown = (
        recent_telegram is not None
        and recent_telegram.telegram_sent_at is not None
        and (now_dt - _parse_iso(recent_telegram.telegram_sent_at)).total_seconds()
        < cooldown_cutoff_s
    )

    if within_telegram_cooldown:
        delivery_status = "cooldown_skipped"
        tg_msg_id = None
        tg_err = f"Telegram delivery skipped (cooldown {cooldown_cutoff_s}s active for {dedup_key})."
        tg_sent_at = None
    else:
        formatted = format_alert_telegram_html(
            alert_id=alert_id,
            severity=severity,
            city=city,
            asset_id=asset_id,
            title=title,
            value_str=measured_or_estimated_value,
            provenance=data_provenance,
            source=source,
            explanation=explanation,
            recommended_action=recommended_action,
            timestamp=ev_ts,
        )
        dispatch = send_telegram_message(formatted, settings)
        delivery_status = dispatch.delivery_status
        tg_msg_id = dispatch.telegram_message_id
        tg_err = None if dispatch.sent else dispatch.detail
        tg_sent_at = dispatch.sent_at if dispatch.sent else None

    record = AlertRecord(
        id=alert_id,
        dedup_key=dedup_key,
        event_type=event_type,
        severity=severity,
        city=city.lower(),
        asset_id=asset_id,
        title=title,
        measured_or_estimated_value=measured_or_estimated_value,
        data_provenance=data_provenance,
        source=source,
        explanation=explanation,
        recommended_action=recommended_action,
        status="Open",
        acknowledged_by=None,
        acknowledged_at=None,
        resolved_at=None,
        resolution_notes=None,
        telegram_delivery_status=delivery_status,
        telegram_message_id=tg_msg_id,
        telegram_error=tg_err,
        telegram_sent_at=tg_sent_at,
        event_timestamp=ev_ts,
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(record)

    _record_history(
        db=db,
        alert_id=alert_id,
        action="created",
        actor=None,
        note=f"Alert generated ({severity}, {data_provenance}) from {source}.",
    )
    if delivery_status == "delivered":
        _record_history(
            db=db,
            alert_id=alert_id,
            action="telegram_delivered",
            actor=None,
            note=f"Telegram Bot API accepted alert (message_id={tg_msg_id}).",
        )
    elif delivery_status == "failed":
        _record_history(
            db=db,
            alert_id=alert_id,
            action="telegram_failed",
            actor=None,
            note=tg_err or "Telegram delivery failed.",
        )
    elif delivery_status == "cooldown_skipped":
        _record_history(
            db=db,
            alert_id=alert_id,
            action="telegram_skipped",
            actor=None,
            note=tg_err or "Telegram delivery skipped due to cooldown.",
        )

    db.commit()
    return get_alert_detail(db, alert_id)


def list_alerts(
    db: Session,
    *,
    city: str | None = None,
    severity: AlertSeverity | None = None,
    status: AlertStatus | None = None,
    limit: int = 50,
) -> AlertListResponse:
    """List alerts in reverse chronological order with optional filters."""
    all_stmt = select(AlertRecord).order_by(AlertRecord.created_at.desc())
    if city:
        all_stmt = all_stmt.where(AlertRecord.city == city.lower())
    all_rows = db.scalars(all_stmt).all()

    filtered = [
        r
        for r in all_rows
        if (severity is None or r.severity == severity)
        and (status is None or r.status == status)
    ][:limit]

    alert_ids = [r.id for r in filtered]
    history_by_alert: dict[str, list[AlertHistoryRecord]] = {aid: [] for aid in alert_ids}
    if alert_ids:
        hist_rows = db.scalars(
            select(AlertHistoryRecord)
            .where(AlertHistoryRecord.alert_id.in_(alert_ids))
            .order_by(AlertHistoryRecord.created_at.asc())
        ).all()
        for h in hist_rows:
            history_by_alert.setdefault(h.alert_id, []).append(h)

    return AlertListResponse(
        total=len(all_rows),
        open_count=sum(1 for r in all_rows if r.status == "Open"),
        acknowledged_count=sum(1 for r in all_rows if r.status == "Acknowledged"),
        resolved_count=sum(1 for r in all_rows if r.status == "Resolved"),
        telegram_failed_count=sum(
            1 for r in all_rows if r.telegram_delivery_status == "failed"
        ),
        alerts=[_to_alert_view(r, history_by_alert.get(r.id, [])) for r in filtered],
    )


def get_alert_detail(db: Session, alert_id: str) -> AlertView | None:
    record = db.get(AlertRecord, alert_id)
    if record is None:
        return None
    hist = db.scalars(
        select(AlertHistoryRecord)
        .where(AlertHistoryRecord.alert_id == alert_id)
        .order_by(AlertHistoryRecord.created_at.asc())
    ).all()
    return _to_alert_view(record, list(hist))


def get_alert_history(db: Session, alert_id: str) -> list[AlertHistoryView] | None:
    record = db.get(AlertRecord, alert_id)
    if record is None:
        return None
    hist = db.scalars(
        select(AlertHistoryRecord)
        .where(AlertHistoryRecord.alert_id == alert_id)
        .order_by(AlertHistoryRecord.created_at.asc())
    ).all()
    return [
        AlertHistoryView(
            id=h.id,
            alert_id=h.alert_id,
            action=h.action,
            actor=h.actor,
            note=h.note,
            created_at=h.created_at,
        )
        for h in hist
    ]


def acknowledge_alert(
    db: Session,
    alert_id: str,
    payload: AlertAcknowledgePayload,
) -> AlertView | None:
    record = db.get(AlertRecord, alert_id)
    if record is None:
        return None
    if record.status == "Resolved":
        raise ValueError("Resolved alerts cannot be reverted to Acknowledged.")

    now_iso = _utc_now_iso()
    actor = payload.acknowledged_by.strip() if (payload.acknowledged_by and payload.acknowledged_by.strip()) else None
    record.status = "Acknowledged"
    record.acknowledged_by = actor
    record.acknowledged_at = now_iso
    record.updated_at = now_iso

    note_text = payload.note.strip() if payload.note.strip() else "Alert acknowledged in Command Centre."
    _record_history(
        db=db,
        alert_id=alert_id,
        action="acknowledged",
        actor=actor,
        note=note_text,
    )
    db.commit()
    return get_alert_detail(db, alert_id)


def resolve_alert(
    db: Session,
    alert_id: str,
    payload: AlertResolvePayload,
) -> AlertView | None:
    record = db.get(AlertRecord, alert_id)
    if record is None:
        return None

    now_iso = _utc_now_iso()
    actor = payload.resolved_by.strip() if (payload.resolved_by and payload.resolved_by.strip()) else None
    notes = payload.resolution_notes.strip()

    record.status = "Resolved"
    if record.acknowledged_at is None:
        record.acknowledged_at = now_iso
        record.acknowledged_by = actor
    record.resolved_at = now_iso
    record.resolution_notes = notes
    record.updated_at = now_iso

    _record_history(
        db=db,
        alert_id=alert_id,
        action="resolved",
        actor=actor,
        note=f"Resolved: {notes}",
    )
    db.commit()
    return get_alert_detail(db, alert_id)


def send_explicit_telegram_test(settings: Settings) -> TelegramTestResponse:
    """Verify bot credentials and send an explicit user-triggered test notification."""
    status_info: TelegramStatusResponse = verify_telegram_connection(settings)
    now_iso = _utc_now_iso()

    if status_info.status != "CONNECTED":
        return TelegramTestResponse(
            sent=False,
            connection_status=status_info.status,
            delivery_status="not_configured" if status_info.status == "NOT CONFIGURED" else "failed",
            telegram_message_id=None,
            detail=status_info.detail,
            sent_at=now_iso,
        )

    test_text = (
        "<b>SEA_CURE · TideLoop OS 2.0</b>\n"
        "<b>Test Notification:</b> Explicit operator connection verification from Command Centre Alert Centre.\n"
        f"<b>Bot:</b> {status_info.bot_username or 'Verified'}\n"
        f"<b>Time:</b> <code>{now_iso}</code>"
    )
    dispatch = send_telegram_message(test_text, settings)
    return TelegramTestResponse(
        sent=dispatch.sent,
        connection_status="CONNECTED" if dispatch.sent else "ERROR",
        delivery_status=dispatch.delivery_status,
        telegram_message_id=dispatch.telegram_message_id,
        detail=dispatch.detail,
        sent_at=dispatch.sent_at,
    )
