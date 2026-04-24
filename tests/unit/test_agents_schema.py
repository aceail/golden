from __future__ import annotations

import pytest
from pydantic import ValidationError

from golden.agents import (
    AgentResult,
    AnswerComposerAgent,
    DataValidationAgent,
    DetailSearchAgent,
    DirectChatAgent,
    GuidelineAgent,
    ImagingInterpretationAgent,
    OrchestratorAgent,
    OutcomePredictionAgent,
    PatientSearchAgent,
    QueryRouterAgent,
    SimilarPatientSearchAgent,
    TimelineAnalysisAgent,
    TreatmentReasoningAgent,
)
from golden.agents.protocol import P2PMessage
from golden.agents.schema import IntentType


def test_agent_result_valid() -> None:
    result = AgentResult(
        agent="DetailSearchAgent",
        type=IntentType.DETAIL_SEARCH,
        status="success",
        answer="NIHSS score is 14",
    )
    assert result.agent == "DetailSearchAgent"
    assert result.status == "success"
    assert result.needs_followup is False


def test_agent_result_invalid_intent() -> None:
    with pytest.raises(ValidationError):
        AgentResult(
            agent="X",
            type="nonexistent_intent",  # type: ignore[arg-type]
            status="success",
            answer="",
        )


def test_p2p_message_valid() -> None:
    msg = P2PMessage(
        message_id="abc123",
        conversation_id="conv456",
        from_agent="OrchestratorAgent",
        to_agent="DetailSearchAgent",
        message_type="handoff_request",
        task="get NIHSS",
    )
    assert msg.priority == "normal"
    assert msg.deadline_ms == 15000


def test_p2p_message_invalid_type() -> None:
    with pytest.raises(ValidationError):
        P2PMessage(
            message_id="x",
            conversation_id="y",
            from_agent="A",
            to_agent="B",
            message_type="invalid_type",  # type: ignore[arg-type]
            task="t",
        )


@pytest.mark.parametrize(
    "agent_cls",
    [
        QueryRouterAgent,
        OrchestratorAgent,
        DetailSearchAgent,
        PatientSearchAgent,
        SimilarPatientSearchAgent,
        DirectChatAgent,
        GuidelineAgent,
        TimelineAnalysisAgent,
        ImagingInterpretationAgent,
        TreatmentReasoningAgent,
        OutcomePredictionAgent,
        DataValidationAgent,
        AnswerComposerAgent,
    ],
)
def test_agent_importable(agent_cls) -> None:
    assert issubclass(agent_cls, object)
    assert agent_cls.name != ""
