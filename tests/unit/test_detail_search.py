from __future__ import annotations

from pathlib import Path

import pytest

from golden.agents.detail_search import DetailSearchAgent
from golden.agents.schema import IntentType

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "pat_json"


@pytest.fixture
def agent():
    return DetailSearchAgent()


@pytest.fixture
def pat_json_dir():
    return str(FIXTURES_DIR)


class TestDetailSearchAgent:
    def test_initial_nihss_success(self, agent, pat_json_dir):
        result = pytest.importorskip("asyncio").run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="CN-TEST-001 환자의 초기 NIHSS는?",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "success"
        assert "12" in result.answer
        assert result.evidence

    def test_evidence_has_valid_json_path(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(patient_id="CN-TEST-001", field_query="초기 NIHSS", pat_json_dir=pat_json_dir)
        )
        assert result.status == "success"
        assert any(e.json_path for e in result.evidence)

    def test_intent_type_is_detail_search(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(patient_id="CN-TEST-001", field_query="퇴원 mRS", pat_json_dir=pat_json_dir)
        )
        assert result.type == IntentType.DETAIL_SEARCH

    def test_unknown_patient_returns_no_data(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(patient_id="CN-UNKNOWN-999", field_query="초기 NIHSS", pat_json_dir=pat_json_dir)
        )
        assert result.status == "no_data"
        assert "CN-UNKNOWN-999" in result.answer

    def test_tici_values_extracted(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="IA 시작 및 종료 시각과 TICI 변화",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "success"
        assert result.evidence

    def test_pii_field_refused(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="patient_name 알려줘",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "partial"
        assert any("patient_name" in w or "Forbidden" in w for w in result.warnings)

    def test_hospital_name_pii_refused(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="hospital_name이 뭐야?",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "partial"
        assert result.warnings

    def test_dwi_imaging_ai_query(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="DWI volume 결과를 알려줘",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "success"
        assert "JLK-DWI" in result.data

    def test_discharge_mrs_value(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(patient_id="CN-TEST-001", field_query="퇴원 mRS는?", pat_json_dir=pat_json_dir)
        )
        assert result.status == "success"
        assert "2" in result.answer

    def test_three_month_mrs(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(patient_id="CN-TEST-001", field_query="3개월 mRS 알려줘", pat_json_dir=pat_json_dir)
        )
        assert result.status == "success"
        assert result.data.get("three_month_mrs") == 2

    def test_agent_name(self, agent):
        assert agent.name == "DetailSearchAgent"

    def test_unrecognized_query_returns_no_data(self, agent, pat_json_dir):
        import asyncio

        result = asyncio.run(
            agent.run(
                patient_id="CN-TEST-001",
                field_query="외계어 쿼리 qwerty12345",
                pat_json_dir=pat_json_dir,
            )
        )
        assert result.status == "no_data"
