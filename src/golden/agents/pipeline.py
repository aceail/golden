from __future__ import annotations

from golden.agents.answer_composer import AnswerComposerAgent
from golden.agents.detail_search import DetailSearchAgent
from golden.agents.patient_search import PatientSearchAgent
from golden.agents.router import QueryRouterAgent
from golden.agents.schema import AgentResult, IntentType

_router = QueryRouterAgent()
_patient_search = PatientSearchAgent()
_detail_search = DetailSearchAgent()
_composer = AnswerComposerAgent()


async def run_query(
    query: str,
    patient_id: str | None = None,
    pat_json_dir: str | None = None,
) -> AgentResult:
    """Sprint 1 minimal pipeline: router → specialist → composer.

    Full state machine + P2P handoff deferred to Sprint 2.
    """
    route_result = await _router.run(query=query, patient_id=patient_id)
    intent = route_result.type

    specialist_outputs: list[AgentResult] = []

    if intent == IntentType.PATIENT_SEARCH:
        result = await _patient_search.run(query=query, pat_json_dir=pat_json_dir)
        specialist_outputs.append(result)

    elif intent == IntentType.DETAIL_SEARCH:
        search_result = await _patient_search.run(query=query, pat_json_dir=pat_json_dir)
        if search_result.status in ("success", "partial") and search_result.data.get("resolved_patient_ids"):
            resolved_ids = search_result.data["resolved_patient_ids"]
            for pid in resolved_ids:
                detail = await _detail_search.run(
                    patient_id=pid,
                    field_query=query,
                    pat_json_dir=pat_json_dir,
                )
                specialist_outputs.append(detail)
        elif patient_id:
            detail = await _detail_search.run(
                patient_id=patient_id,
                field_query=query,
                pat_json_dir=pat_json_dir,
            )
            specialist_outputs.append(detail)
        else:
            specialist_outputs.append(search_result)

    else:
        search_result = await _patient_search.run(query=query, pat_json_dir=pat_json_dir)
        if search_result.status in ("success", "partial") and search_result.data.get("resolved_patient_ids"):
            specialist_outputs.append(search_result)
        else:
            specialist_outputs.append(
                AgentResult(
                    agent="pipeline",
                    type=intent,
                    status="no_data",
                    answer=(
                        f"이 인텐트({intent.value})에 대한 Sprint 1 specialist는 아직 구현되지 않았습니다."
                    ),
                    warnings=[f"Sprint 1 does not implement specialist for {intent.value}"],
                )
            )

    final = await _composer.run(
        original_query=query,
        routed_intent=intent,
        specialist_outputs=specialist_outputs,
    )
    return final
