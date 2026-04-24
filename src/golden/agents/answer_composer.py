from __future__ import annotations

from golden.agents.base import BaseAgent
from golden.agents.schema import AgentResult, Evidence, IntentType

_FOLLOWUP_MAP: dict[IntentType, list[str]] = {
    IntentType.DETAIL_SEARCH: [
        "이 환자의 영상 AI 결과(JLK-DWI 등)도 확인해볼까요?",
        "치료 전후 TICI 변화와 치료 반응을 알아볼까요?",
        "유사한 임상 특성을 가진 환자들을 검색해볼까요?",
    ],
    IntentType.PATIENT_SEARCH: [
        "이 환자의 초기 NIHSS와 퇴원 mRS를 확인해볼까요?",
        "이 환자의 영상 검사 목록을 조회해볼까요?",
        "유사한 환자 검색을 진행해볼까요?",
    ],
    IntentType.SIMILAR_PATIENT_SEARCH: [
        "기준 환자와 가장 유사한 환자의 치료 경과를 비교해볼까요?",
        "유사 환자들의 3개월 mRS 분포를 확인해볼까요?",
    ],
    IntentType.TIMELINE_ANALYSIS: [
        "시간 간격이 치료 결과에 미친 영향을 분석해볼까요?",
        "가이드라인 권장 시간 기준과 비교해볼까요?",
    ],
    IntentType.IMAGING_INTERPRETATION: [
        "영상 소견이 치료 결정에 어떤 영향을 미쳤는지 확인해볼까요?",
        "추적 영상 결과와 비교해볼까요?",
    ],
    IntentType.TREATMENT_REASONING: [
        "관련 가이드라인 근거를 확인해볼까요?",
        "치료 반응과 3개월 예후의 연관성을 분석해볼까요?",
    ],
    IntentType.GUIDELINE: [
        "이 환자의 데이터에 가이드라인을 적용해볼까요?",
        "관련된 다른 가이드라인 항목도 확인해볼까요?",
    ],
    IntentType.OUTCOME_PREDICTION: [
        "예후에 영향을 미친 위험인자를 자세히 살펴볼까요?",
        "유사한 예후를 보인 다른 환자를 검색해볼까요?",
    ],
    IntentType.DATA_VALIDATION: [
        "발견된 데이터 문제를 수정한 후 재분석해볼까요?",
        "다른 필드의 데이터 품질도 확인해볼까요?",
    ],
    IntentType.DIRECT_CHAT: [
        "이 개념을 특정 환자 데이터에 적용해볼까요?",
        "관련 가이드라인을 찾아볼까요?",
    ],
}


def _build_evidence_section(evidence: list[Evidence], label: str) -> str:
    if not evidence:
        return ""
    lines = [f"\n## {label}"]
    for e in evidence:
        path = e.json_path or "N/A"
        val = e.value if e.value is not None else "N/A"
        src = e.source_file or ""
        lines.append(f"- `{path}` = `{val}` ← {src}")
    return "\n".join(lines)


class AnswerComposerAgent(BaseAgent):
    """Composes final user-facing answers from specialist results — agent_정의서.md §6.13."""

    name = "AnswerComposerAgent"

    async def run(
        self,
        original_query: str,
        routed_intent: IntentType,
        specialist_outputs: list[AgentResult],
        validation: AgentResult | None = None,
    ) -> AgentResult:
        """Compose final answer from specialist outputs. §6.13, §11 final-answer requirements."""
        all_evidence: list[Evidence] = []
        patient_evidence: list[Evidence] = []
        guideline_evidence: list[Evidence] = []
        agents_used: list[str] = []
        warnings: list[str] = []
        answer_parts: list[str] = []

        all_no_data = all(r.status == "no_data" for r in specialist_outputs) if specialist_outputs else True

        for result in specialist_outputs:
            agents_used.append(result.agent)
            warnings.extend(result.warnings)
            if result.status != "no_data":
                answer_parts.append(result.answer)
            for ev in result.evidence:
                all_evidence.append(ev)
                if result.agent == "GuidelineAgent":
                    guideline_evidence.append(ev)
                else:
                    patient_evidence.append(ev)

        if validation:
            agents_used.append(validation.agent)
            warnings.extend(validation.warnings)
            if validation.data.get("detected_issues"):
                warnings.append(f"데이터 검증 이슈: {validation.data['detected_issues']}")

        if all_no_data:
            main_answer = "데이터에 따르면 확인되지 않습니다."
        else:
            main_answer = "\n\n".join(answer_parts) if answer_parts else "결과를 확인할 수 없습니다."

        followup_suggestions = _FOLLOWUP_MAP.get(
            routed_intent,
            [
                "추가 질문이 있으시면 말씀해주세요.",
            ],
        )

        patient_ev_section = _build_evidence_section(patient_evidence, "근거 (환자 데이터)")
        guideline_ev_section = _build_evidence_section(guideline_evidence, "근거 (문헌)")

        limitations: list[str] = [
            "본 답변은 보조 정보로만 활용하며, 최종 임상 판단은 담당 의료진이 수행해야 합니다.",
            "데이터에 없는 사실은 확인되지 않음으로 표시됩니다.",
        ]
        if warnings:
            unique_warnings = list(dict.fromkeys(warnings))
            limitations.append(f"주의사항: {'; '.join(unique_warnings)}")

        followup_text = "\n".join(f"- {q}" for q in followup_suggestions[:3])

        markdown = (
            f"## 답변\n{main_answer}"
            f"{patient_ev_section}"
            f"{guideline_ev_section}"
            f"\n\n## 사용 Agent\n{', '.join(agents_used) if agents_used else 'N/A'}"
            f"\n\n## 제한\n"
            + "\n".join(f"- {line}" for line in limitations)
            + f"\n\n## 관련 질문\n{followup_text}"
        )

        final_status = (
            "no_data"
            if all_no_data
            else ("partial" if any(r.status == "partial" for r in specialist_outputs) else "success")
        )

        return AgentResult(
            agent=self.name,
            type=routed_intent,
            status=final_status,
            answer=markdown,
            data={
                "agents_used": agents_used,
                "routed_intent": routed_intent.value,
                "has_patient_evidence": bool(patient_evidence),
                "has_guideline_evidence": bool(guideline_evidence),
            },
            evidence=all_evidence,
            warnings=list(dict.fromkeys(warnings)),
            needs_followup=False,
        )
