"""OpenSearch patient-result fetcher — agent_정의서.md §2.0.

Real API: POST https://api.ai-scan.ai/data
- Payload is a filter document, not a path/query GET.
- Response is hierarchical: result.data_list[].{patient, study, series, sequence, ai_result}
- PII is stripped at **four distinct levels** (patient/study/series/sequence) plus
  case-insensitive HARD_EXCLUSION for angiography/anatomy-sensitive fields.
- Never log or persist the token; never include it in exceptions.
"""

from __future__ import annotations

import copy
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
    "https://api.ai-scan.ai/data",
)
_DEFAULT_GROUP_ID = 2  # agent_정의서.md §2.0 stroke cohort
_MAX_RETRIES = 3
_TIMEOUT = 60.0  # seconds — real backend can take ~30s on large records


# ---------------------------------------------------------------------------
# Exclusion sets — mirrors the reference opensearch.py exactly
# ---------------------------------------------------------------------------

HARD_EXCLUSION_FIELDS_CASE_INSENSITIVE: tuple[str, ...] = (
    "Angiography results",
    "Lesion Location (Vessel territory)",
    "Lesion Location (Anatomic location)",
    "ind_str",
    "TOAST",
    # Vessel-territory single-letter codes
    "ICA",
    "ICA_C",
    "MCA",
    "MCA_C",
    "ACA",
    "ACA_C",
    "PCA",
    "PCA_C",
    "BA",
    "BA_C",
    "VA",
    "VA_C",
    "SCA",
    "SCA_C",
    "AICA",
    "AICA_C",
    "PICA",
    "PICA_C",
    "L_N",
    "Cortex",
    "Cortex_C",
    "Coro",
    "Coro_C",
    "BGIC",
    "BGIC_C",
    "Thal",
    "Thal_C",
    "Mb",
    "Mb_C",
    "Pons",
    "Pons_C",
    "Medu",
    "Medu_C",
    "Cere",
    "Cere_C",
    # Angiography-derived
    "A_MCA",
    "A_MCA_c",
    "A_MCA_s",
    "A_PCA",
    "A_PCA_c",
    "A_PCA_s",
    "A_BA",
    "A_BA_c",
    "A_BA_s",
    "A_VA",
    "A_VA_c",
    "A_VA_s",
    "A_ExICA",
    "A_ExICA_c",
    "A_ExICA_s",
    "A_InICA",
    "A_InICA_c",
    "A_InICA_s",
    "A_CCA",
    "A_CCA_c",
    "A_CCA_s",
    "A_Aort",
    "A_Aort_c",
    "A_Aort_s",
    "A_n",
)

PATIENT_LEVEL_EXCLUDE_FIELDS: frozenset[str] = frozenset(
    {
        "patient_name",
        "hospital_name",
        "patient_sex",
        "patient_birth_date",
        "uploaded_at",
        "created_at",
        "modified_at",
        "public_inspection",
    }
)

STUDY_LEVEL_EXCLUDE_FIELDS: frozenset[str] = frozenset(
    {
        "patient_age",
        "institution_name",
        "manufacturer",
    }
)

SERIES_LEVEL_EXCLUDE_FIELDS: frozenset[str] = frozenset(
    {
        "body_parts",
        "manufacturer",
    }
)

SEQUENCE_LEVEL_EXCLUDE_FIELDS: frozenset[str] = frozenset(
    {
        "modifier",
        "modified_at",
        "source",
    }
)

AI_RESULT_ITEM_EXCLUDE_FIELDS: frozenset[str] = frozenset(
    {
        "proc_start_date",
        "proc_end_date",
        "process_time",
        "analyzer",
    }
)

# Additional Korean-labelled fields observed in production that leak
# hospital identity; not in the reference exclusion list, flagged here.
CLINICAL_DATA_KOREAN_EXCLUDE: frozenset[str] = frozenset(
    {
        "등록병원",  # hospital registration code
    }
)

_HARD_EXCLUSION_LOWER: frozenset[str] = frozenset(x.lower() for x in HARD_EXCLUSION_FIELDS_CASE_INSENSITIVE)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class OpenSearchError(Exception):
    """Base error for OpenSearch fetch failures."""


class PatientNotFoundError(OpenSearchError):
    """Patient ID not found (empty data_list OR explicit 404) — distinct from transient."""


class OpenSearchRetryableError(OpenSearchError):
    """Transient error (5xx, network) — caller may retry."""


# ---------------------------------------------------------------------------
# Retry predicate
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


def _build_payload(patient_id: str, group_id: int, page: int, page_size: int) -> dict[str, Any]:
    """Build the filter payload for the real API."""
    return {
        "filter": {
            "and": [
                {
                    "field": "patient_id",
                    "type": "contain",
                    "query": {"value": patient_id, "case_insensitive": True},
                }
            ]
        },
        "groups": [group_id],
        "label_topic": [],
        "page": page,
        "page_size": page_size,
        "response": "patient",
        "from_llm": True,
    }


