"""Pydantic schemas for Stage 8 EPR Digital Ledger & Waste Traceability."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

CityId = Literal["mumbai", "jaipur"]
CollectionSource = Literal["field_submission", "boom", "manual_entry"]
LocationSource = Literal["LIVE", "MANUALLY CONFIRMED", "UNAVAILABLE"]
ProcessingStatus = Literal[
    "COLLECTED",
    "WEIGHED",
    "CLASSIFIED",
    "ROUTED",
    "RECEIVED",
    "PROCESSED",
]
ExportScope = Literal[
    "all_batches",
    "weighed_batches",
    "unweighed_batches",
    "category_breakdown",
    "processing_status",
    "audit_history",
]


class EprMaterialClassification(BaseModel):
    """Confirmed or manually entered waste category percentages."""

    cat_1_rigid_pct: float = Field(ge=0.0, le=100.0)
    cat_2_flexible_pct: float = Field(ge=0.0, le=100.0)
    cat_3_multilayer_pct: float = Field(ge=0.0, le=100.0)
    contaminated_pct: float = Field(ge=0.0, le=100.0)
    other_unclassified_pct: float = Field(ge=0.0, le=100.0)
    classification_provenance: Literal["MANUALLY CONFIRMED", "MANUAL ENTRY"] = "MANUAL ENTRY"

    @model_validator(mode="after")
    def check_total(self) -> "EprMaterialClassification":
        total = (
            self.cat_1_rigid_pct
            + self.cat_2_flexible_pct
            + self.cat_3_multilayer_pct
            + self.contaminated_pct
            + self.other_unclassified_pct
        )
        if abs(total - 100.0) > 2.0:
            raise ValueError(
                f"Material category percentages must sum to 100% (±2%), got {total:.1f}%."
            )
        return self


class EprAiEstimateSnapshot(BaseModel):
    """Separated Gemini AI estimate snapshot (never treated as measured weight)."""

    data_label: Literal["AI ESTIMATE"] = "AI ESTIMATE"
    model: str | None = None
    analyzed_at: str | None = None
    cat_1_rigid_pct: float
    cat_2_flexible_pct: float
    cat_3_multilayer_pct: float
    fouling_pct: float
    other_pct: float
    disclaimer: str = (
        "AI visual estimate only — NOT certified composition and NOT physical weight."
    )


class EprWeightRecordView(BaseModel):
    """Actual weighbridge or scale measurement record."""

    id: str
    batch_id: str
    weight_kg: float
    measurement_method: str
    measured_at: str
    operator_confirmation: str | None = None
    evidence_attachment: str | None = None
    is_correction: bool = False
    provenance: Literal["MEASURED"] = "MEASURED"
    created_at: str


class EprWeightCreatePayload(BaseModel):
    """Authorized manual weighbridge measurement entry."""

    weight_kg: float = Field(gt=0.0, le=50000.0)
    measurement_method: str = Field(min_length=2, max_length=64)
    measured_at: str | None = None
    operator_confirmation: str | None = Field(default=None, max_length=120)
    evidence_attachment: str | None = Field(default=None, max_length=255)


class EprBatchCreatePayload(BaseModel):
    """Create a unique EPR traceability batch record."""

    client_batch_token: str | None = Field(default=None, max_length=128)
    city: CityId = "mumbai"
    collection_timestamp: str | None = None
    collection_location: str = Field(min_length=2, max_length=200)
    gps_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    gps_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    location_source: LocationSource = "UNAVAILABLE"
    collection_source: CollectionSource = "manual_entry"
    boom_id: str | None = Field(default=None, max_length=32)
    material_categories: EprMaterialClassification
    contamination_notes: str = Field(default="", max_length=500)
    destination_id: str | None = Field(default=None, max_length=64)
    initial_weight: EprWeightCreatePayload | None = None
    actor: str | None = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=500)
    is_demonstration: bool = False


class EprBatchFromFieldPayload(BaseModel):
    """Create an EPR batch from a worker-confirmed Stage 6 field submission."""

    collection_location: str | None = Field(default=None, max_length=200)
    destination_id: str | None = Field(default=None, max_length=64)
    initial_weight: EprWeightCreatePayload | None = None
    actor: str | None = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=500)


class EprProcessingUpdatePayload(BaseModel):
    """Advance processing journey or assign a configured facility."""

    processing_status: ProcessingStatus
    destination_id: str | None = Field(default=None, max_length=64)
    dispatch_timestamp: str | None = None
    receipt_confirmed_at: str | None = None
    processed_weight_kg: float | None = Field(default=None, gt=0.0, le=50000.0)
    processing_notes: str = Field(default="", max_length=1000)
    evidence_document: str | None = Field(default=None, max_length=255)
    actor: str | None = Field(default=None, max_length=120)


class EprBatchCorrectionPayload(BaseModel):
    """Append-only correction event without rewriting historical ledger entries."""

    correction_reason: str = Field(min_length=3, max_length=500)
    material_categories: EprMaterialClassification | None = None
    weight_correction: EprWeightCreatePayload | None = None
    destination_id: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=500)
    actor: str | None = Field(default=None, max_length=120)


class EprFacilityCreatePayload(BaseModel):
    """Register a processing facility (verified only when explicitly confirmed)."""

    name: str = Field(min_length=2, max_length=180)
    city: CityId
    facility_type: Literal["pwd_bitumen_plant", "paver_block_unit", "cement_coprocessing"] = (
        "pwd_bitumen_plant"
    )
    accepted_categories: list[str] = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    is_verified: bool = False
    notes: str = Field(default="", max_length=500)


class EprFacilityView(BaseModel):
    """Configured processing facility with explicit verification status."""

    id: str
    city: CityId
    name: str
    facility_type: str
    accepted_categories: list[str]
    lat: float
    lng: float
    operational: bool
    verification_status: Literal["VERIFIED", "UNVERIFIED"]
    is_demonstration: bool
    notes: str


class EprLedgerEventView(BaseModel):
    """Single SHA-256 chained audit ledger entry."""

    seq: int
    id: str
    batch_id: str
    event_type: str
    actor: str | None = None
    payload_json: str
    previous_hash: str
    event_hash: str
    event_timestamp: str


class EprLedgerVerificationResult(BaseModel):
    """Result of recomputing and verifying the entire SHA-256 hash chain."""

    integrity_status: Literal["VALID", "TAMPER_DETECTED", "EMPTY"]
    total_records_checked: int
    valid_records: int
    invalid_records: int
    corrupted_event_ids: list[str]
    verified_at: str
    summary: str
    security_disclaimer: str = (
        "SHA-256 hash chaining is tamper-evident for detecting post-hoc modifications or deletions "
        "of historical rows, not an absolute guarantee against a privileged database administrator "
        "altering the entire database and recomputing all hashes."
    )


class EprBatchView(BaseModel):
    """Complete EPR waste traceability batch record."""

    id: str
    city: CityId
    collection_timestamp: str
    collection_location: str
    gps_lat: float | None = None
    gps_lng: float | None = None
    location_source: str
    collection_source: str
    field_submission_id: str | None = None
    boom_id: str | None = None
    ai_estimates: EprAiEstimateSnapshot | None = None
    material_categories: EprMaterialClassification
    contamination_notes: str
    measured_weight_kg: float | None = None
    measurement_status: Literal["WEIGHED", "NOT WEIGHED"]
    weight_measurement_method: str | None = None
    weight_measured_at: str | None = None
    weight_operator: str | None = None
    weight_evidence_ref: str | None = None
    destination_id: str | None = None
    destination_name: str | None = None
    facility_verification_status: Literal["VERIFIED", "UNVERIFIED", "UNASSIGNED"]
    processing_status: ProcessingStatus
    dispatch_timestamp: str | None = None
    receipt_confirmed_at: str | None = None
    processed_weight_kg: float | None = None
    processing_notes: str
    evidence_documents: list[str]
    is_demonstration: bool
    notes: str
    duplicate_prevented: bool = False
    created_at: str
    updated_at: str
    weight_records: list[EprWeightRecordView] = []
    ledger_events: list[EprLedgerEventView] = []


class EprDashboardStats(BaseModel):
    """Real database-backed EPR Ledger metrics (measured tonnage strictly separated from estimates)."""

    total_batches: int
    total_actually_weighed_kg: float
    cat_1_weighed_kg: float
    cat_2_weighed_kg: float
    cat_3_weighed_kg: float
    unweighed_batches: int
    processing_pending: int
    processing_completed: int
    verified_destination_count: int
    ledger_integrity: EprLedgerVerificationResult
    compliance_disclaimer: str = (
        "Internal waste traceability and audit ledger only. Does not claim CPCB integration "
        "or issue legally recognized EPR credits."
    )


class EprLedgerOverviewResponse(BaseModel):
    """Combined EPR Ledger dashboard response."""

    stats: EprDashboardStats
    batches: list[EprBatchView]
    facilities: list[EprFacilityView]
