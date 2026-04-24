"""Tests for OpenSearch client — Task #4."""

from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch

import httpx
import pytest
import respx

from golden.integrations.opensearch import (
    PatientNotFoundError,
    OpenSearchError,
    OpenSearchRetryableError,
    clean_patient_response,
    fetch_patient_result,
)

_BASE_URL = "https://api.joomed.com/opensearch"
_PATIENT_URL = f"{_BASE_URL}/patient_result"

_SAMPLE_PATIENT = {
    "patient_name": "홍길동",
    "patient_id": "CN-001",
    "hospital_name": "서울병원",
    "nihss_score": 8,
    "result": {"data": "ok"},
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
    def test_successful_fetch(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.get(_PATIENT_URL).mock(
            return_value=httpx.Response(200, json=_SAMPLE_PATIENT)
        )
        result = fetch_patient_result(token="test-token", patient_id="CN-001")
        assert result["patient_id"] == "CN-001"
        assert result["nihss_score"] == 8

    @respx.mock
    def test_404_raises_patient_not_found(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.get(_PATIENT_URL).mock(return_value=httpx.Response(404))
        with pytest.raises(PatientNotFoundError, match="CN-999"):
            fetch_patient_result(token="test-token", patient_id="CN-999")

    @respx.mock
    def test_401_raises_opensearch_error(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "bad-token")
        respx.get(_PATIENT_URL).mock(return_value=httpx.Response(401))
        with pytest.raises(OpenSearchError, match="OPENSEARCH_TOKEN"):
            fetch_patient_result(token="bad-token", patient_id="CN-001")

    @respx.mock
    def test_500_raises_retryable_error_after_retries(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.get(_PATIENT_URL).mock(return_value=httpx.Response(500))
        with pytest.raises(OpenSearchRetryableError):
            # tenacity will retry 3 times then reraise
            fetch_patient_result(token="test-token", patient_id="CN-001")

    @respx.mock
    def test_saves_to_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_TOKEN", "test-token")
        respx.get(_PATIENT_URL).mock(
            return_value=httpx.Response(200, json=_SAMPLE_PATIENT)
        )
        save_path = str(tmp_path / "patient.json")
        fetch_patient_result(token="test-token", patient_id="CN-001", save_path=save_path)
        saved = json.loads((tmp_path / "patient.json").read_text())
        assert saved["patient_id"] == "CN-001"

    @respx.mock
    def test_token_not_logged(self, monkeypatch, caplog):
        """Token must never appear in logs."""
        import logging
        monkeypatch.setenv("OPENSEARCH_TOKEN", "super-secret-tok")
        respx.get(_PATIENT_URL).mock(
            return_value=httpx.Response(200, json=_SAMPLE_PATIENT)
        )
        with caplog.at_level(logging.DEBUG):
            fetch_patient_result(token="super-secret-tok", patient_id="CN-001")
        for record in caplog.records:
            assert "super-secret-tok" not in record.getMessage()


# ---------------------------------------------------------------------------
# clean_patient_response
# ---------------------------------------------------------------------------

class TestCleanPatientResponse:
    def test_removes_pii_fields(self):
        result = clean_patient_response(_SAMPLE_PATIENT)
        assert "patient_name" not in result
        assert "hospital_name" not in result

    def test_keeps_clinical_fields(self):
        result = clean_patient_response(_SAMPLE_PATIENT)
        assert result["patient_id"] == "CN-001"
        assert result["nihss_score"] == 8

    def test_recursive_nested_removal(self):
        data = {
            "patient_id": "CN-001",
            "nested": {"patient_name": "홍길동", "score": 5},
        }
        result = clean_patient_response(data)
        assert "patient_name" not in result["nested"]
        assert result["nested"]["score"] == 5

    def test_list_of_dicts(self):
        data = {
            "records": [
                {"patient_name": "A", "score": 1},
                {"hospital_name": "B", "score": 2},
            ]
        }
        result = clean_patient_response(data)
        for rec in result["records"]:
            assert "patient_name" not in rec
            assert "hospital_name" not in rec
