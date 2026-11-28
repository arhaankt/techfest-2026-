"""SQLAlchemy ORM models for persistent Municipal Alerts and Response Audit History."""

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AlertRecord(Base):
    """Persistent municipal alert with provenance, Telegram delivery, and response state."""

    __tablename__ = "municipal_alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dedup_key: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    measured_or_estimated_value: Mapped[str] = mapped_column(String(160), nullable=False)
    data_provenance: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="Open")
    acknowledged_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    acknowledged_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    telegram_delivery_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_configured"
    )
    telegram_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    telegram_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_sent_at: Mapped[str | None] = mapped_column(String(64), nullable=True)

    event_timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class AlertHistoryRecord(Base):
    """Immutable audit log of alert lifecycle and Telegram delivery events."""

    __tablename__ = "municipal_alert_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
