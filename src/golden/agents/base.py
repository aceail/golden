from __future__ import annotations

from abc import ABC, abstractmethod

from .schema import AgentResult


class BaseAgent(ABC):
    name: str = ""
    intent_type: str = ""

    @abstractmethod
    async def run(self, **kwargs) -> AgentResult:
        """Execute the agent's task. Subclass implements Sprint 1+."""
        raise NotImplementedError
