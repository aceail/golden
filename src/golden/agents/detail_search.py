from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class DetailSearchAgent(BaseAgent):
    """Retrieves detailed patient record fields — agent_정의서.md §6.3."""

    name = "DetailSearchAgent"
    intent_type = IntentType.DETAIL_SEARCH

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.3")
