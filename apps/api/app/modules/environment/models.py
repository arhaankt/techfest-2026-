"""SQLAlchemy ORM models for Stage 4 simulation state and environmental alerts."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SimulationConfigRecord(Base):
    """Persisted per-city monsoon/extreme weather simulation controls."""

    __tablename__ = "environment_simulation_state"

    city: Mapped[str] = mapped_column(String(32), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rainfall_profile: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    mumbai_high_tide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    simulated_boom_fill_pct: Mapped[int | None] = mapped_column(Integer, nullable=True)
    jaipur_heavy_runoff: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class EnvironmentalAlertRecord(Base):
    """Persisted environmental alerts (real threshold warnings and clearly tagged simulations)."""

    __tablename__ = "environmental_alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
