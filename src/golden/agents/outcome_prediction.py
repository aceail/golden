from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class OutcomePredictionAgent(BaseAgent):
    """Predicts clinical outcomes for a patient — agent_정의서.md §6.11."""

    name = "OutcomePredictionAgent"
    intent_type = IntentType.OUTCOME_PREDICTION

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.11")
