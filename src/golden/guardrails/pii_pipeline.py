"""Korean PII detection and redaction pipeline.

Combines:
1. Field-level blocklist from configs/excluded_fields.yaml
2. Presidio NLP-based entity detection
3. Korean-specific regex recognizers (SSN, phone, name patterns)
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any

import yaml
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_anonymizer import AnonymizerEngine

logger = logging.getLogger(__name__)

_EXCLUDED_FIELDS_PATH = (
    Path(__file__).parents[3] / "configs" / "excluded_fields.yaml"
)

# ---------------------------------------------------------------------------
# Korean-specific regex recognizers
# ---------------------------------------------------------------------------

_KR_SSN_RECOGNIZER = PatternRecognizer(
    supported_entity="KR_SSN",
    patterns=[
        Pattern(
            name="korean_ssn",
            regex=r"\b\d{6}-[1-4]\d{6}\b",
            score=0.95,
        )
    ],
)

_KR_PHONE_RECOGNIZER = PatternRecognizer(
    supported_entity="PHONE_NUMBER",
    patterns=[
        Pattern(
            name="korean_mobile",
            regex=r"\b01[016789]-\d{3,4}-\d{4}\b",
            score=0.9,
        ),
        Pattern(
            name="korean_landline",
            regex=r"\b0\d{1,2}-\d{3,4}-\d{4}\b",
            score=0.85,
        ),
    ],
)

_KR_NAME_RECOGNIZER = PatternRecognizer(
    supported_entity="PERSON",
    patterns=[
        Pattern(
            name="korean_name_prefix",
            # Matches patterns like "환자명: 홍길동" or "이름: 홍길동"
            regex=r"(?:환자명|이름|성명)\s*[:：]\s*[가-힣]{2,4}",
            score=0.8,
        ),
    ],
)


def _load_excluded_fields() -> set[str]:
    try:
        with open(_EXCLUDED_FIELDS_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return set(data.get("excluded_fields", []))
    except FileNotFoundError:
        logger.warning("excluded_fields.yaml not found at %s", _EXCLUDED_FIELDS_PATH)
        return set()


_EXCLUDED_FIELDS: set[str] = _load_excluded_fields()

# ---------------------------------------------------------------------------
# Engine singletons (heavy init — instantiate once)
# ---------------------------------------------------------------------------

def _build_analyzer() -> AnalyzerEngine:
    engine = AnalyzerEngine()
    engine.registry.add_recognizer(_KR_SSN_RECOGNIZER)
    engine.registry.add_recognizer(_KR_PHONE_RECOGNIZER)
    engine.registry.add_recognizer(_KR_NAME_RECOGNIZER)
    return engine


_analyzer: AnalyzerEngine | None = None
_anonymizer: AnonymizerEngine | None = None


def _get_engines() -> tuple[AnalyzerEngine, AnonymizerEngine]:
    global _analyzer, _anonymizer
    if _analyzer is None:
        _analyzer = _build_analyzer()
    if _anonymizer is None:
        _anonymizer = AnonymizerEngine()
    return _analyzer, _anonymizer


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrub_text(text: str, language: str = "en") -> str:
    """Detect and redact PII entities from a text string.

    Runs both English NLP entities and Korean regex patterns.
    Returns the anonymized string with <ENTITY_TYPE> placeholders.
    """
    if not text or not text.strip():
        return text

    analyzer, anonymizer = _get_engines()

    results = analyzer.analyze(text=text, language=language)
    if not results:
        return text

    anonymized = anonymizer.anonymize(text=text, analyzer_results=results)
    return anonymized.text


def drop_excluded_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow copy of *data* with PII/excluded keys removed.

    Keys are matched against the blocklist in configs/excluded_fields.yaml.
    Operates only on the top-level dict — call recursively for nested dicts.
    """
    return {k: v for k, v in data.items() if k not in _EXCLUDED_FIELDS}


def scrub_dict(
    data: dict[str, Any],
    *,
    drop_fields: bool = True,
    scrub_values: bool = True,
    language: str = "en",
) -> dict[str, Any]:
    """Recursively sanitize a dict.

    Args:
        data: Input dictionary (patient JSON or similar).
        drop_fields: Remove keys listed in excluded_fields.yaml.
        scrub_values: Run Presidio text scrubbing on string values.
        language: Language hint for Presidio NLP model.

    Returns:
        New dict with PII fields dropped and string values anonymized.
    """
    result: dict[str, Any] = {}
    for key, value in data.items():
        if drop_fields and key in _EXCLUDED_FIELDS:
            continue
        if isinstance(value, dict):
            result[key] = scrub_dict(
                value,
                drop_fields=drop_fields,
                scrub_values=scrub_values,
                language=language,
            )
        elif isinstance(value, list):
            result[key] = [
                scrub_dict(item, drop_fields=drop_fields, scrub_values=scrub_values, language=language)
                if isinstance(item, dict)
                else (scrub_text(item, language=language) if scrub_values and isinstance(item, str) else item)
                for item in value
            ]
        elif scrub_values and isinstance(value, str):
            result[key] = scrub_text(value, language=language)
        else:
            result[key] = value
    return result


def contains_pii(text: str, language: str = "en") -> bool:
    """Return True if *text* contains any detectable PII entity."""
    if not text or not text.strip():
        return False
    analyzer, _ = _get_engines()
    results = analyzer.analyze(text=text, language=language)
    return len(results) > 0
