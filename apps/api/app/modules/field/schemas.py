"""Pydantic schemas for Stage 6 Field Operations PWA & Gemini Vision integration."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

CityId = Literal["mumbai", "jaipur"]
LocationSource = Literal["LIVE", "MANUALLY CONFIRMED", "UNAVAILABLE"]
AiStatus = Literal["completed", "unavailable", "failed", "unclear_image", "pending"]
DataLabel = Literal["LIVE", "AI ESTIMATE", "MANUALLY CONFIRMED", "SIMULATED", "UNAVAILABLE"]


class WasteComposition(BaseModel):
    """Estimated percentage breakdown across TideLoop waste categories."""

    cat_1_rigid_plastics_pct: float = Field(ge=0.0, le=100.0)
    cat_2_flexible_plastics_pct: float = Field(ge=0.0, le=100.0)
    cat_3_mlp_wrappers_pct: float = Field(ge=0.0, le=100.0)
    mud_algae_fouling_pct: float = Field(ge=0.0, le=100.0)
    other_unclassifiable_pct: float = Field(ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_reasonable_sum(self) -> "WasteComposition":
        total = (
            self.cat_1_rigid_plastics_pct
            + self.cat_2_flexible_plastics_pct
            + self.cat_3_mlp_wrappers_pct
            + self.mud_algae_fouling_pct
            + self.other_unclassifiable_pct
        )
        if total <= 0 or total > 105.0:
            raise ValueError(
                f"Estimated category percentages must sum to roughly 100% (got {total:.1f}%)."
            )
        return self


class GeminiWasteAnalysis(BaseModel):
    """Structured Gemini Vision output (or explicit unavailability state)."""

    status: AiStatus
    data_label: Literal["AI ESTIMATE", "UNAVAILABLE"]
    provider: str | None = None
    model: str | None = None
    analyzed_at: str | None = None
    detected_categories: list[str] = []
    estimated_composition: WasteComposition | None = None
    visual_observations: list[str] = []
    fouling_estimate_note: str | None = None
    confidence_or_uncertainty: str | None = None
    image_quality_warnings: list[str] = []
    retake_recommended: bool = False
    disclaimer: str = (
        "AI visual estimate only — not a laboratory measurement, certified composition, "
        "or physical waste weight."
    )
    error_detail: str | None = None


class WorkerConfirmationPayload(BaseModel):
    """Field worker review confirming or correcting AI waste estimates."""

    cat_1_rigid_plastics_pct: float = Field(ge=0.0, le=100.0)
    cat_2_flexible_plastics_pct: float = Field(ge=0.0, le=100.0)
    cat_3_mlp_wrappers_pct: float = Field(ge=0.0, le=100.0)
    mud_algae_fouling_pct: float = Field(ge=0.0, le=100.0)
    other_unclassifiable_pct: float = Field(ge=0.0, le=100.0)
    correction_note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_sum(self) -> "WorkerConfirmationPayload":
        total = (
            self.cat_1_rigid_plastics_pct
            + self.cat_2_flexible_plastics_pct
            + self.cat_3_mlp_wrappers_pct
            + self.mud_algae_fouling_pct
            + self.other_unclassifiable_pct
        )
        if abs(total - 100.0) > 2.0:
            raise ValueError(
                f"Worker-confirmed composition must sum to 100% (±2%), got {total:.1f}%."
            )
        return self


class WorkerConfirmedClassification(BaseModel):
    """Persisted worker-confirmed waste classification."""

    data_label: Literal["MANUALLY CONFIRMED"] = "MANUALLY CONFIRMED"
    composition: WasteComposition
    correction_note: str = ""
    confirmed_at: str


class FieldRoutingRecommendation(BaseModel):
    """Operational waste routing advisory linked to Stage 5 GIS destinations."""

    routing_status: Literal["advisory_ready", "flagged_for_review", "cannot_confirm"]
    fouling_review_required: bool
    cat3_specialist_required: bool
    reasons: list[str]
    dominant_category: str | None = None
    recommended_destination_id: str | None = None
    recommended_destination_name: str | None = None
    destination_is_demonstration: bool | None = None
    estimated_distance_km: float | None = None
    estimated_duration_min: float | None = None
    routing_engine: str | None = None
    auto_dispatched: bool = False
    compliance_disclaimer: str = (
        "Operational routing guidance only — thresholds do not prove regulatory compliance, "
        "and no vehicle dispatch or facility booking has occurred."
    )


class LocationSnapshot(BaseModel):
    """GPS metadata with explicit provenance label."""

    latitude: float | None = None
    longitude: float | None = None
    accuracy_m: float | None = None
    location_source: LocationSource


class FieldSubmissionView(BaseModel):
    """Complete field submission payload consumed by Mobile PWA and Desktop Command Centre."""

    id: str
    client_submission_token: str | None = None
    city: CityId
    boom_id: str | None = None
    worker_note: str
    image_url: str
    image_mime_type: str
    image_size_bytes: int
    captured_at: str
    location: LocationSnapshot
    ai_analysis: GeminiWasteAnalysis
    worker_confirmed: bool
    worker_classification: WorkerConfirmedClassification | None = None
    routing_recommendation: FieldRoutingRecommendation
    fouling_alert: bool
    cat3_alert: bool
    submission_status: str
    duplicate_submission_prevented: bool = False
    created_at: str
    updated_at: str


class FieldOperationsStats(BaseModel):
    """Desktop Command Centre metrics computed strictly from real field submissions."""

    total_submissions: int
    pending_confirmations: int
    ai_completed: int
    ai_unavailable_or_failed: int
    location_enabled: int
    fouling_alerts: int
    cat3_alerts: int
    recent_submissions: list[FieldSubmissionView]
