"""API endpoint serving Stage 2 simulated Command Centre telemetry."""

from fastapi import APIRouter, Query

from app.modules.command_centre.schemas import CityId, CommandCentrePayload
from app.modules.command_centre.service import get_command_centre_snapshot

router = APIRouter(tags=["command-centre"])


@router.get(
    "/command-centre",
    response_model=CommandCentrePayload,
    summary="Get simulated municipal Command Centre telemetry",
)
def read_command_centre(
    city: CityId = Query(default="mumbai", description="Target municipality (mumbai or jaipur)"),
    monsoon: bool = Query(default=False, description="Enable simulated monsoon hydrology"),
) -> CommandCentrePayload:
    """Return clearly labelled simulated environmental telemetry for the Command Centre."""
    return get_command_centre_snapshot(city=city, monsoon=monsoon)
