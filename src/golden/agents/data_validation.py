from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class DataValidationAgent(BaseAgent):
    """Validates data quality and completeness — agent_정의서.md §6.12."""

    name = "DataValidationAgent"
    intent_type = IntentType.DATA_VALIDATION

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.12")
