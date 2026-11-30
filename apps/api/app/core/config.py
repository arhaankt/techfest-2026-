"""Application configuration backed by environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the TideLoop OS 2.0 FastAPI service."""

    app_name: str = "TideLoop OS 2.0 API"
    organization: str = "SEA_CURE"
    app_version: str = "2.0.0-stage3"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    database_url: str = "sqlite:///./data/tideloop.db"

    # Stage 3 & Stage 10 AI Vision, CCTV RTSP Streaming & Hardware limits
    yolo_enabled: bool = True
    # Active waste detector (MIT TACO-yolo11s); easy rollback: "./models/tideloop_waste.pt"
    yolo_model_path: str = "./models/taco_yolo11s.pt"
    yolo_confidence_threshold: float = 0.25
    yolo_inference_imgsz: int = 896
    vision_tracker_config: str = "bytetrack.yaml"
    vision_uploads_dir: str = "./data/vision_uploads"
    rtsp_connect_timeout_seconds: int = 5
    rtsp_reconnect_max_attempts: int = 3
    rtsp_reconnect_backoff_seconds: float = 2.0
    vision_default_inference_fps: float = 1.0
    vision_default_inference_width: int = 896
    vision_max_active_streams: int = 4
    vision_max_video_bytes: int = 50 * 1024 * 1024
    vision_max_video_seconds: float = 180.0
    vision_max_mobile_sessions: int = 4

    # Stage 4 Environmental Intelligence & Weather configuration
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_cache_ttl_seconds: int = 300
    weather_timeout_seconds: int = 8
    tide_provider: str = "none"
    tide_provider_url: str = ""

    # Stage 5 GIS & Smart Waste Routing configuration
    osrm_base_url: str = "https://router.project-osrm.org"
    osrm_timeout_seconds: int = 8

    # Stage 6 Field Operations PWA & Gemini Vision AI configuration
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: int = 35
    field_uploads_dir: str = "./data/field_uploads"
    field_max_upload_bytes: int = 10 * 1024 * 1024
    field_fouling_review_threshold_pct: float = 40.0
    field_cat3_specialist_threshold_pct: float = 50.0

    # Stage 7 Telegram Alerts & Municipal Response Management
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_api_base_url: str = "https://api.telegram.org"
    telegram_timeout_seconds: int = 10
    alert_boom_fill_threshold_pct: float = 80.0
    alert_telegram_cooldown_seconds: int = 900
    alert_rate_limit_max_per_minute: int = 15

    # Optional Free Cloud Object Storage (Supabase Storage REST API) for Ephemeral Containers
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "tideloop-media"

    model_config = SettingsConfigDict(
        env_file=(
            str(Path(__file__).resolve().parents[2] / ".env"),
            ".env",
            str(Path(__file__).resolve().parents[4] / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Accept postgres:// or postgresql:// URLs, route to psycopg v3, and enforce Supabase SSL."""
        cleaned = (value or "").strip()
        if cleaned.startswith("postgres://"):
            cleaned = "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
        elif cleaned.startswith("postgresql://"):
            cleaned = "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
        if (".supabase.co" in cleaned or ".supabase.com" in cleaned) and "sslmode=" not in cleaned:
            sep = "&" if "?" in cleaned else "?"
            cleaned = f"{cleaned}{sep}sslmode=require"
        return cleaned

    @property
    def supabase_storage_configured(self) -> bool:
        """Return True when Supabase Storage object persistence credentials are set."""
        return bool(
            self.supabase_url.strip()
            and self.supabase_service_role_key.strip()
            and self.supabase_storage_bucket.strip()
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins and strip trailing slashes to prevent browser mismatches."""
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured with a SQLite database URL."""
        return self.database_url.startswith("sqlite")

    @property
    def database_backend(self) -> Literal["sqlite", "postgresql", "other"]:
        """Identify the configured database backend family without exposing credentials."""
        if self.is_sqlite:
            return "sqlite"
        if self.database_url.startswith("postgresql"):
            return "postgresql"
        return "other"

    def ensure_sqlite_directory(self) -> None:
        """Create the parent directory for file-backed SQLite databases if missing."""
        if not self.is_sqlite or ":memory:" in self.database_url:
            return

        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return

        raw_path = self.database_url.removeprefix(prefix).split("?", maxsplit=1)[0]
        if raw_path:
            Path(raw_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    def resolve_uploads_dir(self) -> Path:
        """Return and ensure the directory for uploaded vision & cleanup images."""
        target = Path(self.vision_uploads_dir).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        return target

    def resolve_field_uploads_dir(self) -> Path:
        """Return and ensure persistent storage directory for field PWA photographs."""
        target = Path(self.field_uploads_dir).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        return target


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
