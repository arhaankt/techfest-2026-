"""Stage 6 smart waste routing rules connected to Stage 5 GIS destinations."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.field.schemas import (
    CityId,
    FieldRoutingRecommendation,
    WasteComposition,
)
from app.modules.gis.routing_engine import recommend_waste_route
from app.modules.gis.schemas import CollectionPointView
from app.modules.gis.service import list_destinations, list_restricted_zones


def evaluate_field_routing(
    db: Session,
    settings: Settings,
    city: CityId,
    boom_id: str | None,
    gps_lat: float | None,
    gps_lng: float | None,
    composition: WasteComposition | None,
) -> FieldRoutingRecommendation:
    """Apply fouling/Cat-III rules and Stage 5 destination routing without auto-dispatch."""
    if composition is None:
        return FieldRoutingRecommendation(
            routing_status="cannot_confirm",
            fouling_review_required=False,
            cat3_specialist_required=False,
            reasons=[
                "Routing cannot be confirmed because AI waste classification is unavailable or unconfirmed by worker."
            ],
            auto_dispatched=False,
        )

    fouling_pct = composition.mud_algae_fouling_pct
    cat3_pct = composition.cat_3_mlp_wrappers_pct

    fouling_flagged = fouling_pct > settings.field_fouling_review_threshold_pct
    cat3_flagged = cat3_pct > settings.field_cat3_specialist_threshold_pct
    reasons: list[str] = []

    if fouling_flagged:
        reasons.append(
            f"Estimated mud/algae fouling ({fouling_pct:.1f}%) exceeds "
            f"{settings.field_fouling_review_threshold_pct:.0f}% threshold — flagged for additional review and pre-cleaning."
        )
    if cat3_flagged:
        reasons.append(
            f"Estimated Cat III MLP wrappers ({cat3_pct:.1f}%) exceeds "
            f"{settings.field_cat3_specialist_threshold_pct:.0f}% threshold — flagged for specialist handling (PWD bitumen / co-processing)."
        )

    # Determine Stage 5 waste category mapping
    if fouling_flagged:
        stage5_category = "Silted Debris"
        dominant_label = "High Fouling / Silted Debris"
    elif cat3_flagged or cat3_pct >= max(
        composition.cat_1_rigid_plastics_pct,
        composition.cat_2_flexible_plastics_pct,
    ):
        stage5_category = "MLP / Film"
        dominant_label = "Cat III — Multi-layer Plastic (MLP)"
    else:
        stage5_category = "Mixed Plastics"
        dominant_label = "Cat I / Cat II — Mixed Plastics"

    if gps_lat is None or gps_lng is None:
        reasons.append(
            "GPS coordinates are unavailable — destination road route cannot be confirmed."
        )
        return FieldRoutingRecommendation(
            routing_status="cannot_confirm",
            fouling_review_required=fouling_flagged,
            cat3_specialist_required=cat3_flagged,
            reasons=reasons,
            dominant_category=dominant_label,
            auto_dispatched=False,
        )

    destinations = list_destinations(db, city=city)
    if not destinations:
        reasons.append(
            f"No processing destinations are configured for {city.title()} — routing cannot be confirmed."
        )
        return FieldRoutingRecommendation(
            routing_status="cannot_confirm",
            fouling_review_required=fouling_flagged,
            cat3_specialist_required=cat3_flagged,
            reasons=reasons,
            dominant_category=dominant_label,
            auto_dispatched=False,
        )

    zones = list_restricted_zones(db, city=city)
    pseudo_collection = CollectionPointView(
        id="FIELD-STAGE-EVAL",
        city=city,
        boom_id=boom_id,
        label="Field Capture Point",
        lat=gps_lat,
        lng=gps_lng,
        collected_at=datetime.now(timezone.utc).isoformat(),
        verified_quantity_kg=None,
        waste_category=stage5_category,
        status="awaiting_routing",
        is_demonstration=False,
        notes="",
    )

    route_rec = recommend_waste_route(
        collection=pseudo_collection,
        destinations=destinations,
        restricted_zones=zones,
        settings=settings,
    )

    if route_rec.recommended_destination is None or route_rec.selected_candidate is None:
        reasons.append(route_rec.decision_explanation)
        return FieldRoutingRecommendation(
            routing_status="cannot_confirm",
            fouling_review_required=fouling_flagged,
            cat3_specialist_required=cat3_flagged,
            reasons=reasons,
            dominant_category=dominant_label,
            auto_dispatched=False,
        )

    if not reasons:
        reasons.append(
            f"Within standard thresholds; matched {dominant_label} to {route_rec.recommended_destination.name}."
        )
    else:
        reasons.append(route_rec.decision_explanation)

    return FieldRoutingRecommendation(
        routing_status="flagged_for_review" if (fouling_flagged or cat3_flagged) else "advisory_ready",
        fouling_review_required=fouling_flagged,
        cat3_specialist_required=cat3_flagged,
        reasons=reasons,
        dominant_category=dominant_label,
        recommended_destination_id=route_rec.recommended_destination.id,
        recommended_destination_name=route_rec.recommended_destination.name,
        destination_is_demonstration=route_rec.recommended_destination.is_demonstration,
        estimated_distance_km=route_rec.selected_candidate.distance_km,
        estimated_duration_min=route_rec.selected_candidate.duration_min,
        routing_engine=route_rec.selected_candidate.routing_engine,
        auto_dispatched=False,
    )
