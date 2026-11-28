"""Configurable tidal data provider interface for coastal Mumbai monitoring."""

from __future__ import annotations

from typing import Protocol

from app.core.config import Settings
from app.modules.environment.schemas import TidalObservation


class TidalDataProvider(Protocol):
    """Abstract interface for verified local Mumbai tidal data providers."""

    def get_mumbai_tide(self, lat: float, lng: float) -> TidalObservation:
        """Return tidal state for Mumbai coastal coordinates."""


class UnconfiguredTideProvider:
    """Default honest provider when no verified local tide gauge API is configured."""

    def get_mumbai_tide(self, lat: float, lng: float) -> TidalObservation:
        del lat, lng
        return TidalObservation(
            provider_name="Unconfigured",
            available=False,
            verified=False,
            simulated=False,
            state="Unavailable (no verified tide provider configured)",
            tide_height_m=None,
            tidal_stress_score=None,
            next_high_tide_note=None,
            note=(
                "Open-Meteo does not provide verified local Mumbai tidal observations. "
                "Configure a verified tidal provider (e.g., INCOIS / MbPT tide gauge) "
                "or enable Mumbai high-tide simulation to test coastal stress."
            ),
        )


class SimulatedHighTideProvider:
    """Explicitly labelled high-tide simulation used only when Simulation Mode enables it."""

    def get_mumbai_tide(self, lat: float, lng: float) -> TidalObservation:
        del lat, lng
        return TidalObservation(
            provider_name="TideLoop Simulation",
            available=True,
            verified=False,
            simulated=True,
            state="Simulated High Tide (Spring Surge)",
            tide_height_m=4.4,
            tidal_stress_score=85.0,
            next_high_tide_note="Simulated peak surge window",
            note="SIMULATED TIDAL VALUE — User-triggered Mumbai high-tide stress scenario.",
        )


def resolve_mumbai_tide_provider(
    settings: Settings,
    simulate_high_tide: bool = False,
) -> TidalDataProvider:
    """Select the active Mumbai tidal provider without ever fabricating verified tides."""
    if simulate_high_tide:
        return SimulatedHighTideProvider()
    # Future verified providers (e.g., INCOIS / MbPT) attach here via settings.tide_provider
    _ = settings.tide_provider
    return UnconfiguredTideProvider()
