"""Smart waste routing engine with OSRM road routing, fallback, and restricted zone avoidance."""

from __future__ import annotations

import math
from typing import Any

import httpx

from app.core.config import Settings
from app.modules.gis.schemas import (
    CollectionPointView,
    DestinationView,
    RestrictedZoneView,
    RouteCandidateEvaluation,
    RouteRecommendationResponse,
)

EARTH_RADIUS_M = 6371000.0


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _to_local_xy(lat: float, lng: float, ref_lat: float, ref_lng: float) -> tuple[float, float]:
    cos_lat = math.cos(math.radians(ref_lat))
    x = (lng - ref_lng) * cos_lat * 111320.0
    y = (lat - ref_lat) * 110540.0
    return x, y


def _from_local_xy(x: float, y: float, ref_lat: float, ref_lng: float) -> tuple[float, float]:
    cos_lat = max(0.1, math.cos(math.radians(ref_lat)))
    lat = ref_lat + (y / 110540.0)
    lng = ref_lng + (x / (cos_lat * 111320.0))
    return lat, lng


def point_to_segment_distance_m(
    p_lat: float,
    p_lng: float,
    a_lat: float,
    a_lng: float,
    b_lat: float,
    b_lng: float,
) -> float:
    """Minimum distance in meters from point P to segment AB."""
    px, py = _to_local_xy(p_lat, p_lng, a_lat, a_lng)
    ax, ay = 0.0, 0.0
    bx, by = _to_local_xy(b_lat, b_lng, a_lat, a_lng)
    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def find_intersected_zones(
    geometry_latlng: list[list[float]],
    zones: list[RestrictedZoneView],
) -> list[RestrictedZoneView]:
    """Return all active restricted zones intersected by a route polyline."""
    active_zones = [z for z in zones if z.active]
    if not active_zones or len(geometry_latlng) < 2:
        return []

    hit: dict[str, RestrictedZoneView] = {}
    for idx in range(len(geometry_latlng) - 1):
        a_lat, a_lng = geometry_latlng[idx]
        b_lat, b_lng = geometry_latlng[idx + 1]
        for zone in active_zones:
            dist = point_to_segment_distance_m(
                zone.center_lat,
                zone.center_lng,
                a_lat,
                a_lng,
                b_lat,
                b_lng,
            )
            if dist <= zone.radius_m:
                hit[zone.id] = zone
    return list(hit.values())


def _compute_detour_waypoints(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    zone: RestrictedZoneView,
) -> list[tuple[float, float]]:
    """Compute two candidate perpendicular detour waypoints outside the zone radius."""
    dx, dy = _to_local_xy(dest_lat, dest_lng, origin_lat, origin_lng)
    norm = math.hypot(dx, dy)
    if norm < 1.0:
        perp_x, perp_y = 1.0, 0.0
    else:
        perp_x, perp_y = -dy / norm, dx / norm

    clearance_m = zone.radius_m + 350.0
    wp1 = _from_local_xy(perp_x * clearance_m, perp_y * clearance_m, zone.center_lat, zone.center_lng)
    wp2 = _from_local_xy(-perp_x * clearance_m, -perp_y * clearance_m, zone.center_lat, zone.center_lng)
    return [wp1, wp2]


def _query_osrm_route(
    waypoints_latlng: list[tuple[float, float]],
    settings: Settings,
) -> tuple[list[list[float]], float, float, str] | None:
    """Query OSRM driving route for given waypoints. Returns (geometry, km, min, engine)."""
    coords_str = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in waypoints_latlng)
    url = f"{settings.osrm_base_url.rstrip('/')}/route/v1/driving/{coords_str}"
    try:
        with httpx.Client(timeout=float(settings.osrm_timeout_seconds)) as client:
            res = client.get(url, params={"overview": "full", "geometries": "geojson"})
            res.raise_for_status()
            payload: dict[str, Any] = res.json()
        routes = payload.get("routes") or []
        if not routes:
            return None
        best = routes[0]
        raw_coords = (best.get("geometry") or {}).get("coordinates") or []
        if len(raw_coords) < 2:
            return None
        geom_latlng = [[float(c[1]), float(c[0])] for c in raw_coords]
        dist_km = round(float(best.get("distance", 0.0)) / 1000.0, 2)
        dur_min = round(float(best.get("duration", 0.0)) / 60.0, 1)
        return geom_latlng, dist_km, dur_min, "osrm_public_road_network"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def _haversine_polyline_route(
    waypoints_latlng: list[tuple[float, float]],
) -> tuple[list[list[float]], float, float, str]:
    """Deterministic straight-segment fallback when OSRM is unavailable."""
    total_m = 0.0
    for idx in range(len(waypoints_latlng) - 1):
        lat1, lng1 = waypoints_latlng[idx]
        lat2, lng2 = waypoints_latlng[idx + 1]
        total_m += haversine_m(lat1, lng1, lat2, lng2)

    # Apply conservative 1.28x urban road curvature factor for distance/ETA fallback
    road_km = round((total_m * 1.28) / 1000.0, 2)
    est_min = round(max(2.0, (road_km / 24.0) * 60.0), 1)
    geom = [[round(lat, 6), round(lng, 6)] for lat, lng in waypoints_latlng]
    return geom, road_km, est_min, "haversine_fallback"


