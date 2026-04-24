from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class TimelineAnalysisAgent(BaseAgent):
    """Analyses patient clinical event timelines — agent_정의서.md §6.8."""

    name = "TimelineAnalysisAgent"
    intent_type = IntentType.TIMELINE_ANALYSIS

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.8")
