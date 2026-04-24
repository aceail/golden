from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class SimilarPatientSearchAgent(BaseAgent):
    """Finds clinically similar patients using embeddings — agent_정의서.md §6.5."""

    name = "SimilarPatientSearchAgent"
    intent_type = IntentType.SIMILAR_PATIENT_SEARCH

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.5")
