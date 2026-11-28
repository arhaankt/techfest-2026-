"""FastAPI routes for Stage 7 Telegram Alerts & Municipal Response Management."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.alerts.schemas import (
    AlertAcknowledgePayload,
    AlertHistoryView,
    AlertListResponse,
    AlertResolvePayload,
    AlertSeverity,
    AlertStatus,
    AlertView,
    TelegramStatusResponse,
    TelegramTestResponse,
)
from app.modules.alerts.service import (
    acknowledge_alert,
    get_alert_detail,
    get_alert_history,
    list_alerts,
    resolve_alert,
    send_explicit_telegram_test,
)
from app.modules.alerts.telegram_client import verify_telegram_connection

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get(
    "/telegram/status",
    response_model=TelegramStatusResponse,
    summary="Verify Telegram Bot API connection via getMe",
)
def read_telegram_status(
    settings: Settings = Depends(get_settings),
) -> TelegramStatusResponse:
    return verify_telegram_connection(settings)


@router.post(
    "/telegram/test",
    response_model=TelegramTestResponse,
    summary="Send an explicit user-triggered Telegram test message",
)
def trigger_telegram_test(
    settings: Settings = Depends(get_settings),
) -> TelegramTestResponse:
    return send_explicit_telegram_test(settings)


@router.get(
    "",
    response_model=AlertListResponse,
    summary="List and filter municipal alerts",
)
def read_alerts(
    city: str | None = Query(default=None),
    severity: AlertSeverity | None = Query(default=None),
    alert_status: AlertStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> AlertListResponse:
    return list_alerts(
        db=db,
        city=city,
        severity=severity,
        status=alert_status,
        limit=limit,
    )


@router.get(
    "/{alert_id}",
    response_model=AlertView,
    summary="Get alert details and audit history",
)
def read_alert_detail(
    alert_id: str,
    db: Session = Depends(get_db),
) -> AlertView:
    item = get_alert_detail(db, alert_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return item


@router.get(
    "/{alert_id}/history",
    response_model=list[AlertHistoryView],
    summary="Get chronological audit history for an alert",
)
def read_alert_history(
    alert_id: str,
    db: Session = Depends(get_db),
) -> list[AlertHistoryView]:
    hist = get_alert_history(db, alert_id)
    if hist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return hist


@router.post(
    "/{alert_id}/acknowledge",
    response_model=AlertView,
    summary="Acknowledge a municipal alert",
)
def post_acknowledge_alert(
    alert_id: str,
    payload: AlertAcknowledgePayload,
    db: Session = Depends(get_db),
) -> AlertView:
    try:
        updated = acknowledge_alert(db, alert_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return updated


@router.post(
    "/{alert_id}/resolve",
    response_model=AlertView,
    summary="Resolve a municipal alert with resolution notes",
)
def post_resolve_alert(
    alert_id: str,
    payload: AlertResolvePayload,
    db: Session = Depends(get_db),
) -> AlertView:
    updated = resolve_alert(db, alert_id, payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return updated
