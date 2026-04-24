from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult


class AnswerComposerAgent(BaseAgent):
    """Composes final user-facing answers from specialist results — agent_정의서.md §6.13."""

    name = "AnswerComposerAgent"

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.13")
