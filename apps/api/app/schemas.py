from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


Role = Literal["doctor", "admin"]
EventType = Literal["DX", "LAB", "RX"]
RiskBand = Literal["low", "medium", "high"]
ClinicalDataQuality = Literal["raw_events", "feature_fallback", "mixed"]
ClinicalItemStatus = Literal["info", "normal", "warning"]
AssistantLanguage = Literal["tr", "en"]
AssistantTask = Literal[
    "patient_summary",
    "risk_explanation",
    "lab_summary",
    "medication_summary",
    "timeline_summary",
    "missing_data",
    "doctor_note",
]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role
    email: str


class UserOut(BaseModel):
    id: int
    email: str
    role: Role
    is_active: bool
    created_at: datetime


class EventOut(BaseModel):
    id: int
    patient_id: str
    event_time: datetime
    event_type: EventType
    code: str
    value_num: float | None = None
    value_text: str | None = None
    unit: str | None = None
    refmin: float | None = None
    refmax: float | None = None
    source: Literal["imported", "manual"]


class EventCreate(BaseModel):
    event_time: datetime
    event_type: EventType
    code: str = Field(min_length=1, max_length=128)
    value_num: float | None = None
    value_text: str | None = None
    unit: str | None = None
    refmin: float | None = None
    refmax: float | None = None


class PatientSearchItem(BaseModel):
    patient_id: str
    display_label: str | None = None
    last_seen_at: datetime | None = None
    age_years: int | None = None
    blood_type: str | None = None
    is_stale: bool


class PatientPage(BaseModel):
    items: list[PatientSearchItem]
    total: int
    limit: int
    offset: int


class PatientStats(BaseModel):
    patients_in_panel: int
    with_age: int
    with_blood_type: int
    with_imported_events: int


class PatientSummary(BaseModel):
    patient_id: str
    display_label: str | None = None
    selected_t0: datetime
    last_seen_at: datetime
    age_years: int | None = None
    blood_type: str | None = None
    is_stale: bool
    latest_predictions: list[dict[str, Any]]


class ClinicalSummaryItem(BaseModel):
    key: str
    label_tr: str
    label_en: str
    value: Any = None
    unit: str | None = None
    status: ClinicalItemStatus = "info"
    detail_tr: str | None = None
    detail_en: str | None = None


class ClinicalSummary(BaseModel):
    patient_id: str
    anchor_time: datetime
    window_days: int
    data_quality: ClinicalDataQuality
    generated_at: datetime
    diagnosis_summary: list[ClinicalSummaryItem]
    lab_summary: list[ClinicalSummaryItem]
    medication_summary: list[ClinicalSummaryItem]
    attention_items: list[ClinicalSummaryItem]


class FeatureOut(BaseModel):
    patient_id: str
    t0: datetime
    feature_version: str
    is_stale: bool
    features_json: dict[str, Any]
    updated_at: datetime


class TopFeature(BaseModel):
    feature: str
    direction: Literal["increase", "decrease", "neutral"]
    value: Any = None
    shap_value: float | None = None


class PredictionRisk(BaseModel):
    label: str
    description: str
    raw_score: float
    calibrated_risk: float
    risk_band: RiskBand
    top_features: list[TopFeature]


class PredictionRunRequest(BaseModel):
    patient_id: str
    t0: datetime | None = None


class PredictionRunResponse(BaseModel):
    patient_id: str
    t0: datetime
    model_version: str
    risks: list[PredictionRisk]


class PredictionHistoryItem(BaseModel):
    id: int
    patient_id: str
    t0: datetime
    label: str
    raw_score: float
    calibrated_risk: float
    risk_band: RiskBand
    model_version: str
    top_features_json: list[dict[str, Any]]
    created_by: str
    created_at: datetime


class AuditLogOut(BaseModel):
    id: int
    actor_user_id: int | None = None
    action: str
    patient_id: str | None = None
    entity_type: str
    entity_id: str | None = None
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    created_at: datetime


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    language: AssistantLanguage = "tr"
    task: AssistantTask | None = None


class AssistantChatResponse(BaseModel):
    patient_id: str
    answer: str
    blocked: bool = False
    sources: list[str]
    generated_at: datetime
