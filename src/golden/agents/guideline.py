from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class GuidelineAgent(BaseAgent):
    """Queries clinical guidelines via A2A JSON-RPC — agent_정의서.md §6.7."""

    name = "GuidelineAgent"
    intent_type = IntentType.GUIDELINE

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.7")
