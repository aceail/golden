from __future__ import annotations

from enum import Enum


class OrchestrationState(str, Enum):
    RECEIVED_QUERY = "received_query"
    ROUTING = "routing"
    PLAN_CREATED = "plan_created"
    AGENT_EXECUTING = "agent_executing"
    P2P_HANDOFF_REQUIRED = "p2p_handoff_required"
    HANDOFF_RESOLVED = "handoff_resolved"
    ANSWER_COMPOSING = "answer_composing"
    VALIDATING = "validating"
    COMPLETED = "completed"


class FailureState(str, Enum):
    ROUTING_FAILED = "routing_failed"
    NO_PATIENT_FOUND = "no_patient_found"
    AMBIGUOUS_PATIENT = "ambiguous_patient"
    INSUFFICIENT_DATA = "insufficient_data"
    FORBIDDEN_FIELD_REQUESTED = "forbidden_field_requested"
    AGENT_CONFLICT = "agent_conflict"
    TIMEOUT = "timeout"
    VALIDATION_FAILED = "validation_failed"
