from __future__ import annotations

from pathlib import Path

import pytest

from golden.agents.schema import IntentType
from golden.rag.patient_loader import load_patient, load_question_set

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
PAT_JSON_DIR = FIXTURES_DIR / "pat_json"
QUESTION_SET_PATH = FIXTURES_DIR / "patient_questions_sample.json"

ALL_INTENT_TYPES = set(IntentType)


@pytest.fixture(autouse=True)
def disable_opensearch_fallback(monkeypatch):
    monkeypatch.delenv("GOLDEN_ALLOW_OPENSEARCH_FALLBACK", raising=False)
    monkeypatch.delenv("GOLDEN_PAT_JSON_DIR", raising=False)


class TestLoadPatient:
    def test_load_cn_test_001_by_explicit_dir(self):
        record = load_patient("CN-TEST-001", pat_json_dir=PAT_JSON_DIR)
        assert record is not None
        assert record.patient_id == "CN-TEST-001"
        assert "CN-TEST-001" in record.source_file

    def test_record_has_required_structure(self):
        record = load_patient("CN-TEST-001", pat_json_dir=PAT_JSON_DIR)
        assert record is not None
        data_list = record.raw["result"]["data_list"]
        assert len(data_list) >= 1
        entry = data_list[0]
        assert entry["patient_id"] == "CN-TEST-001"
        assert "clinical_information" in entry
        assert "study_list" in entry
        # Real schema nests series/sequence inside study_list[].series_list[].sequence[]
        assert entry["study_list"]
        assert "series_list" in entry["study_list"][0]
        assert "sequence" in entry["study_list"][0]["series_list"][0]

    def test_record_has_clinical_data_fields(self):
        record = load_patient("CN-TEST-001", pat_json_dir=PAT_JSON_DIR)
        assert record is not None
        clin_data = record.raw["result"]["data_list"][0]["clinical_information"][0]["data"]
        # Real API field names (see agent_정의서 §6.3 + observed schema)
        assert "ini_nih" in clin_data
        assert "dis_mrs" in clin_data
        assert "mrs3mo" in clin_data
        assert "post_evt_state" in clin_data

    def test_record_has_ai_result(self):
        record = load_patient("CN-TEST-001", pat_json_dir=PAT_JSON_DIR)
        assert record is not None
        study = record.raw["result"]["data_list"][0]["study_list"][0]
        series = study["series_list"][0]
        sequence = series["sequence"][0]
        assert "ai_result" in sequence
        # ai_result is dict keyed by model name (JLK-DWI, JLK-ICH, etc.)
        assert isinstance(sequence["ai_result"], dict)

    def test_envelope_is_post_response_shape(self):
        """Fixture mirrors production envelope: status/message/result."""
        record = load_patient("CN-TEST-001", pat_json_dir=PAT_JSON_DIR)
        assert record is not None
        assert record.raw.get("status") == "OK"
        assert "result" in record.raw
        assert "data_list" in record.raw["result"]

    def test_unknown_patient_returns_none(self):
        record = load_patient("CN-DOES-NOT-EXIST", pat_json_dir=PAT_JSON_DIR)
        assert record is None

    def test_env_var_override(self, monkeypatch):
        monkeypatch.setenv("GOLDEN_PAT_JSON_DIR", str(PAT_JSON_DIR))
        record = load_patient("CN-TEST-002")
        assert record is not None
        assert record.patient_id == "CN-TEST-002"

    def test_all_five_fixtures_loadable(self):
        for pid in ["CN-TEST-001", "CN-TEST-002", "CN-TEST-003", "CN-TEST-004", "CN-TEST-005"]:
            record = load_patient(pid, pat_json_dir=PAT_JSON_DIR)
            assert record is not None, f"{pid} should be loadable"
            assert record.patient_id == pid


class TestLoadQuestionSet:
    def test_loads_30_questions(self):
        questions = load_question_set(QUESTION_SET_PATH)
        assert len(questions) == 32

    def test_all_10_intent_types_represented(self):
        questions = load_question_set(QUESTION_SET_PATH)
        found_types = {q.intent_type for q in questions}
        assert found_types == ALL_INTENT_TYPES

    def test_each_intent_type_has_at_least_3(self):
        questions = load_question_set(QUESTION_SET_PATH)
        from collections import Counter

        counts = Counter(q.intent_type for q in questions)
        for intent in IntentType:
            assert counts[intent] >= 3, f"{intent} has only {counts[intent]} questions (need ≥3)"

    def test_question_fields_populated(self):
        questions = load_question_set(QUESTION_SET_PATH)
        for q in questions:
            assert q.patient_id
            assert q.question
            assert isinstance(q.intent_type, IntentType)

    def test_invalid_type_raises_value_error(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text('[{"patient_id": "X", "question": "Q?", "type": "invalid_type"}]')
        with pytest.raises(ValueError, match="unknown type"):
            load_question_set(bad)

    def test_missing_field_raises_value_error(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text('[{"patient_id": "X", "question": "Q?"}]')
        with pytest.raises(ValueError, match="missing required field"):
            load_question_set(bad)

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            load_question_set("/nonexistent/path/questions.json")

    def test_non_list_json_raises(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text('{"key": "not a list"}')
        with pytest.raises(ValueError, match="JSON array"):
            load_question_set(bad)