def _do_fetch(
    token: str,
    patient_id: str,
    group_id: int,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = _build_payload(patient_id, group_id, page, page_size)

    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            response = client.post(_BASE_URL, headers=headers, json=payload)
    except httpx.TransportError as exc:
        raise OpenSearchRetryableError(f"Network error fetching {patient_id}: {exc}") from exc

    if response.status_code == 401:
        raise OpenSearchError("Invalid OPENSEARCH_TOKEN — check secret configuration")

    if response.status_code == 404:
        raise PatientNotFoundError(f"Patient not found: {patient_id}")

    if response.status_code >= 500:
        raise OpenSearchRetryableError(f"OpenSearch server error {response.status_code} for {patient_id}")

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
    page: int = 1,
    page_size: int = 1,
    save_path: str | None = None,
) -> dict[str, Any]:
    """Fetch patient JSON via the real AI-SCAN /data endpoint.

    Args:
        token: Bearer token. Falls back to OPENSEARCH_TOKEN env var.
        patient_id: Patient identifier (e.g. "CN-17336-1"); substring match, case-insensitive.
        group_id: Cohort id (default 2 = stroke per agent_정의서 §2.0).
        page, page_size: pagination of the list response.
        save_path: If given, write the CLEANED JSON there.

    Returns:
        CLEANED patient response dict (PII already stripped at all four levels).
        If no match is found, raises PatientNotFoundError.

    Raises:
        PatientNotFoundError: no_data — do not retry.
        OpenSearchRetryableError: 5xx / network — already retried _MAX_RETRIES.
        OpenSearchError: auth / unexpected error.
        RuntimeError: token missing.
        ValueError: patient_id empty.
    """
    resolved_token = token or os.environ.get("OPENSEARCH_TOKEN")
    if not resolved_token:
        raise RuntimeError(
            "OPENSEARCH_TOKEN env var is required but not set. "
            "Inject via environment or secret manager — never hardcode."
        )
    if not patient_id:
        raise ValueError("patient_id must not be empty")

    raw = _do_fetch(resolved_token, patient_id, group_id, page, page_size)
    logger.debug("Fetched patient %s from OpenSearch (group_id=%d)", patient_id, group_id)

    data_list = raw.get("result", {}).get("data_list") or []
    if not data_list:
        raise PatientNotFoundError(f"Patient not found (empty data_list): {patient_id}")

    cleaned = clean_patient_response(raw)

    if save_path is not None:
        Path(save_path).write_text(
            json.dumps(cleaned, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.debug("Saved cleaned patient %s to %s", patient_id, save_path)

    return cleaned


def clean_patient_response(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip PII at all four hierarchy levels, immutably.

    Levels:
    1. patient:  PATIENT_LEVEL_EXCLUDE_FIELDS + CLINICAL_DATA_KOREAN_EXCLUDE
    2. clinical_information[].data:  HARD_EXCLUSION (case-insensitive)
    3. study:    STUDY_LEVEL_EXCLUDE_FIELDS
    4. series:   SERIES_LEVEL_EXCLUDE_FIELDS
    5. sequence: SEQUENCE_LEVEL_EXCLUDE_FIELDS
       sequence.ai_result.*[].item: AI_RESULT_ITEM_EXCLUDE_FIELDS

    Returns a deep-copied, cleaned dict; input is never mutated.
    """
    cleaned = copy.deepcopy(raw)

    for patient in cleaned.get("result", {}).get("data_list") or []:
        for field in PATIENT_LEVEL_EXCLUDE_FIELDS:
            patient.pop(field, None)

        for ci in patient.get("clinical_information") or []:
            data = ci.get("data")
            if isinstance(data, dict):
                ci["data"] = {
                    k: v
                    for k, v in data.items()
                    if k.lower() not in _HARD_EXCLUSION_LOWER and k not in CLINICAL_DATA_KOREAN_EXCLUDE
                }

        for study in patient.get("study_list") or []:
            for field in STUDY_LEVEL_EXCLUDE_FIELDS:
                study.pop(field, None)

            for series in study.get("series_list") or []:
                for field in SERIES_LEVEL_EXCLUDE_FIELDS:
                    series.pop(field, None)

                for seq in series.get("sequence") or []:
                    for field in SEQUENCE_LEVEL_EXCLUDE_FIELDS:
                        seq.pop(field, None)

                    ai_result = seq.get("ai_result")
                    if isinstance(ai_result, dict):
                        for items in ai_result.values():
                            if isinstance(items, list):
                                for item in items:
                                    if isinstance(item, dict):
                                        for field in AI_RESULT_ITEM_EXCLUDE_FIELDS:
                                            item.pop(field, None)

    return cleaned
