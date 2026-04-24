from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class PatientSearchAgent(BaseAgent):
    """Searches for patients matching query criteria — agent_정의서.md §6.4."""

    name = "PatientSearchAgent"
    intent_type = IntentType.PATIENT_SEARCH

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.4")
