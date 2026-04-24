from __future__ import annotations

from golden.agents.base import BaseAgent
from golden.agents.extractors import (
    extract_demographics,
    extract_event_times,
    extract_imaging_ai,
    extract_intervals,
    extract_medications,
    extract_outcomes,
    extract_studies,
    extract_treatment,
)
from golden.agents.schema import AgentResult, Evidence, IntentType
from golden.rag.patient_loader import load_patient

_EXCLUDED_PII = {
    "patient_name",
    "hospital_name",
    "patient_birth_date",
    "uploaded_at",
    "created_at",
    "modified_at",
}

_KEYWORD_MAP: list[tuple[list[str], str]] = [
    (["초기 nihss", "ini_nih", "initial nihss", "initial_nihss"], "initial_nihss"),
    (["1-day nihss", "one_day_nihss", "day1_nih", "1일 nihss"], "one_day_nihss"),
    (["discharge nihss", "dis_nih", "퇴원 nihss", "discharge_nihss"], "discharge_nihss"),
    (["pre_mrs", "발병 전 mrs", "pre mrs"], "pre_mrs"),
    (["dis_mrs", "퇴원 mrs", "discharge_mrs", "discharge mrs"], "discharge_mrs"),
    (["3mo_mrs", "3개월 mrs", "3-month mrs", "3mo mrs", "3month mrs"], "three_month_mrs"),
    (["pre_tici", "pre tici", "tici 전", "tici before", "pre tici state"], "pre_tici"),
    (["post_tici", "post tici", "tici 후", "tici after", "post tici state"], "post_tici"),
    (["thrombolysis", "tx_throm", "혈전용해", "치료방법", "thrombolysis_tx"], "thrombolysis_tx"),
    (["ia start", "ia_start", "ia 시작"], "ia_start"),
    (["ia end", "ia_end", "ia 종료", "ia 끝"], "ia_end"),
    (["lnt-to-puncture", "lnt to puncture", "lnt_to_puncture"], "lnt_to_puncture"),
    (["arrival-to-puncture", "arrival to puncture", "arrival_to_puncture"], "arrival_to_puncture"),
    (
        ["lnt-to-first-imaging", "lnt to first imaging", "lnt_to_first_imaging"],
        "lnt_to_first_imaging",
    ),
    (["dwi volume", "jlk-dwi", "jlk dwi", "dwi 병변"], "JLK-DWI"),
    (["ich", "jlk-ich", "jlk ich", "출혈량"], "JLK-ICH"),
    (["cmb", "jlk-cmb", "jlk cmb", "미세출혈"], "JLK-CMB"),
    (["pwi", "jlk-pwi", "jlk pwi", "관류"], "JLK-PWI"),
    (["cti", "jlk-cti", "jlk cti", "aspects"], "JLK-CTI"),
    (["age", "나이", "연령"], "age"),
    (["sex", "성별"], "sex"),
    (["lnt", "발병 시각", "last normal time"], "lnt"),
    (["fat", "증상 발생", "first abnormal time"], "fat"),
    (["arrival", "도착 시각", "내원 시각"], "arrival"),
    (["antiplatelet", "항혈소판", "항혈소판제"], "antiplatelet"),
    (["anticoagulant", "항응고제", "anticoagulant"], "anticoagulant"),
    (["statin", "스타틴"], "statin"),
    (["study", "영상 검사", "검사 목록", "modality"], "studies"),
]

_IMAGING_MODELS = {"JLK-DWI", "JLK-ICH", "JLK-CMB", "JLK-PWI", "JLK-CTI"}


def _match_field(query: str) -> list[str]:
    q = query.lower()
    matched = []
    for keywords, target in _KEYWORD_MAP:
        if any(kw in q for kw in keywords):
            if target not in matched:
                matched.append(target)
    return matched


