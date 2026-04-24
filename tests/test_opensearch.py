"""Tests for OpenSearch client — real AI-SCAN /data POST contract."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from golden.integrations.opensearch import (
    AI_RESULT_ITEM_EXCLUDE_FIELDS,
    HARD_EXCLUSION_FIELDS_CASE_INSENSITIVE,
    PATIENT_LEVEL_EXCLUDE_FIELDS,
    SEQUENCE_LEVEL_EXCLUDE_FIELDS,
    SERIES_LEVEL_EXCLUDE_FIELDS,
    STUDY_LEVEL_EXCLUDE_FIELDS,
    OpenSearchError,
    OpenSearchRetryableError,
    PatientNotFoundError,
    clean_patient_response,
    fetch_patient_result,
)

_BASE_URL = "https://api.ai-scan.ai/data"


def _wrap(patients: list[dict]) -> dict:
    """Wrap a list of patient dicts into the real API response envelope."""
    return {
        "status": "OK",
        "message": "",
        "result": {"search_query_id": 1, "Response": "", "data_list": patients},
    }


_PATIENT_MIN = {
    "patient_key": 1,
    "patient_id": "CN-17336-1",
    "patient_name": "홍길동",
    "hospital_name": "서울병원",
    "patient_sex": "M",
    "patient_birth_date": "1940-01-01",
    "uploaded_at": "2023-02-18",
    "created_at": "2023-02-18",
    "modified_at": "2023-02-18",
    "public_inspection": True,
    "group_key": 2,
    "hospital_code": "K",
    "clinical_information": [
        {
            "clinical_key": 11,
            "data": {
                "ini_nih": 5,
                "mrs3mo": 3,
                "tx_throm": "IA",
                "ICA": 1,  # HARD_EXCLUSION (vessel code)
                "TOAST": "LAA",  # HARD_EXCLUSION
                "등록병원": "K",  # Korean hospital field
            },
        }
    ],
    "study_list": [
        {
            "study_key": 101,
            "study_date": "2023-02-18",
            "modality": "MR",
            "patient_age": 83,  # STUDY_LEVEL
            "institution_name": "서울아산병원",  # STUDY_LEVEL
            "manufacturer": "Siemens",  # STUDY_LEVEL
            "series_list": [
                {
                    "series_key": 201,
                    "series_desc": "sDWI B-1000",
                    "modality": "MR",
                    "body_parts": "brain",  # SERIES_LEVEL
                    "manufacturer": "Siemens",  # SERIES_LEVEL
                    "sequence": [
                        {
                            "series_sequence_key": 301,
                            "name": "B1000",
                            "modifier": "x",  # SEQUENCE_LEVEL
                            "modified_at": "2023-02-18",  # SEQUENCE_LEVEL
                            "source": "auto",  # SEQUENCE_LEVEL
                            "ai_result": {
                                "JLK-DWI": [
                                    {
                                        "pk": 1584510,
                                        "model_version": "2.2.0.6",
                                        "result_data": {"volume": 2.6, "lesion": 1.0},
                                        "proc_start_date": "2023-02-18",  # AI_RESULT_ITEM
                                        "proc_end_date": "2023-02-18",  # AI_RESULT_ITEM
                                        "process_time": 12.3,  # AI_RESULT_ITEM
                                        "analyzer": "engine-v1",  # AI_RESULT_ITEM
                                    }
                                ]
                            },
                        }
                    ],
                }
            ],
        }
    ],
}


# ---------------------------------------------------------------------------
# fetch_patient_result
# ---------------------------------------------------------------------------


class TestFetchPatientResult:
    def test_raises_without_token(self, monkeypatch):
        monkeypatch.delenv("OPENSEARCH_TOKEN", raising=False)
        with pytest.raises(RuntimeError, match="OPENSEARCH_TOKEN"):
            fetch_patient_result(patient_id="CN-001")

    def test_raises_on_empty_patient_id(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        with pytest.raises(ValueError, match="patient_id"):
            fetch_patient_result(token="test-token", patient_id="")

    @respx.mock
    def test_successful_fetch_returns_cleaned(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(200, json=_wrap([_PATIENT_MIN])))

        result = fetch_patient_result(token="test-token", patient_id="CN-17336-1")

        patient = result["result"]["data_list"][0]
        assert patient["patient_id"] == "CN-17336-1"
        # PII removed at patient level
        assert "patient_name" not in patient
        assert "hospital_name" not in patient
        # But patient_key / group_key / hospital_code retained
        assert patient["hospital_code"] == "K"
        # HARD_EXCLUSION applied inside clinical_information.data
        ci_data = patient["clinical_information"][0]["data"]
        assert "ICA" not in ci_data
        assert "TOAST" not in ci_data
        assert "등록병원" not in ci_data
        assert ci_data["ini_nih"] == 5

    @respx.mock
    def test_payload_uses_post_and_correct_filter(self, monkeypatch):
        """Verify the outgoing request is a POST with the real filter payload."""
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        route = respx.post(_BASE_URL).mock(return_value=httpx.Response(200, json=_wrap([_PATIENT_MIN])))

        fetch_patient_result(token="test-token", patient_id="CN-17336-1", group_id=2)

        assert route.called
        sent = json.loads(route.calls.last.request.content)
        assert sent["groups"] == [2]
        assert sent["page"] == 1
        assert sent["page_size"] == 1
        assert sent["response"] == "patient"
        assert sent["from_llm"] is True
        filter_node = sent["filter"]["and"][0]
        assert filter_node["field"] == "patient_id"
        assert filter_node["query"]["value"] == "CN-17336-1"
        assert filter_node["query"]["case_insensitive"] is True

    @respx.mock
    def test_empty_data_list_raises_patient_not_found(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(200, json=_wrap([])))
        with pytest.raises(PatientNotFoundError, match="CN-999"):
            fetch_patient_result(token="test-token", patient_id="CN-999")

    @respx.mock
    def test_404_raises_patient_not_found(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(404))
        with pytest.raises(PatientNotFoundError, match="CN-999"):
            fetch_patient_result(token="test-token", patient_id="CN-999")

    @respx.mock
    def test_401_raises_opensearch_error(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "bad-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(401))
        with pytest.raises(OpenSearchError, match="OPENSEARCH_TOKEN"):
            fetch_patient_result(token="bad-token", patient_id="CN-001")

    @respx.mock
    def test_500_raises_retryable_error_after_retries(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(500))
        with pytest.raises(OpenSearchRetryableError):
            fetch_patient_result(token="test-token", patient_id="CN-001")

    @respx.mock
    def test_saves_cleaned_json_to_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(200, json=_wrap([_PATIENT_MIN])))
        save_path = str(tmp_path / "patient.json")
        fetch_patient_result(token="test-token", patient_id="CN-17336-1", save_path=save_path)
        saved = json.loads((tmp_path / "patient.json").read_text(encoding="utf-8"))
        assert "patient_name" not in saved["result"]["data_list"][0]

    @respx.mock
    def test_token_not_logged(self, monkeypatch, caplog):
        import logging

        monkeypatch.setenv("OPENSEARCH_TOKEN", "super-secret-tok")
        respx.post(_BASE_URL).mock(return_value=httpx.Response(200, json=_wrap([_PATIENT_MIN])))
        with caplog.at_level(logging.DEBUG):
            fetch_patient_result(token="super-secret-tok", patient_id="CN-17336-1")
        for record in caplog.records:
            assert "super-secret-tok" not in record.getMessage()


# ---------------------------------------------------------------------------
# clean_patient_response — 4-level hierarchical
# ---------------------------------------------------------------------------


class TestCleanPatientResponse:
    def test_patient_level_fields_removed(self):
        out = clean_patient_response(_wrap([_PATIENT_MIN]))
        patient = out["result"]["data_list"][0]
        for field in PATIENT_LEVEL_EXCLUDE_FIELDS:
            assert field not in patient

    def test_hard_exclusion_applied_case_insensitive(self):
        raw = _wrap(
            [
                {
                    "patient_id": "X",
                    "clinical_information": [
                        {
                            "data": {
                                "ica": 1,  # lowercase — HARD_EXCLUSION case-insensitive
                                "ICA": 2,  # same, different case
                                "ini_nih": 5,
                            }
                        }
                    ],
                    "study_list": [],
                }
            ]
        )
        out = clean_patient_response(raw)
        data = out["result"]["data_list"][0]["clinical_information"][0]["data"]
        assert "ica" not in data
        assert "ICA" not in data
        assert data["ini_nih"] == 5

    def test_study_level_fields_removed(self):
        out = clean_patient_response(_wrap([_PATIENT_MIN]))
        study = out["result"]["data_list"][0]["study_list"][0]
        for field in STUDY_LEVEL_EXCLUDE_FIELDS:
            assert field not in study

    def test_series_level_fields_removed(self):
        out = clean_patient_response(_wrap([_PATIENT_MIN]))
        series = out["result"]["data_list"][0]["study_list"][0]["series_list"][0]
        for field in SERIES_LEVEL_EXCLUDE_FIELDS:
            assert field not in series

    def test_sequence_level_fields_removed(self):
        out = clean_patient_response(_wrap([_PATIENT_MIN]))
        seq = out["result"]["data_list"][0]["study_list"][0]["series_list"][0]["sequence"][0]
        for field in SEQUENCE_LEVEL_EXCLUDE_FIELDS:
            assert field not in seq

    def test_ai_result_item_fields_removed(self):
        out = clean_patient_response(_wrap([_PATIENT_MIN]))
        item = out["result"]["data_list"][0]["study_list"][0]["series_list"][0]["sequence"][0]["ai_result"][
            "JLK-DWI"
        ][0]
        for field in AI_RESULT_ITEM_EXCLUDE_FIELDS:
            assert field not in item
        # But result_data and model_version retained
        assert item["result_data"]["volume"] == 2.6
        assert item["model_version"] == "2.2.0.6"

    def test_korean_hospital_field_removed(self):
        raw = _wrap(
            [
                {
                    "patient_id": "X",
                    "clinical_information": [{"data": {"등록병원": "K", "ini_nih": 5}}],
                    "study_list": [],
                }
            ]
        )
        out = clean_patient_response(raw)
        data = out["result"]["data_list"][0]["clinical_information"][0]["data"]
        assert "등록병원" not in data
        assert data["ini_nih"] == 5

    def test_input_not_mutated(self):
        raw = _wrap([_PATIENT_MIN])
        original_keys = set(raw["result"]["data_list"][0].keys())
        clean_patient_response(raw)
        # original still has patient_name
        assert "patient_name" in raw["result"]["data_list"][0]
        assert set(raw["result"]["data_list"][0].keys()) == original_keys

    def test_handles_none_and_missing_sections(self):
        """Some patients have null series_list or sequence — must not crash."""
        raw = _wrap(
            [
                {
                    "patient_id": "X",
                    "patient_name": "Y",
                    "clinical_information": None,
                    "study_list": [{"study_key": 1, "series_list": None, "modality": "XA"}],
                }
            ]
        )
        out = clean_patient_response(raw)
        assert "patient_name" not in out["result"]["data_list"][0]

    def test_hard_exclusion_contains_expected_fields(self):
        """Sanity check: the exported constant mirrors the reference opensearch.py."""
        expected_sample = {"TOAST", "ICA", "MCA", "A_MCA_c", "Angiography results"}
        for f in expected_sample:
            assert f in HARD_EXCLUSION_FIELDS_CASE_INSENSITIVE
