"""Simulated telemetry generator for Mumbai and Jaipur Command Centre views."""

from app.modules.command_centre.schemas import (
    ActivityItem,
    BoomLocation,
    CameraFeed,
    CityId,
    CommandCentreKpis,
    CommandCentrePayload,
    EprLedgerEntry,
    ForecastPoint,
    TidalContext,
)

SIMULATION_DISCLAIMER = (
    "Simulated demonstration dataset. No live CCTV cameras, field sensors, "
    "or AI inference models are connected."
)


def _risk_band(score: int) -> str:
    if score < 35:
        return "Low"
    if score < 60:
        return "Moderate"
    if score < 80:
        return "High"
    return "Severe"


def _build_mumbai(monsoon: bool) -> CommandCentrePayload:
    booms = [
        BoomLocation(
            id="M01",
            name="Mithi River — Vakola Outfall",
            waterway="Mithi River",
            lat=19.0715,
            lng=72.8665,
            fill_pct=89 if monsoon else 62,
            collected_kg=780 if monsoon else 460,
            status="critical" if monsoon else "elevated",
            camera_id="CAM-M01",
        ),
        BoomLocation(
            id="M02",
            name="Mahim Creek — Causeway Gate",
            waterway="Mahim Creek",
            lat=19.0430,
            lng=72.8425,
            fill_pct=86 if monsoon else 58,
            collected_kg=690 if monsoon else 410,
            status="critical" if monsoon else "nominal",
            camera_id="CAM-M02",
        ),
        BoomLocation(
            id="M03",
            name="Bandra Reclamation — Storm Channel",
            waterway="Arabian Sea Outfall",
            lat=19.0498,
            lng=72.8255,
            fill_pct=78 if monsoon else 49,
            collected_kg=490 if monsoon else 290,
            status="elevated" if monsoon else "nominal",
            camera_id="CAM-M03",
        ),
        BoomLocation(
            id="M04",
            name="Versova Creek — Malad Inlet",
            waterway="Versova Creek",
            lat=19.1412,
            lng=72.8152,
            fill_pct=83 if monsoon else 47,
            collected_kg=430 if monsoon else 260,
            status="elevated" if monsoon else "nominal",
            camera_id="CAM-M04",
        ),
    ]

    cameras = [
        CameraFeed(
            id="CAM-M01",
            label="Mithi Vakola North",
            sector="Sector M01 · Mithi River",
            boom_id="M01",
            status="simulated-alert" if monsoon else "simulated-active",
            stream_note="Simulated Feed · Surface Boom Span",
            visibility_pct=64 if monsoon else 91,
            surface_debris_index="High" if monsoon else "Moderate",
        ),
        CameraFeed(
            id="CAM-M02",
            label="Mahim Causeway West",
            sector="Sector M02 · Mahim Creek",
            boom_id="M02",
            status="simulated-alert" if monsoon else "simulated-active",
            stream_note="Simulated Feed · Outfall Weir",
            visibility_pct=68 if monsoon else 89,
            surface_debris_index="High" if monsoon else "Moderate",
        ),
        CameraFeed(
            id="CAM-M03",
            label="Bandra Storm Channel",
            sector="Sector M03 · Bandra Outfall",
            boom_id="M03",
            status="simulated-active",
            stream_note="Simulated Feed · Retaining Anchor",
            visibility_pct=74 if monsoon else 94,
            surface_debris_index="Moderate" if monsoon else "Low",
        ),
        CameraFeed(
            id="CAM-M04",
            label="Versova Malad Confluence",
            sector="Sector M04 · Versova Creek",
            boom_id="M04",
            status="simulated-active" if monsoon else "simulated-standby",
            stream_note="Simulated Feed · Mangrove Buffer",
            visibility_pct=71 if monsoon else 86,
            surface_debris_index="Moderate" if monsoon else "Low",
        ),
    ]

    avg_fill = round(sum(b.fill_pct for b in booms) / len(booms))
    total_waste = sum(b.collected_kg for b in booms)
    risk_score = 82 if monsoon else 38
    rainfall = 46.8 if monsoon else 4.2

    forecast = (
        [
            ForecastPoint(horizon="+1h", risk_score=84, rainfall_mm_hr=51.4, flow_rate_label="Surge Peak"),
            ForecastPoint(horizon="+2h", risk_score=88, rainfall_mm_hr=56.0, flow_rate_label="High Runoff"),
            ForecastPoint(horizon="+3h", risk_score=79, rainfall_mm_hr=38.5, flow_rate_label="Receding"),
        ]
        if monsoon
        else [
            ForecastPoint(horizon="+1h", risk_score=36, rainfall_mm_hr=3.8, flow_rate_label="Steady"),
            ForecastPoint(horizon="+2h", risk_score=41, rainfall_mm_hr=5.1, flow_rate_label="Moderate"),
            ForecastPoint(horizon="+3h", risk_score=34, rainfall_mm_hr=2.4, flow_rate_label="Calm"),
        ]
    )

    activity = (
        [
            ActivityItem(
                id="ACT-M-MON-1",
                category="alert",
                severity="critical",
                title="Monsoon Surge Threshold Exceeded at M01",
                detail="Simulated fill reached 89% under 46.8 mm/hr storm inflow; dispatch standby recommended.",
                timestamp_label="2m ago",
                boom_id="M01",
            ),
            ActivityItem(
                id="ACT-M-MON-2",
                category="alert",
                severity="warning",
                title="High Surface Runoff Alert — Mahim Creek (M02)",
                detail="Simulated flow acceleration coinciding with rising coastal tide window.",
                timestamp_label="9m ago",
                boom_id="M02",
            ),
            ActivityItem(
                id="ACT-M-3",
                category="collection",
                severity="info",
                title="Simulated Skimmer Offload Logged — M03",
                detail="Recorded 490 kg mixed floating plastics staged for MRF sorting.",
                timestamp_label="28m ago",
                boom_id="M03",
            ),
            ActivityItem(
                id="ACT-M-4",
                category="system",
                severity="info",
                title="Monsoon Simulation Profile Active",
                detail="Command Centre thresholds shifted to wet-weather hydrology model (simulated).",
                timestamp_label="Just now",
            ),
        ]
        if monsoon
        else [
            ActivityItem(
                id="ACT-M-1",
                category="alert",
                severity="warning",
                title="Elevated Fill Advisory — Mithi River (M01)",
                detail="Simulated boom retention at 62%; scheduled municipal extraction window within 2h.",
                timestamp_label="14m ago",
                boom_id="M01",
            ),
            ActivityItem(
                id="ACT-M-2",
                category="collection",
                severity="info",
                title="Simulated Waste Recovery Logged — M02",
                detail="410 kg captured debris transferred to municipal weighing manifest.",
                timestamp_label="42m ago",
                boom_id="M02",
            ),
            ActivityItem(
                id="ACT-M-3",
                category="system",
                severity="info",
                title="FastAPI Telemetry Sync Verified",
                detail="Command Centre connected to local FastAPI service and SQLite ledger.",
                timestamp_label="1h ago",
            ),
            ActivityItem(
                id="ACT-M-4",
                category="collection",
                severity="info",
                title="Routine Boom Anchor Inspection — M04",
                detail="Simulated tension check nominal across Versova Creek sector.",
                timestamp_label="2h ago",
                boom_id="M04",
            ),
        ]
    )

    epr = [
        EprLedgerEntry(
            batch_id="EPR-MUM-2041",
            boom_id="M01",
            polymer="PET / Beverage Packaging",
            mass_kg=310 if monsoon else 195,
            destination="Dharavi Material Recovery Hub",
            audit_status="Simulated Verified",
            recorded_date="2026-11-28",
        ),
        EprLedgerEntry(
            batch_id="EPR-MUM-2042",
            boom_id="M02",
            polymer="HDPE / Rigid Containers",
            mass_kg=245 if monsoon else 160,
            destination="Taloja Polymer Co-op",
            audit_status="Simulated Verified",
            recorded_date="2026-11-28",
        ),
        EprLedgerEntry(
            batch_id="EPR-MUM-2043",
            boom_id="M03",
            polymer="MLP / Multi-Layer Film",
            mass_kg=185 if monsoon else 120,
            destination="Municipal Cement Co-Processing",
            audit_status="Simulated Pending",
            recorded_date="2026-11-28",
        ),
    ]

    return CommandCentrePayload(
        simulated=True,
        disclaimer=SIMULATION_DISCLAIMER,
        city="mumbai",
        city_label="Mumbai Metropolitan Basin",
        region_type="coastal",
        monsoon_active=monsoon,
        rainfall_mm_hr=rainfall,
        tidal=TidalContext(
            state="Simulated Rising High Tide" if monsoon else "Simulated Ebb Tide",
            next_high_tide="23:40 IST (Simulated)",
            tide_height_m=4.3 if monsoon else 2.1,
        ),
        kpis=CommandCentreKpis(
            active_booms=len(booms),
            total_booms=len(booms),
            waste_collected_kg=total_waste,
            average_boom_fill_pct=avg_fill,
            environmental_risk_score=risk_score,
            environmental_risk_band=_risk_band(risk_score),  # type: ignore[arg-type]
        ),
        cameras=cameras,
        booms=booms,
        risk_forecast=forecast,
        activity_feed=activity,
        epr_ledger=epr,
    )


