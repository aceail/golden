from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from golden.agents.pipeline import run_query

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
PAT_JSON_DIR = str(FIXTURES_DIR / "pat_json")
QUESTION_SET = FIXTURES_DIR / "patient_questions_sample.json"

_VALID_STATUSES = {"success", "partial", "no_data"}


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def disable_opensearch(monkeypatch):
    monkeypatch.delenv("GOLDEN_ALLOW_OPENSEARCH_FALLBACK", raising=False)
    monkeypatch.delenv("GOLDEN_PAT_JSON_DIR", raising=False)


@pytest.fixture
def questions():
    return json.loads(QUESTION_SET.read_text())


class TestPipelineDetailSearch:
    def test_nihss_query_returns_valid_status(self):
        result = run(run_query("CN-TEST-001 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        assert result.status in _VALID_STATUSES

    def test_nihss_query_has_answer_section(self):
        result = run(run_query("CN-TEST-001 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        assert "## 답변" in result.answer

    def test_nihss_query_has_evidence_section(self):
        result = run(run_query("CN-TEST-001 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        assert "## 근거" in result.answer

    def test_nihss_query_evidence_non_empty(self):
        result = run(run_query("CN-TEST-001 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        assert result.evidence, "evidence list should be non-empty for detail_search on known patient"

    def test_nihss_query_evidence_has_json_path(self):
        result = run(run_query("CN-TEST-001 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        paths = [e.json_path for e in result.evidence if e.json_path]
        assert paths, "at least one evidence item must have a json_path"

    def test_answer_contains_agents_used_section(self):
        result = run(run_query("CN-TEST-001 퇴원 mRS는?", pat_json_dir=PAT_JSON_DIR))
        assert "## 사용 Agent" in result.answer

    def test_answer_contains_limitation_section(self):
        result = run(run_query("CN-TEST-001 퇴원 mRS는?", pat_json_dir=PAT_JSON_DIR))
        assert "## 제한" in result.answer

    def test_answer_contains_followup_section(self):
        result = run(run_query("CN-TEST-001 퇴원 mRS는?", pat_json_dir=PAT_JSON_DIR))
        assert "## 관련 질문" in result.answer


class TestPipelinePatientSearch:
    def test_patient_search_resolves_fixture(self):
        result = run(run_query("CN-TEST-001 찾아줘", pat_json_dir=PAT_JSON_DIR))
        assert result.status in _VALID_STATUSES

    def test_patient_search_evidence_has_source_file(self):
        result = run(run_query("CN-TEST-001 환자 찾아줘", pat_json_dir=PAT_JSON_DIR))
        if result.evidence:
            assert any("CN-TEST-001" in (e.source_file or "") for e in result.evidence)

    def test_patient_search_answer_has_sections(self):
        result = run(run_query("CN-TEST-003 찾아줘", pat_json_dir=PAT_JSON_DIR))
        assert "## 답변" in result.answer


class TestPipelineHallucinationCheck:
    @pytest.mark.parametrize(
        "fake_id",
        [
            "CN-FAKE-001",
            "CN-FAKE-002",
            "CN-FAKE-003",
            "CN-FAKE-004",
            "CN-FAKE-005",
            "CN-GHOST-001",
            "CN-GHOST-002",
            "CN-GHOST-003",
            "CN-GHOST-004",
            "CN-GHOST-005",
        ],
    )
    def test_unknown_patient_returns_no_data(self, fake_id):
        result = run(run_query(f"{fake_id} 환자의 초기 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        assert result.status == "no_data", (
            f"Unknown patient {fake_id} must return no_data, got {result.status}"
        )

    @pytest.mark.parametrize(
        "fake_id",
        [
            "CN-FAKE-001",
            "CN-FAKE-002",
            "CN-FAKE-003",
            "CN-FAKE-004",
            "CN-FAKE-005",
            "CN-GHOST-001",
            "CN-GHOST-002",
            "CN-GHOST-003",
            "CN-GHOST-004",
            "CN-GHOST-005",
        ],
    )
    def test_unknown_patient_has_no_fabricated_evidence(self, fake_id):
        result = run(run_query(f"{fake_id} 환자의 NIHSS는?", pat_json_dir=PAT_JSON_DIR))
        for ev in result.evidence:
            assert fake_id not in (ev.source_file or ""), (
                f"Fabricated evidence found for unknown patient {fake_id}"
            )


class TestPipelineQuestionSet:
    def test_all_detail_and_patient_questions_return_valid_status(self, questions):
        target_types = {"detail_search", "patient_search"}
        subset = [q for q in questions if q["type"] in target_types]
        for q in subset:
            result = run(run_query(q["question"], pat_json_dir=PAT_JSON_DIR))
            assert result.status in _VALID_STATUSES, (
                f"Question '{q['question']}' returned invalid status: {result.status}"
            )

    def test_markdown_sections_present_for_all_queries(self, questions):
        target_types = {"detail_search", "patient_search"}
        subset = [q for q in questions if q["type"] in target_types][:5]
        for q in subset:
            result = run(run_query(q["question"], pat_json_dir=PAT_JSON_DIR))
            assert "## 답변" in result.answer, f"Missing 답변 section for: {q['question']}"
            assert "## 제한" in result.answer, f"Missing 제한 section for: {q['question']}"
