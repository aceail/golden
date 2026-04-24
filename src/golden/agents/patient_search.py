from __future__ import annotations

import re

from golden.agents.base import BaseAgent
from golden.agents.schema import AgentResult, Evidence, IntentType
from golden.rag.patient_loader import load_patient

_PATIENT_ID_PATTERN = re.compile(r"((?:[A-Z]+-)+[0-9]+)")


def _extract_ids(query: str) -> list[str]:
    return _PATIENT_ID_PATTERN.findall(query)


class PatientSearchAgent(BaseAgent):
    """Searches for patients matching query criteria — agent_정의서.md §6.4."""

    name = "PatientSearchAgent"
    intent_type = IntentType.PATIENT_SEARCH

    async def run(
        self,
        query: str,
        pat_json_dir: str | None = None,
    ) -> AgentResult:
        """Extract patient_id(s) from query and resolve via patient_loader. §6.4 boundary rules."""
        found_ids = _extract_ids(query)

        if not found_ids:
            return AgentResult(
                agent=self.name,
                type=self.intent_type,
                status="no_data",
                answer="쿼리에서 patient_id를 찾을 수 없습니다.",
                warnings=["no_patient_found"],
            )

        resolved: list[str] = []
        not_found: list[str] = []
        evidence: list[Evidence] = []

        for pid in found_ids:
            record = load_patient(pid, pat_json_dir=pat_json_dir)
            if record is not None:
                resolved.append(pid)
                evidence.append(
                    Evidence(
                        source_file=record.source_file,
                        json_path="result.data_list[0].patient_id",
                        value=pid,
                    )
                )
            else:
                not_found.append(pid)

        warnings: list[str] = []
        if not_found:
            warnings.append(f"Patient(s) not found in local index: {not_found}")

        if len(found_ids) > 1:
            return AgentResult(
                agent=self.name,
                type=self.intent_type,
                status="partial",
                answer=(
                    f"쿼리에서 복수의 patient_id가 발견되었습니다: {found_ids}. "
                    f"로컬에서 확인된 환자: {resolved}. "
                    "세부 조회는 각 patient_id를 개별적으로 DetailSearchAgent에 전달하세요."
                ),
                data={
                    "resolved_patient_ids": resolved,
                    "not_found_ids": not_found,
                    "ambiguity_status": "ambiguous_patient",
                },
                evidence=evidence,
                warnings=warnings + ["ambiguous_patient"],
                needs_followup=True,
            )

        pid = found_ids[0]
        if resolved:
            return AgentResult(
                agent=self.name,
                type=self.intent_type,
                status="success",
                answer=(
                    f"환자 {pid}가 로컬 인덱스에서 확인되었습니다. "
                    "세부 정보는 DetailSearchAgent로 전달하세요."
                ),
                data={
                    "resolved_patient_ids": resolved,
                    "not_found_ids": not_found,
                    "ambiguity_status": "resolved",
                },
                evidence=evidence,
                warnings=warnings,
                needs_followup=True,
            )

        return AgentResult(
            agent=self.name,
            type=self.intent_type,
            status="no_data",
            answer=f"환자 {pid}를 로컬 인덱스에서 찾을 수 없습니다.",
            data={
                "resolved_patient_ids": [],
                "not_found_ids": not_found,
                "ambiguity_status": "no_patient_found",
            },
            warnings=["no_patient_found"] + warnings,
        )
