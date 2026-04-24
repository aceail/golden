from __future__ import annotations

from golden.agents.base import BaseAgent
from golden.agents.schema import AgentResult, IntentType

_ROUTING_RULES: list[tuple[list[str], IntentType, float]] = [
    (
        ["비슷한", "유사한", "similar", "유사 환자", "비슷한 케이스", "similar patient"],
        IntentType.SIMILAR_PATIENT_SEARCH,
        0.9,
    ),
    (
        ["가이드라인", "문헌", "논문", "근거", "guideline", "evidence-based", "literature"],
        IntentType.GUIDELINE,
        0.9,
    ),
    (
        ["찾아줘", "검색해줘", "조건에 맞는", "환자 목록", "조회해줘"],
        IntentType.PATIENT_SEARCH,
        0.9,
    ),
    (
        ["이상", "결측", "충돌", "모순", "오류", "validation", "data_validation", "누락"],
        IntentType.DATA_VALIDATION,
        0.9,
    ),
    (
        [
            "시간",
            "간격",
            "얼마나",
            "걸린",
            "lnt",
            "fat",
            "arrival",
            "puncture",
            "timeline",
            "순서",
            "order",
        ],
        IntentType.TIMELINE_ANALYSIS,
        0.9,
    ),
    (
        [
            "영상",
            "dwi",
            "ct",
            "cta",
            "ctp",
            "ich",
            "cmb",
            "pwi",
            "volume",
            "lesion",
            "병변",
            "부피",
            "관류",
            "mra",
            "aspects",
        ],
        IntentType.IMAGING_INTERPRETATION,
        0.9,
    ),
    (
        [
            "치료",
            "tici",
            "항혈소판",
            "항응고제",
            "statin",
            "antiplatelet",
            "anticoagulant",
            "혈전용해",
            "ia 치료",
            "약제",
        ],
        IntentType.TREATMENT_REASONING,
        0.9,
    ),
    (
        [
            "예후",
            "outcome",
            "3개월",
            "mrs 예측",
            "결과 예측",
            "outcome_prediction",
            "favorable",
            "unfavorable",
        ],
        IntentType.OUTCOME_PREDICTION,
        0.9,
    ),
    (
        ["nihss", "mrs", "초기", "퇴원", "pre_tici", "post_tici", "발병", "lnt-to", "arrival-to"],
        IntentType.DETAIL_SEARCH,
        0.9,
    ),
    (
        ["설명해", "어떻게 해석", "무슨 의미", "해석해", "설명", "의미"],
        IntentType.DIRECT_CHAT,
        0.6,
    ),
]

_SECONDARY_MAP: dict[IntentType, list[IntentType]] = {
    IntentType.DETAIL_SEARCH: [IntentType.DATA_VALIDATION],
    IntentType.SIMILAR_PATIENT_SEARCH: [IntentType.DETAIL_SEARCH],
    IntentType.GUIDELINE: [IntentType.DETAIL_SEARCH],
    IntentType.PATIENT_SEARCH: [],
    IntentType.TIMELINE_ANALYSIS: [IntentType.DATA_VALIDATION],
    IntentType.IMAGING_INTERPRETATION: [IntentType.DETAIL_SEARCH],
    IntentType.TREATMENT_REASONING: [IntentType.GUIDELINE],
    IntentType.OUTCOME_PREDICTION: [IntentType.GUIDELINE],
    IntentType.DATA_VALIDATION: [IntentType.DETAIL_SEARCH],
    IntentType.DIRECT_CHAT: [],
}


def _classify(query: str, patient_id: str | None) -> tuple[IntentType, float, str]:
    q = query.lower()
    matched: list[tuple[IntentType, float]] = []

    for keywords, intent, conf in _ROUTING_RULES:
        if any(kw in q for kw in keywords):
            matched.append((intent, conf))

    if not matched:
        if patient_id:
            return IntentType.DETAIL_SEARCH, 0.6, "patient_id 존재 → detail_search 기본 평가"
        return IntentType.DIRECT_CHAT, 0.3, "키워드 미매칭 → direct_chat 기본값"

    strong_intents = {
        IntentType.SIMILAR_PATIENT_SEARCH,
        IntentType.GUIDELINE,
        IntentType.PATIENT_SEARCH,
        IntentType.TIMELINE_ANALYSIS,
        IntentType.IMAGING_INTERPRETATION,
        IntentType.TREATMENT_REASONING,
        IntentType.OUTCOME_PREDICTION,
        IntentType.DATA_VALIDATION,
    }
    if patient_id and not any(m[0] in strong_intents for m in matched):
        if IntentType.DETAIL_SEARCH not in [m[0] for m in matched]:
            matched.insert(0, (IntentType.DETAIL_SEARCH, 0.9))

    direct_chat_triggers = {"설명해", "어떻게 해석", "무슨 의미", "해석해", "설명", "의미"}
    if (
        not patient_id
        and any(kw in q for kw in direct_chat_triggers)
        and len(matched) > 1
        and IntentType.DIRECT_CHAT in [m[0] for m in matched]
        and not any(m[0] == IntentType.IMAGING_INTERPRETATION for m in matched)
    ):
        matched = [(IntentType.DIRECT_CHAT, 0.6)]

    primary_intent, primary_conf = matched[0]

    if len(matched) > 1:
        primary_conf = min(primary_conf, 0.6)
        matched_values = ", ".join(m[0].value for m in matched)
        reason = f"복수 키워드 매칭 ({matched_values}) → primary: {primary_intent.value}"
    else:
        reason = f"키워드 매칭 → {primary_intent.value}"

    return primary_intent, primary_conf, reason


class QueryRouterAgent(BaseAgent):
    """Routes incoming queries to appropriate specialist agents — agent_정의서.md §6.1."""

    name = "QueryRouterAgent"

    async def run(
        self,
        query: str,
        patient_id: str | None = None,
        history: list | None = None,
    ) -> AgentResult:
        """Classify intent using keyword rules + patient_id presence. §6.1 Must-Do."""
        primary_intent, confidence, routing_reason = _classify(query, patient_id)
        secondary_agents = _SECONDARY_MAP.get(primary_intent, [])

        required_agents = [primary_intent] + secondary_agents
        routing_data = {
            "intent_type": primary_intent.value,
            "required_agents": [a.value for a in required_agents],
            "primary_agent": primary_intent.value,
            "secondary_agents": [a.value for a in secondary_agents],
            "confidence": confidence,
            "routing_reason": routing_reason,
        }

        return AgentResult(
            agent=self.name,
            type=primary_intent,
            status="success",
            answer=f"라우팅 결정: {primary_intent.value} (신뢰도 {confidence:.0%}). {routing_reason}",
            data=routing_data,
            needs_followup=False,
        )
