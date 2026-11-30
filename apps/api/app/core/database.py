"""Database engine and session management (SQLite local, PostgreSQL/Supabase ready)."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Base declarative class for future SQLAlchemy ORM models."""


def build_engine(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine configured for the target database backend."""
    settings.ensure_sqlite_directory()

    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {
        "pool_pre_ping": not settings.is_sqlite,
    }
    if not settings.is_sqlite:
        engine_kwargs["pool_recycle"] = 300
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 5

    if settings.is_sqlite:
        connect_args["check_same_thread"] = False

    return create_engine(
        settings.database_url,
        connect_args=connect_args,
        **engine_kwargs,
    )


_settings = get_settings()
engine: Engine = build_engine(_settings)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(target_engine: Engine | None = None) -> tuple[bool, str]:
    """Verify database connectivity with a lightweight read query."""
    db_engine = target_engine or engine
    try:
        with db_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, "connected"
    except SQLAlchemyError as exc:
        return False, f"disconnected ({type(exc).__name__})"