def _calculate_avoidance_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    restricted_zones: list[RestrictedZoneView],
    settings: Settings,
) -> tuple[list[list[float]], float, float, str, list[str], str | None]:
    """Compute road route via OSRM (or Haversine fallback) while avoiding restricted zones."""
    base_waypoints = [(origin_lat, origin_lng), (dest_lat, dest_lng)]
    osrm_result = _query_osrm_route(base_waypoints, settings)
    used_fallback = osrm_result is None
    geom, dist_km, dur_min, engine = (
        osrm_result if osrm_result is not None else _haversine_polyline_route(base_waypoints)
    )

    intersected = find_intersected_zones(geom, restricted_zones)
    if not intersected:
        return geom, dist_km, dur_min, engine, [], None

    # Attempt detour waypoints around the first intersected restricted zone
    avoided_names = [z.name for z in intersected]
    detour_candidates = _compute_detour_waypoints(
        origin_lat,
        origin_lng,
        dest_lat,
        dest_lng,
        intersected[0],
    )

    best_detour: tuple[list[list[float]], float, float, str] | None = None
    for wp in detour_candidates:
        via_waypoints = [(origin_lat, origin_lng), wp, (dest_lat, dest_lng)]
        detour_osrm = None if used_fallback else _query_osrm_route(via_waypoints, settings)
        candidate = (
            detour_osrm if detour_osrm is not None else _haversine_polyline_route(via_waypoints)
        )
        still_hits = find_intersected_zones(candidate[0], restricted_zones)
        if not still_hits:
            if best_detour is None or candidate[1] < best_detour[1]:
                best_detour = candidate

    if best_detour is not None:
        d_geom, d_km, d_min, d_engine = best_detour
        return d_geom, d_km, d_min, d_engine, avoided_names, None

    return (
        geom,
        dist_km,
        dur_min,
        engine,
        [],
        f"Route could not cleanly bypass restricted zone(s): {', '.join(avoided_names)}.",
    )


