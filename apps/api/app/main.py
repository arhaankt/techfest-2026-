"""FastAPI application entrypoint for TideLoop OS 2.0 (SEA_CURE)."""

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Construct and configure the TideLoop OS 2.0 FastAPI application."""
    settings = custom_settings or get_settings()
    db_engine = build_engine(settings)
    Base.metadata.create_all(bind=db_engine)
    session_factory = sessionmaker(
        bind=db_engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.db_engine = db_engine
        Base.metadata.create_all(bind=db_engine)
        yield
        db_engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Integrated environmental intelligence API for SEA_CURE.",
        lifespan=lifespan,
    )

    application.state.db_engine = db_engine
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_db] = override_get_db

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Root health probe + versioned API routes
    application.include_router(health_router)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.get("/", tags=["meta"])
    def read_root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "organization": settings.organization,
            "version": settings.app_version,
            "health": f"{settings.api_v1_prefix}/health",
        }

    return application


app = create_app()
