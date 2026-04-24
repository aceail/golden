from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult


class QueryRouterAgent(BaseAgent):
    """Routes incoming queries to appropriate specialist agents — agent_정의서.md §6.1."""

    name = "QueryRouterAgent"

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.1")
