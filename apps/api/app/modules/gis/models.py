"""SQLAlchemy ORM models for GIS booms, collection points, zones, destinations, and vehicles."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GisBoomLocationRecord(Base):
    """Configurable boom monitoring location."""

    __tablename__ = "gis_booms"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    waterway: Mapped[str] = mapped_column(String(120), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    installation_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="demonstration_placeholder"
    )
    operational_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="nominal"
    )
    latest_fill_estimate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)


class GisCollectionPointRecord(Base):
    """Staged or verified waste collection point."""

    __tablename__ = "gis_collection_points"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    boom_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    collected_at: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_quantity_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    waste_category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="staged")
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class GisRestrictedZoneRecord(Base):
    """Configurable Mechanical MRF rejection or environmental restriction zone."""

    __tablename__ = "gis_restricted_zones"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    zone_type: Mapped[str] = mapped_column(
        String(48), nullable=False, default="mechanical_mrf_rejection"
    )
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    radius_m: Mapped[float] = mapped_column(Float, nullable=False, default=650.0)
    rejection_reason: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class GisDestinationRecord(Base):
    """Configurable waste processing destinations (PWD bitumen plants / paver units)."""

    __tablename__ = "gis_destinations"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(48), nullable=False)
    accepted_categories_json: Mapped[str] = mapped_column(Text, nullable=False)
    min_batch_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_batch_kg: Mapped[float] = mapped_column(Float, nullable=False, default=10000.0)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    operational: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class GisVehicleRecord(Base):
    """GPS-ready waste transport vehicle state (simulated positions when GPS offline)."""

    __tablename__ = "gis_vehicles"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    gps_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    last_gps_update: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="simulated_standby")
    assigned_collection_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    assigned_destination_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    is_simulated_position: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[str] = mapped_column(String(64), nullable=False)
