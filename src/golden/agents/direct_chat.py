from __future__ import annotations

from .base import BaseAgent
from .schema import AgentResult, IntentType


class DirectChatAgent(BaseAgent):
    """Handles free-form conversational queries — agent_정의서.md §6.6."""

    name = "DirectChatAgent"
    intent_type = IntentType.DIRECT_CHAT

    async def run(self, **kwargs) -> AgentResult:
        raise NotImplementedError("Sprint 1+: see agent_정의서.md §6.6")
