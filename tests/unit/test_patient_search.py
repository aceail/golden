from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from golden.agents.patient_search import PatientSearchAgent
from golden.agents.schema import IntentType

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "pat_json"


@pytest.fixture(autouse=True)
def disable_opensearch(monkeypatch):
    monkeypatch.delenv("GOLDEN_ALLOW_OPENSEARCH_FALLBACK", raising=False)
    monkeypatch.delenv("GOLDEN_PAT_JSON_DIR", raising=False)


@pytest.fixture
def agent():
    return PatientSearchAgent()


@pytest.fixture
def pat_json_dir():
    return str(FIXTURES_DIR)


def run(coro):
    return asyncio.run(coro)


class TestPatientSearchAgent:
    def test_single_id_resolved(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-001 정보를 알려줘", pat_json_dir=pat_json_dir))
        assert result.status == "success"
        assert result.data["resolved_patient_ids"] == ["CN-TEST-001"]
        assert result.evidence

    def test_single_id_evidence_has_source_file(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-001 정보", pat_json_dir=pat_json_dir))
        assert result.status == "success"
        assert any("CN-TEST-001" in e.source_file for e in result.evidence)

    def test_multiple_ids_returns_partial(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-001과 CN-TEST-002를 비교해줘", pat_json_dir=pat_json_dir))
        assert result.status == "partial"
        assert "ambiguous_patient" in result.warnings
        assert len(result.data["resolved_patient_ids"]) == 2

    def test_no_id_returns_no_data(self, agent, pat_json_dir):
        result = run(agent.run(query="일반 질문입니다", pat_json_dir=pat_json_dir))
        assert result.status == "no_data"
        assert "no_patient_found" in result.warnings

    def test_unknown_id_returns_no_data(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-UNKNOWN-999 환자 찾아줘", pat_json_dir=pat_json_dir))
        assert result.status == "no_data"
        assert "CN-UNKNOWN-999" in result.data["not_found_ids"]

    def test_intent_type_is_patient_search(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-003 찾아줘", pat_json_dir=pat_json_dir))
        assert result.type == IntentType.PATIENT_SEARCH

    def test_does_not_return_clinical_fields(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-001 정보", pat_json_dir=pat_json_dir))
        assert "ini_nih" not in str(result.data)
        assert "clinical_information" not in str(result.data)

    def test_partial_when_one_found_one_not(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-001과 CN-GHOST-000 비교", pat_json_dir=pat_json_dir))
        assert result.status == "partial"
        assert "CN-TEST-001" in result.data["resolved_patient_ids"]
        assert "CN-GHOST-000" in result.data["not_found_ids"]

    def test_agent_name(self, agent):
        assert agent.name == "PatientSearchAgent"

    def test_needs_followup_on_success(self, agent, pat_json_dir):
        result = run(agent.run(query="CN-TEST-002 찾아줘", pat_json_dir=pat_json_dir))
        assert result.needs_followup is True
