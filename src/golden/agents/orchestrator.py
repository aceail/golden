from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult


class OrchestratorAgent(BaseAgent):
    """Coordinates multi-agent execution plans — agent_정의서.md §6.2."""

    name = "OrchestratorAgent"

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.2")
