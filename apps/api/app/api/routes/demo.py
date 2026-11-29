"""FastAPI routes for Stage 11 Techfest Demonstration Mode & System Readiness."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.demo.schemas import DemoSampleVideoResult, TechfestReadinessResponse
from app.modules.demo.service import (
    build_techfest_readiness,
    generate_and_analyze_sample_video,
)

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get(
    "/readiness",
    response_model=TechfestReadinessResponse,
    summary="Inspect honest module readiness, model status, DB counts, and deployment checklist",
)
def read_techfest_readiness(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TechfestReadinessResponse:
    return build_techfest_readiness(
        db=db,
        settings=settings,
        stream_manager=getattr(request.app.state, "stream_manager", None),
        mobile_manager=getattr(request.app.state, "mobile_manager", None),
    )


@router.post(
    "/run-sample-video",
    response_model=DemoSampleVideoResult,
    summary="Generate a labelled sample MP4 clip and process it through Recorded Video Analysis",
)
async def run_demo_sample_video(
    city: Literal["mumbai", "jaipur"] = Query(default="mumbai"),
    boom_id: str = Query(default="M01"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoSampleVideoResult:
    try:
        return await asyncio.to_thread(
            generate_and_analyze_sample_video,
            db=db,
            settings=settings,
            city=city,
            boom_id=boom_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sample video demo run failed: {exc}",
        ) from exc
