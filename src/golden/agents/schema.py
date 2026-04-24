from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class IntentType(StrEnum):
    DETAIL_SEARCH = "detail_search"
    PATIENT_SEARCH = "patient_search"
    SIMILAR_PATIENT_SEARCH = "similar_patient_search"
    DIRECT_CHAT = "direct_chat"
    GUIDELINE = "guideline"
    TIMELINE_ANALYSIS = "timeline_analysis"
    IMAGING_INTERPRETATION = "imaging_interpretation"
    TREATMENT_REASONING = "treatment_reasoning"
    OUTCOME_PREDICTION = "outcome_prediction"
    DATA_VALIDATION = "data_validation"


class Evidence(BaseModel):
    source_file: str
    json_path: str | None = None
    value: Any = None
    doc_id: str | None = None


class AgentResult(BaseModel):
    """Unified specialist output schema — agent_정의서.md §10."""

    agent: str
    type: IntentType
    status: Literal["success", "partial", "no_data", "error"]
    answer: str
    data: dict = Field(default_factory=dict)
    evidence: list[Evidence] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    needs_followup: bool = False
