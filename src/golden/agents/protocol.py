from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class P2PMessage(BaseModel):
    message_id: str
    conversation_id: str
    from_agent: str
    to_agent: str
    message_type: Literal[
        "handoff_request", "handoff_response", "validation_request", "validation_response"
    ]
    task: str
    payload: dict[str, Any] = Field(default_factory=dict)
    required_output: list[str] = Field(default_factory=list)
    priority: Literal["low", "normal", "high"] = "normal"
    deadline_ms: int = 15000
