from __future__ import annotations

import asyncio

import pytest

from golden.agents.router import QueryRouterAgent
from golden.agents.schema import IntentType


@pytest.fixture
def router():
    return QueryRouterAgent()


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "query,patient_id,expected_intent",
    [
        ("CN-TEST-001 환자의 NIHSS는?", "CN-TEST-001", IntentType.DETAIL_SEARCH),
        ("CN-TEST-001과 비슷한 환자를 찾아줘", "CN-TEST-001", IntentType.SIMILAR_PATIENT_SEARCH),
        ("혈전제거술 가이드라인은?", None, IntentType.GUIDELINE),
        ("조건에 맞는 환자 찾아줘", None, IntentType.PATIENT_SEARCH),
        ("LNT부터 puncture까지 걸린 시간을 계산해줘", "CN-TEST-001", IntentType.TIMELINE_ANALYSIS),
        ("DWI volume이 무슨 의미야?", None, IntentType.IMAGING_INTERPRETATION),
        ("TICI 2b 치료 반응은 어때?", None, IntentType.TREATMENT_REASONING),
        ("mRS 3 예후 요인이 뭐야?", None, IntentType.OUTCOME_PREDICTION),
        ("시간 데이터에 모순이 있는지 확인해줘", "CN-TEST-001", IntentType.DATA_VALIDATION),
        ("TICI 해석 방법을 설명해줘", None, IntentType.DIRECT_CHAT),
    ],
)
def test_routing_parametrized(router, query, patient_id, expected_intent):
    result = run(router.run(query=query, patient_id=patient_id))
    assert result.status == "success"
    assert result.type == expected_intent, (
        f"Query: '{query}' → expected {expected_intent.value}, got {result.type.value}. "
        f"Reason: {result.data.get('routing_reason')}"
    )


def test_result_has_routing_data(router):
    result = run(router.run(query="CN-TEST-001 초기 NIHSS", patient_id="CN-TEST-001"))
    assert "intent_type" in result.data
    assert "required_agents" in result.data
    assert "primary_agent" in result.data
    assert "secondary_agents" in result.data
    assert "confidence" in result.data
    assert "routing_reason" in result.data


def test_confidence_strong_match(router):
    result = run(router.run(query="비슷한 환자 찾아줘", patient_id=None))
    assert result.data["confidence"] >= 0.6


def test_confidence_default_fallback(router):
    result = run(router.run(query="안녕하세요", patient_id=None))
    assert result.data["confidence"] == pytest.approx(0.3)
    assert result.type == IntentType.DIRECT_CHAT


def test_patient_id_boosts_detail_search(router):
    result = run(router.run(query="이 환자는 어때요?", patient_id="CN-TEST-001"))
    assert result.type == IntentType.DETAIL_SEARCH


def test_similar_patient_includes_secondary(router):
    result = run(router.run(query="유사한 환자 검색", patient_id="CN-TEST-001"))
    assert result.type == IntentType.SIMILAR_PATIENT_SEARCH
    assert "detail_search" in result.data["secondary_agents"]


def test_guideline_query_without_patient(router):
    result = run(router.run(query="AF 환자 항응고제 문헌 근거는?"))
    assert result.type == IntentType.GUIDELINE


def test_answer_contains_intent(router):
    result = run(router.run(query="DWI volume 영상 결과", patient_id=None))
    assert result.type.value in result.answer
