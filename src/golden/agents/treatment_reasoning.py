from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class TreatmentReasoningAgent(BaseAgent):
    """Reasons over treatment options given patient context — agent_정의서.md §6.10."""

    name = "TreatmentReasoningAgent"
    intent_type = IntentType.TREATMENT_REASONING

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.10")
