from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class ImagingInterpretationAgent(BaseAgent):
    """Interprets medical imaging findings — agent_정의서.md §6.9."""

    name = "ImagingInterpretationAgent"
    intent_type = IntentType.IMAGING_INTERPRETATION

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.9")
