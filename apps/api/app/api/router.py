"""Versioned API router aggregating platform and future module endpoints."""

from fastapi import APIRouter

from app.api.routes.alerts import router as alerts_router
from app.api.routes.command_centre import router as command_centre_router
from app.api.routes.demo import router as demo_router
from app.api.routes.environment import router as environment_router
from app.api.routes.epr import router as epr_router
from app.api.routes.field import router as field_router
from app.api.routes.gis import router as gis_router
from app.api.routes.health import router as health_router
from app.api.routes.vision import router as vision_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(command_centre_router)
api_router.include_router(demo_router)
api_router.include_router(vision_router)
api_router.include_router(environment_router)
api_router.include_router(gis_router)
api_router.include_router(field_router)
api_router.include_router(alerts_router)
api_router.include_router(epr_router)
