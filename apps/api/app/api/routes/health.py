"""Health and readiness endpoints for TideLoop OS 2.0."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings
from app.core.database import check_database_health, engine as default_engine

router = APIRouter(tags=["health"])


class DatabaseHealth(BaseModel):
    """Database connectivity status without credential exposure."""

    backend: Literal["sqlite", "postgresql", "other"]
    status: str


class HealthResponse(BaseModel):
    """Structured health payload consumed by Command Centre and Field PWA."""

    status: Literal["ok", "degraded"]
    service: str
    organization: str
    version: str
    environment: str
    database: DatabaseHealth
    timestamp: str


def _get_engine(request: Request) -> Engine:
    return getattr(request.app.state, "db_engine", default_engine)


@router.get("/health", response_model=HealthResponse, summary="Service and database health check")
def get_health(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> HealthResponse | JSONResponse:
    """Return service metadata and live database connectivity status."""
    db_ok, db_status = check_database_health(_get_engine(request))
    payload = HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        organization=settings.organization,
        version=settings.app_version,
        environment=settings.app_env,
        database=DatabaseHealth(
            backend=settings.database_backend,
            status=db_status,
        ),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload
