"""A2A Guideline Agent JSON-RPC client — agent_정의서.md §6.7."""
from __future__ import annotations

import os

DEFAULT_URL = "http://192.168.0.32:8006"


def send_guideline_query(query: str, patient_summary: dict | None = None) -> dict:
    """Call A2A Guideline Agent via JSON-RPC `message/send`.

    Base URL: env GUIDELINE_AGENT_URL or DEFAULT_URL.
    Accepted output modes: text/plain, application/json.
    """
    base_url = os.environ.get("GUIDELINE_AGENT_URL", DEFAULT_URL)
    raise NotImplementedError("Sprint 1: implement JSON-RPC client")
