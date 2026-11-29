"""FastAPI application entrypoint for TideLoop OS 2.0 (SEA_CURE)."""

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.modules.vision.mobile_stream import MobileCameraManager
from app.modules.vision.stream_manager import RtspStreamManager


def _ensure_additive_columns(db_engine: Engine) -> None:
    """Safely add additive columns to pre-existing SQLite/PostgreSQL tables without dropping data."""
    inspector = inspect(db_engine)
    if "vision_recorded_videos" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("vision_recorded_videos")}
    alter_stmts = [
        ("processing_duration_seconds", "ALTER TABLE vision_recorded_videos ADD COLUMN processing_duration_seconds FLOAT"),
        ("clip_role", "ALTER TABLE vision_recorded_videos ADD COLUMN clip_role VARCHAR(32) NOT NULL DEFAULT 'general'"),
        ("source_context", "ALTER TABLE vision_recorded_videos ADD COLUMN source_context VARCHAR(160)"),
        ("recorded_date", "ALTER TABLE vision_recorded_videos ADD COLUMN recorded_date VARCHAR(64)"),
    ]
    with db_engine.begin() as conn:
        for col_name, stmt in alter_stmts:
            if col_name not in existing:
                conn.execute(text(stmt))


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Construct and configure the TideLoop OS 2.0 FastAPI application."""
    settings = custom_settings or get_settings()
    db_engine = build_engine(settings)
    Base.metadata.create_all(bind=db_engine)
    _ensure_additive_columns(db_engine)
    session_factory = sessionmaker(
        bind=db_engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )
    stream_manager = RtspStreamManager(
        settings=settings,
        session_factory=session_factory,
    )
    mobile_manager = MobileCameraManager(
        settings=settings,
        session_factory=session_factory,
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
        application.state.stream_manager = stream_manager
        application.state.mobile_manager = mobile_manager
        Base.metadata.create_all(bind=db_engine)
        yield
        mobile_manager.shutdown_all()
        stream_manager.shutdown_all()
        db_engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Integrated environmental intelligence API for SEA_CURE.",
        lifespan=lifespan,
    )

    application.state.db_engine = db_engine
    application.state.session_factory = session_factory
    application.state.stream_manager = stream_manager
    application.state.mobile_manager = mobile_manager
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
