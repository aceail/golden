"""OpenSearch patient-result fetcher — agent_정의서.md §2.0."""

from __future__ import annotations

import os


def fetch_patient_result(
    token: str | None = None,
    patient_id: str = "",
    group_id: int = 2,
    save_path: str | None = None,
) -> dict:
    """Fetch patient JSON via OpenSearch.

    Sprint 1: implement retry + no_data distinction + PII pass through clean_patient_response.
    Token MUST come from env/secret manager — never hardcode.
    """
    token = token or os.environ.get("OPENSEARCH_TOKEN")
    if not token:
        raise RuntimeError("OPENSEARCH_TOKEN env var required")
    raise NotImplementedError("Sprint 1: implement OpenSearch fetch")


def clean_patient_response(raw: dict) -> dict:
    """Strip PII per configs/excluded_fields.yaml before passing to agent."""
    raise NotImplementedError("Sprint 1")