def recommend_waste_route(
    collection: CollectionPointView,
    destinations: list[DestinationView],
    restricted_zones: list[RestrictedZoneView],
    settings: Settings,
    preferred_destination_id: str | None = None,
) -> RouteRecommendationResponse:
    """Evaluate all city destinations and produce an explainable route recommendation."""
    active_zones = [z for z in restricted_zones if z.active]

    # Check if origin collection point itself sits inside a restricted zone
    origin_hits = [
        z
        for z in active_zones
        if haversine_m(collection.lat, collection.lng, z.center_lat, z.center_lng) <= z.radius_m
    ]

    if not destinations:
        return RouteRecommendationResponse(
            collection=collection,
            recommended_destination=None,
            selected_candidate=None,
            alternatives=[],
            decision_explanation=(
                f"No processing destinations are configured for {collection.city.title()}. "
                "Add a PWD bitumen plant or paver unit destination to generate a route."
            ),
            auto_dispatched=False,
            advisory_note="Route recommendation only — no truck has been automatically dispatched or booked.",
            routing_notice="No destinations available in database.",
        )

    evaluations: list[RouteCandidateEvaluation] = []
    any_fallback = False

    for dest in destinations:
        if not dest.operational:
            evaluations.append(
                RouteCandidateEvaluation(
                    destination=dest,
                    eligible=False,
                    exclusion_reason="Destination currently marked non-operational.",
                )
            )
            continue

        if collection.waste_category not in dest.accepted_categories:
            evaluations.append(
                RouteCandidateEvaluation(
                    destination=dest,
                    eligible=False,
                    exclusion_reason=(
                        f"Incompatible waste category '{collection.waste_category}' "
                        f"(accepts {', '.join(dest.accepted_categories)})."
                    ),
                )
            )
            continue

        if collection.verified_quantity_kg is not None:
            qty = collection.verified_quantity_kg
            if qty < dest.min_batch_kg or qty > dest.max_batch_kg:
                evaluations.append(
                    RouteCandidateEvaluation(
                        destination=dest,
                        eligible=False,
                        exclusion_reason=(
                            f"Verified batch {qty:.0f} kg outside capacity range "
                            f"({dest.min_batch_kg:.0f}–{dest.max_batch_kg:.0f} kg)."
                        ),
                    )
                )
                continue

        # Destination inside a restricted MRF rejection zone cannot be used
        dest_in_zone = next(
            (
                z
                for z in active_zones
                if haversine_m(dest.lat, dest.lng, z.center_lat, z.center_lng) <= z.radius_m
            ),
            None,
        )
        if dest_in_zone is not None:
            evaluations.append(
                RouteCandidateEvaluation(
                    destination=dest,
                    eligible=False,
                    exclusion_reason=(
                        f"Destination lies inside restricted zone '{dest_in_zone.name}': "
                        f"{dest_in_zone.rejection_reason}"
                    ),
                )
            )
            continue

        geom, dist_km, dur_min, engine, avoided, block_err = _calculate_avoidance_route(
            collection.lat,
            collection.lng,
            dest.lat,
            dest.lng,
            active_zones,
            settings,
        )
        if engine == "haversine_fallback":
            any_fallback = True

        if block_err is not None:
            evaluations.append(
                RouteCandidateEvaluation(
                    destination=dest,
                    eligible=False,
                    exclusion_reason=block_err,
                    distance_km=dist_km,
                    duration_min=dur_min,
                    routing_engine=engine,
                    geometry_latlng=geom,
                )
            )
            continue

        evaluations.append(
            RouteCandidateEvaluation(
                destination=dest,
                eligible=True,
                distance_km=dist_km,
                duration_min=dur_min,
                routing_engine=engine,
                avoided_restricted_zones=avoided,
                geometry_latlng=geom,
            )
        )

    eligible_list = sorted(
        [ev for ev in evaluations if ev.eligible],
        key=lambda ev: ev.distance_km if ev.distance_km is not None else 1e9,
    )
    ineligible_list = [ev for ev in evaluations if not ev.eligible]

    selected: RouteCandidateEvaluation | None = None
    if preferred_destination_id:
        selected = next(
            (ev for ev in eligible_list if ev.destination.id == preferred_destination_id),
            None,
        )
    if selected is None and eligible_list:
        selected = eligible_list[0]

    alternatives = [ev for ev in eligible_list if selected is None or ev.destination.id != selected.destination.id] + ineligible_list

    if selected is None:
        reasons = "; ".join(
            f"{ev.destination.name}: {ev.exclusion_reason}"
            for ev in ineligible_list
            if ev.exclusion_reason
        )
        return RouteRecommendationResponse(
            collection=collection,
            recommended_destination=None,
            selected_candidate=None,
            alternatives=alternatives,
            decision_explanation=(
                f"No eligible route found for {collection.id} ({collection.waste_category}). "
                f"Exclusions: {reasons or 'none'}."
            ),
            auto_dispatched=False,
            advisory_note="Route recommendation only — no truck has been automatically dispatched or booked.",
            routing_notice=(
                "OSRM unavailable; Haversine fallback was evaluated."
                if any_fallback
                else None
            ),
        )

    qty_note = (
        f"{collection.verified_quantity_kg:.0f} kg verified"
        if collection.verified_quantity_kg is not None
        else "quantity unverified (awaiting weighbridge/field entry)"
    )
    avoidance_note = (
        f" Detoured around restricted zone(s): {', '.join(selected.avoided_restricted_zones)}."
        if selected.avoided_restricted_zones
        else " Clear of active Mechanical MRF rejection zones."
    )
    origin_warn = (
        f" Note: Collection origin lies inside {origin_hits[0].name}."
        if origin_hits
        else ""
    )
    explanation = (
        f"Recommended {selected.destination.name} ({selected.destination.facility_type.replace('_', ' ')}) "
        f"for {collection.waste_category} ({qty_note}): {selected.distance_km:.2f} km, "
        f"est. {selected.duration_min:.1f} min via {selected.routing_engine}.{avoidance_note}{origin_warn}"
    )

    return RouteRecommendationResponse(
        collection=collection,
        recommended_destination=selected.destination,
        selected_candidate=selected,
        alternatives=alternatives,
        decision_explanation=explanation,
        auto_dispatched=False,
        advisory_note="Route recommendation only — operator confirmation required. No truck has been automatically dispatched or booked.",
        routing_notice=(
            "OSRM road service unreachable; showing geodesic fallback geometry."
            if any_fallback
            else None
        ),
    )