def _build_jaipur(monsoon: bool) -> CommandCentrePayload:
    booms = [
        BoomLocation(
            id="J01",
            name="Amanishah Nallah — Vidyadhar Weir",
            waterway="Amanishah Nallah",
            lat=26.9535,
            lng=75.7745,
            fill_pct=81 if monsoon else 44,
            collected_kg=520 if monsoon else 280,
            status="critical" if monsoon else "nominal",
            camera_id="CAM-J01",
        ),
        BoomLocation(
            id="J02",
            name="Dravyavati River — Sodala Reach",
            waterway="Dravyavati River",
            lat=26.8980,
            lng=75.7760,
            fill_pct=76 if monsoon else 41,
            collected_kg=430 if monsoon else 245,
            status="elevated" if monsoon else "nominal",
            camera_id="CAM-J02",
        ),
        BoomLocation(
            id="J03",
            name="Mansagar Lake — Jal Mahal Inlet",
            waterway="Mansagar Basin",
            lat=26.9532,
            lng=75.8462,
            fill_pct=74 if monsoon else 36,
            collected_kg=380 if monsoon else 190,
            status="elevated" if monsoon else "nominal",
            camera_id="CAM-J03",
        ),
        BoomLocation(
            id="J04",
            name="Brahmapuri Stormwater Channel",
            waterway="Brahmapuri Drain",
            lat=26.9395,
            lng=75.8215,
            fill_pct=71 if monsoon else 35,
            collected_kg=310 if monsoon else 145,
            status="elevated" if monsoon else "nominal",
            camera_id="CAM-J04",
        ),
    ]

    cameras = [
        CameraFeed(
            id="CAM-J01",
            label="Amanishah North Bridge",
            sector="Sector J01 · Amanishah Nallah",
            boom_id="J01",
            status="simulated-alert" if monsoon else "simulated-active",
            stream_note="Simulated Feed · Stormwater Weir",
            visibility_pct=72 if monsoon else 96,
            surface_debris_index="High" if monsoon else "Low",
        ),
        CameraFeed(
            id="CAM-J02",
            label="Dravyavati Sodala Span",
            sector="Sector J02 · Dravyavati River",
            boom_id="J02",
            status="simulated-active",
            stream_note="Simulated Feed · Urban Canal",
            visibility_pct=75 if monsoon else 95,
            surface_debris_index="Moderate" if monsoon else "Low",
        ),
        CameraFeed(
            id="CAM-J03",
            label="Mansagar Inlet Gate",
            sector="Sector J03 · Mansagar Basin",
            boom_id="J03",
            status="simulated-active",
            stream_note="Simulated Feed · Lake Retention",
            visibility_pct=78 if monsoon else 97,
            surface_debris_index="Moderate" if monsoon else "Low",
        ),
        CameraFeed(
            id="CAM-J04",
            label="Brahmapuri Culvert",
            sector="Sector J04 · Brahmapuri Drain",
            boom_id="J04",
            status="simulated-active" if monsoon else "simulated-standby",
            stream_note="Simulated Feed · Flash Drain",
            visibility_pct=70 if monsoon else 92,
            surface_debris_index="Moderate" if monsoon else "Low",
        ),
    ]

    avg_fill = round(sum(b.fill_pct for b in booms) / len(booms))
    total_waste = sum(b.collected_kg for b in booms)
    risk_score = 72 if monsoon else 24
    rainfall = 34.5 if monsoon else 0.0

    forecast = (
        [
            ForecastPoint(horizon="+1h", risk_score=74, rainfall_mm_hr=38.0, flow_rate_label="Flash Runoff"),
            ForecastPoint(horizon="+2h", risk_score=77, rainfall_mm_hr=41.2, flow_rate_label="Canal Crest"),
            ForecastPoint(horizon="+3h", risk_score=65, rainfall_mm_hr=22.0, flow_rate_label="Draining"),
        ]
        if monsoon
        else [
            ForecastPoint(horizon="+1h", risk_score=24, rainfall_mm_hr=0.0, flow_rate_label="Dry Baseflow"),
            ForecastPoint(horizon="+2h", risk_score=22, rainfall_mm_hr=0.0, flow_rate_label="Dry Baseflow"),
            ForecastPoint(horizon="+3h", risk_score=25, rainfall_mm_hr=0.4, flow_rate_label="Dry Baseflow"),
        ]
    )

    activity = (
        [
            ActivityItem(
                id="ACT-J-MON-1",
                category="alert",
                severity="critical",
                title="Flash Runoff Surge — Amanishah Nallah (J01)",
                detail="Simulated stormwater inflow elevated boom fill to 81%; clearance crew alerted.",
                timestamp_label="4m ago",
                boom_id="J01",
            ),
            ActivityItem(
                id="ACT-J-MON-2",
                category="alert",
                severity="warning",
                title="Dravyavati Canal Debris Spike (J02)",
                detail="Simulated 34.5 mm/hr urban catchment runoff pushing floating solids downstream.",
                timestamp_label="11m ago",
                boom_id="J02",
            ),
            ActivityItem(
                id="ACT-J-3",
                category="collection",
                severity="info",
                title="Simulated Lake Inlet Skim — J03",
                detail="Recorded 380 kg intercepted before Mansagar Lake retention zone.",
                timestamp_label="35m ago",
                boom_id="J03",
            ),
            ActivityItem(
                id="ACT-J-4",
                category="system",
                severity="info",
                title="Inland Monsoon Runoff Profile Active",
                detail="Simulating urban flash-drainage hydrology (no tidal parameters applied).",
                timestamp_label="Just now",
            ),
        ]
        if monsoon
        else [
            ActivityItem(
                id="ACT-J-1",
                category="collection",
                severity="info",
                title="Simulated Dry-Weather Skim — J01",
                detail="280 kg municipal litter cleared from Amanishah Nallah retention weir.",
                timestamp_label="22m ago",
                boom_id="J01",
            ),
            ActivityItem(
                id="ACT-J-2",
                category="system",
                severity="info",
                title="Dravyavati Corridor Telemetry Nominal",
                detail="All four inland stormwater booms operating within dry-season baseline.",
                timestamp_label="54m ago",
                boom_id="J02",
            ),
            ActivityItem(
                id="ACT-J-3",
                category="collection",
                severity="info",
                title="Mansagar Basin Barrier Check — J03",
                detail="Simulated retention at 36% capacity; no overflow risk detected.",
                timestamp_label="2h ago",
                boom_id="J03",
            ),
        ]
    )

    epr = [
        EprLedgerEntry(
            batch_id="EPR-JAI-1104",
            boom_id="J01",
            polymer="PET / Packaging Film",
            mass_kg=220 if monsoon else 130,
            destination="Vishwakarma Industrial MRF",
            audit_status="Simulated Verified",
            recorded_date="2026-11-28",
        ),
        EprLedgerEntry(
            batch_id="EPR-JAI-1105",
            boom_id="J02",
            polymer="HDPE / Rigid Plastics",
            mass_kg=175 if monsoon else 110,
            destination="Sitapura Circular Recycling Unit",
            audit_status="Simulated Verified",
            recorded_date="2026-11-28",
        ),
        EprLedgerEntry(
            batch_id="EPR-JAI-1106",
            boom_id="J03",
            polymer="LDPE / Carry Bags",
            mass_kg=140 if monsoon else 85,
            destination="Jaipur Municipal RDF Plant",
            audit_status="Simulated Pending",
            recorded_date="2026-11-28",
        ),
    ]

    return CommandCentrePayload(
        simulated=True,
        disclaimer=SIMULATION_DISCLAIMER,
        city="jaipur",
        city_label="Jaipur Urban Drainage Basin",
        region_type="inland",
        monsoon_active=monsoon,
        rainfall_mm_hr=rainfall,
        tidal=None,
        kpis=CommandCentreKpis(
            active_booms=len(booms),
            total_booms=len(booms),
            waste_collected_kg=total_waste,
            average_boom_fill_pct=avg_fill,
            environmental_risk_score=risk_score,
            environmental_risk_band=_risk_band(risk_score),  # type: ignore[arg-type]
        ),
        cameras=cameras,
        booms=booms,
        risk_forecast=forecast,
        activity_feed=activity,
        epr_ledger=epr,
    )


def get_command_centre_snapshot(city: CityId, monsoon: bool = False) -> CommandCentrePayload:
    """Return a clearly-labelled simulated telemetry snapshot for the requested city."""
    if city == "jaipur":
        return _build_jaipur(monsoon=monsoon)
    return _build_mumbai(monsoon=monsoon)
