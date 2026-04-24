from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from golden.agents.schema import IntentType

DEFAULT_PAT_JSON_DIR = Path("pat_json")


@dataclass
class PatientRecord:
    patient_id: str
    source_file: str
    raw: dict = field(default_factory=dict)


@dataclass
class Question:
    patient_id: str
    question: str
    intent_type: IntentType

    @classmethod
    def from_dict(cls, row: dict, index: int) -> Question:
        for key in ("patient_id", "question", "type"):
            if key not in row:
                keys = list(row.keys())
                raise ValueError(f"Question row {index}: missing required field '{key}'. Got keys: {keys}")
        try:
            intent = IntentType(row["type"])
        except ValueError as err:
            valid = [e.value for e in IntentType]
            raise ValueError(
                f"Question row {index}: unknown type '{row['type']}'. Valid types: {valid}"
            ) from err
        return cls(patient_id=row["patient_id"], question=row["question"], intent_type=intent)


def _resolve_pat_json_dir(pat_json_dir: Path | str | None) -> Path:
    if pat_json_dir is not None:
        return Path(pat_json_dir)
    env_val = os.environ.get("GOLDEN_PAT_JSON_DIR")
    if env_val:
        return Path(env_val)
    return DEFAULT_PAT_JSON_DIR


def load_patient(
    patient_id: str,
    pat_json_dir: Path | str | None = None,
) -> PatientRecord | None:
    """Load a patient JSON from local dir, with optional OpenSearch fallback.

    Returns None if the patient is not found and fallback is disabled.
    """
    resolved_dir = _resolve_pat_json_dir(pat_json_dir)
    local_path = resolved_dir / f"{patient_id}.json"

    if local_path.exists():
        raw = json.loads(local_path.read_text(encoding="utf-8"))
        return PatientRecord(patient_id=patient_id, source_file=str(local_path), raw=raw)

    if os.environ.get("GOLDEN_ALLOW_OPENSEARCH_FALLBACK") == "1":
        from golden.integrations.opensearch import clean_patient_response, fetch_patient_result

        raw = fetch_patient_result(patient_id=patient_id)
        cleaned = clean_patient_response(raw)
        return PatientRecord(patient_id=patient_id, source_file=f"opensearch:{patient_id}", raw=cleaned)

    return None


def load_question_set(path: Path | str) -> list[Question]:
    """Parse a question-set JSON file and return validated Question objects."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Question set file not found: {path}")

    raw_list = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_list, list):
        raise ValueError(f"Question set must be a JSON array, got {type(raw_list).__name__}")

    questions: list[Question] = []
    for i, row in enumerate(raw_list):
        if not isinstance(row, dict):
            raise ValueError(f"Question row {i}: expected dict, got {type(row).__name__}")
        questions.append(Question.from_dict(row, index=i))

    return questions
