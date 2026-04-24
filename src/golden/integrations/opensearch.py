"""OpenSearch patient-result fetcher — agent_정의서.md §2.0."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

_BASE_URL = os.environ.get(
    "OPENSEARCH_BASE_URL",
    "https://api.joomed.com/opensearch",
)
_DEFAULT_GROUP_ID = 2
_MAX_RETRIES = 3
_TIMEOUT = 10.0  # seconds


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class OpenSearchError(Exception):
    """Base error for OpenSearch fetch failures."""


class PatientNotFoundError(OpenSearchError):
    """Patient ID not found in OpenSearch (HTTP 404 / no_data)."""


class OpenSearchRetryableError(OpenSearchError):
    """Transient error — caller may retry."""


# ---------------------------------------------------------------------------
# Retry predicate: retry only on transient errors, not on 404/auth
# ---------------------------------------------------------------------------

def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, OpenSearchRetryableError):
        return True
    if isinstance(exc, httpx.TransportError):
        return True
    return False


# ---------------------------------------------------------------------------
# Core HTTP helper
# ---------------------------------------------------------------------------

def _do_fetch(
    token: str,
    patient_id: str,
    group_id: int,
) -> dict[str, Any]:
    url = f"{_BASE_URL}/patient_result"
    headers = {"Authorization": f"Bearer {token}"}
    params = {"patient_id": patient_id, "group_id": group_id}

    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            response = client.get(url, headers=headers, params=params)
    except httpx.TransportError as exc:
        raise OpenSearchRetryableError(f"Network error fetching {patient_id}: {exc}") from exc

    if response.status_code == 404:
        raise PatientNotFoundError(f"Patient not found: {patient_id}")

    if response.status_code == 401:
        raise OpenSearchError("Invalid OPENSEARCH_TOKEN — check secret configuration")

    if response.status_code >= 500:
        raise OpenSearchRetryableError(
            f"OpenSearch server error {response.status_code} for {patient_id}"
        )

    if response.status_code != 200:
        raise OpenSearchError(
            f"Unexpected HTTP {response.status_code} for {patient_id}: {response.text[:200]}"
        )

    try:
        return response.json()
    except Exception as exc:
        raise OpenSearchError(f"Invalid JSON response for {patient_id}") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@retry(
    retry=retry_if_exception(_is_retryable),
    stop=stop_after_attempt(_MAX_RETRIES),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
def fetch_patient_result(
    token: str | None = None,
    patient_id: str = "",
    group_id: int = _DEFAULT_GROUP_ID,
    save_path: str | None = None,
) -> dict[str, Any]:
    """Fetch patient JSON via OpenSearch API.

    Args:
        token: Bearer token. Falls back to OPENSEARCH_TOKEN env var.
        patient_id: Patient identifier (e.g. "CN-17336-1").
        group_id: OpenSearch group_id (default 2 per §2.0).
        save_path: If given, write raw JSON to this path.

    Returns:
        Raw patient dict (not yet PII-scrubbed — call clean_patient_response).

    Raises:
        PatientNotFoundError: 404 — no_data state, do not retry.
        OpenSearchRetryableError: 5xx / network — was retried up to _MAX_RETRIES.
        OpenSearchError: auth or unexpected error.
        RuntimeError: OPENSEARCH_TOKEN missing.
    """
    resolved_token = token or os.environ.get("OPENSEARCH_TOKEN")
    if not resolved_token:
        raise RuntimeError(
            "OPENSEARCH_TOKEN env var is required but not set. "
            "Inject via environment or secret manager — never hardcode."
        )

    if not patient_id:
        raise ValueError("patient_id must not be empty")

    data = _do_fetch(resolved_token, patient_id, group_id)
    logger.debug("Fetched patient %s from OpenSearch (group_id=%d)", patient_id, group_id)

    if save_path is not None:
        Path(save_path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.debug("Saved patient %s to %s", patient_id, save_path)

    return data


def clean_patient_response(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip PII fields per configs/excluded_fields.yaml before passing to agents.

    Applies field-level drop (excluded_fields blocklist) but does NOT run
    Presidio text scrubbing — downstream agents may need unredacted clinical text.
    Use scrub_dict() from golden.guardrails if full text anonymisation is needed.
    """
    from golden.guardrails.pii_pipeline import drop_excluded_fields

    return _recursive_drop(raw)


def _recursive_drop(data: dict[str, Any]) -> dict[str, Any]:
    from golden.guardrails.pii_pipeline import drop_excluded_fields, _EXCLUDED_FIELDS

    result: dict[str, Any] = {}
    for key, value in data.items():
        if key in _EXCLUDED_FIELDS:
            continue
        if isinstance(value, dict):
            result[key] = _recursive_drop(value)
        elif isinstance(value, list):
            result[key] = [
                _recursive_drop(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            result[key] = value
    return result