class DetailSearchAgent(BaseAgent):
    """Retrieves detailed patient record fields — agent_정의서.md §6.3."""

    name = "DetailSearchAgent"
    intent_type = IntentType.DETAIL_SEARCH

    async def run(
        self,
        patient_id: str,
        field_query: str,
        pat_json_dir: str | None = None,
    ) -> AgentResult:
        """Extract a clinical field from a patient's JSON. §6.3 boundary rules."""
        # PII leak prevention: check if query targets excluded fields
        query_lower = field_query.lower()
        for pii_field in _EXCLUDED_PII:
            if pii_field.replace("_", " ") in query_lower or pii_field in query_lower:
                return AgentResult(
                    agent=self.name,
                    type=self.intent_type,
                    status="partial",
                    answer="해당 필드는 개인정보 보호 정책에 의해 제공할 수 없습니다.",
                    warnings=[f"Forbidden field requested: {pii_field}"],
                    needs_followup=False,
                )

        record = load_patient(patient_id, pat_json_dir=pat_json_dir)
        if record is None:
            return AgentResult(
                agent=self.name,
                type=self.intent_type,
                status="no_data",
                answer=f"환자 {patient_id}의 데이터를 찾을 수 없습니다.",
                warnings=[f"Patient not found: {patient_id}"],
            )

        raw = record.raw
        source_file = record.source_file
        matched_fields = _match_field(field_query)

        if not matched_fields:
            return AgentResult(
                agent=self.name,
                type=self.intent_type,
                status="no_data",
                answer=f"'{field_query}'에 해당하는 필드를 인식할 수 없습니다.",
                warnings=["No matching field found for query"],
            )

        all_data: dict = {}
        all_evidence: list[Evidence] = []
        answer_parts: list[str] = []

        outcomes_cache: dict | None = None
        treatment_cache: dict | None = None
        intervals_cache: dict | None = None
        demographics_cache: dict | None = None
        event_times_cache: dict | None = None

        def _get_outcomes():
            nonlocal outcomes_cache
            if outcomes_cache is None:
                vals, evs = extract_outcomes(raw, source_file)
                outcomes_cache = vals
                all_evidence.extend(evs)
            return outcomes_cache

        def _get_treatment():
            nonlocal treatment_cache
            if treatment_cache is None:
                vals, evs = extract_treatment(raw, source_file)
                treatment_cache = vals
                all_evidence.extend(evs)
            return treatment_cache

        def _get_intervals():
            nonlocal intervals_cache
            if intervals_cache is None:
                vals, evs = extract_intervals(raw, source_file)
                intervals_cache = vals
                all_evidence.extend(evs)
            return intervals_cache

        def _get_demographics():
            nonlocal demographics_cache
            if demographics_cache is None:
                vals, evs = extract_demographics(raw, source_file)
                demographics_cache = vals
                all_evidence.extend(evs)
            return demographics_cache

        def _get_event_times():
            nonlocal event_times_cache
            if event_times_cache is None:
                vals, evs = extract_event_times(raw, source_file)
                event_times_cache = vals
                all_evidence.extend(evs)
            return event_times_cache

        for field in matched_fields:
            if field in _IMAGING_MODELS:
                ai_data, ai_evs = extract_imaging_ai(raw, field, source_file)
                all_evidence.extend(ai_evs)
                if ai_data.get("missing"):
                    answer_parts.append(f"{field} 결과가 이 환자에게 없습니다.")
                else:
                    for entry in ai_data.get("results", []):
                        rd = entry.get("result_data") or {}
                        metrics_str = ", ".join(f"{k}: {v}" for k, v in rd.items())
                        answer_parts.append(
                            f"{field} (촬영 시각: {entry.get('series_datetime') or 'N/A'}): {metrics_str}"
                        )
                all_data[field] = ai_data

            elif field in (
                "initial_nihss",
                "one_day_nihss",
                "discharge_nihss",
                "pre_mrs",
                "discharge_mrs",
                "three_month_mrs",
            ):
                outcomes = _get_outcomes()
                val = outcomes.get(field)
                label_map = {
                    "initial_nihss": "초기 NIHSS",
                    "one_day_nihss": "1-day NIHSS",
                    "discharge_nihss": "퇴원 NIHSS",
                    "pre_mrs": "발병 전 mRS",
                    "discharge_mrs": "퇴원 mRS",
                    "three_month_mrs": "3개월 mRS",
                }
                label = label_map[field]
                if val is None:
                    answer_parts.append(f"{label}: 데이터 없음")
                else:
                    answer_parts.append(f"{label}: {val}")
                all_data[field] = val

            elif field in ("pre_tici", "post_tici", "thrombolysis_tx", "ia_start", "ia_end"):
                treatment = _get_treatment()
                val = treatment.get(field)
                label_map = {
                    "pre_tici": "치료 전 TICI",
                    "post_tici": "치료 후 TICI",
                    "thrombolysis_tx": "혈전용해 치료",
                    "ia_start": "IA 시작 시각",
                    "ia_end": "IA 종료 시각",
                }
                label = label_map[field]
                if val is None:
                    answer_parts.append(f"{label}: 데이터 없음")
                else:
                    answer_parts.append(f"{label}: {val}")
                all_data[field] = val

            elif "interval" in field or "puncture" in field or "imaging" in field:
                intervals = _get_intervals()
                prefix = field
                display = intervals.get(f"{prefix}_display")
                secs = intervals.get(f"{prefix}_seconds")
                mins = intervals.get(f"{prefix}_minutes")
                if display is None:
                    answer_parts.append(f"{field}: 계산 불가 (필요 시간 데이터 없음)")
                else:
                    answer_parts.append(f"{field}: {display} ({mins}분, {secs}초)")
                all_data[field] = {"seconds": secs, "minutes": mins, "display": display}

            elif field in ("age", "sex", "height", "weight"):
                demo = _get_demographics()
                val = demo.get(field)
                if val is None:
                    answer_parts.append(f"{field}: 데이터 없음")
                else:
                    answer_parts.append(f"{field}: {val}")
                all_data[field] = val

            elif field in ("lnt", "fat", "arrival"):
                times = _get_event_times()
                val = times.get(field)
                if val is None:
                    answer_parts.append(f"{field}: 데이터 없음")
                else:
                    answer_parts.append(f"{field}: {val}")
                all_data[field] = val

            elif field in ("antiplatelet", "anticoagulant", "statin"):
                meds, med_evs = extract_medications(raw, source_file)
                all_evidence.extend(med_evs)
                val = meds.get(field)
                if val is None:
                    answer_parts.append(f"{field}: 데이터 없음")
                else:
                    answer_parts.append(f"{field}: {'처방됨' if val == 1 else '처방 안 됨'}")
                all_data[field] = val

            elif field == "studies":
                study_data, study_evs = extract_studies(raw, source_file)
                all_evidence.extend(study_evs)
                answer_parts.append(
                    f"검사 수: {study_data['study_count']}, 영상 종류: {study_data['modality_counts']}"
                )
                all_data["studies"] = study_data

        unique_evidence = list({(e.json_path, str(e.value)): e for e in all_evidence}.values())

        return AgentResult(
            agent=self.name,
            type=self.intent_type,
            status="success",
            answer=f"{patient_id} 환자 정보: " + " | ".join(answer_parts),
            data=all_data,
            evidence=unique_evidence,
            needs_followup=False,
        )
