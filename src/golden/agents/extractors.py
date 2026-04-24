from __future__ import annotations

from datetime import datetime
from typing import Any

from golden.agents.schema import Evidence

_BASE = "result.data_list[0]"
_CLIN = f"{_BASE}.clinical_information[0].data"


def _ev(json_path: str, value: Any, source_file: str = "") -> Evidence:
    return Evidence(source_file=source_file, json_path=json_path, value=value)


def _clin(raw: dict) -> dict:
    try:
        return raw["result"]["data_list"][0]["clinical_information"][0]["data"]
    except (KeyError, IndexError):
        return {}


def _sequences(raw: dict) -> list[dict]:
    try:
        return raw["result"]["data_list"][0]["sequence"]
    except (KeyError, IndexError):
        return []


def _studies(raw: dict) -> list[dict]:
    try:
        return raw["result"]["data_list"][0]["study_list"]
    except (KeyError, IndexError):
        return []


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def extract_demographics(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    fields = {
        "age": f"{_CLIN}.age",
        "sex": f"{_CLIN}.sex",
        "height": f"{_CLIN}.height",
        "weight": f"{_CLIN}.weight",
    }
    risk_keys = ["hx_htn", "hx_dm", "hx_af", "hx_hld", "hx_smoking"]
    for k in risk_keys:
        fields[k] = f"{_CLIN}.{k}"

    result: dict = {}
    evidences: list[Evidence] = []
    for field, path in fields.items():
        val = data.get(field)
        result[field] = val
        evidences.append(_ev(path, val, source_file))

    positive_risks = [k for k in risk_keys if data.get(k) == 1]
    result["positive_risk_factors"] = positive_risks
    return result, evidences


def extract_event_times(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    time_keys = {
        "lnt": f"{_CLIN}.lnt",
        "fat": f"{_CLIN}.fat",
        "arrival": f"{_CLIN}.arrival",
        "ia_start": f"{_CLIN}.ia_start",
        "ia_end": f"{_CLIN}.ia_end",
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for field, path in time_keys.items():
        val = data.get(field)
        result[field] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


def extract_outcomes(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    outcome_keys = {
        "initial_nihss": ("ini_nih", f"{_CLIN}.ini_nih"),
        "one_day_nihss": ("day1_nih", f"{_CLIN}.day1_nih"),
        "discharge_nihss": ("dis_nih", f"{_CLIN}.dis_nih"),
        "pre_mrs": ("pre_mrs", f"{_CLIN}.pre_mrs"),
        "discharge_mrs": ("dis_mrs", f"{_CLIN}.dis_mrs"),
        "three_month_mrs": ("3mo_mrs", f"{_CLIN}.3mo_mrs"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in outcome_keys.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


def extract_treatment(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    treatment_keys = {
        "thrombolysis_tx": ("tx_throm", f"{_CLIN}.tx_throm"),
        "ia_start": ("ia_start", f"{_CLIN}.ia_start"),
        "ia_end": ("ia_end", f"{_CLIN}.ia_end"),
        "pre_tici": ("pre_tici", f"{_CLIN}.pre_tici"),
        "post_tici": ("post_tici", f"{_CLIN}.post_tici"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in treatment_keys.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


def _duration_display(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    if mins >= 60:
        return f"{mins // 60}h {mins % 60}m {secs}s"
    return f"{mins}m {secs}s"


def extract_intervals(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    lnt = _parse_dt(data.get("lnt"))
    fat = _parse_dt(data.get("fat"))
    arrival = _parse_dt(data.get("arrival"))
    ia_start = _parse_dt(data.get("ia_start"))

    result: dict = {}
    evidences: list[Evidence] = []

    def _interval(
        label: str, t_start: datetime | None, t_end: datetime | None, path_start: str, path_end: str
    ) -> None:
        if t_start and t_end:
            secs = (t_end - t_start).total_seconds()
            result[f"{label}_seconds"] = secs
            result[f"{label}_minutes"] = round(secs / 60, 1)
            result[f"{label}_display"] = _duration_display(secs)
            evidences.append(_ev(path_start, data.get(path_start.rsplit(".", 1)[-1]), source_file))
            evidences.append(_ev(path_end, data.get(path_end.rsplit(".", 1)[-1]), source_file))
        else:
            result[f"{label}_seconds"] = None
            result[f"{label}_minutes"] = None
            result[f"{label}_display"] = None

    _interval("arrival_to_puncture", arrival, ia_start, f"{_CLIN}.arrival", f"{_CLIN}.ia_start")
    _interval("lnt_to_puncture", lnt, ia_start, f"{_CLIN}.lnt", f"{_CLIN}.ia_start")
    _interval("fat_to_puncture", fat, ia_start, f"{_CLIN}.fat", f"{_CLIN}.ia_start")

    # First imaging approximated from first study if available
    study_list = _studies(raw)
    if study_list:
        imaging_time = _parse_dt(study_list[0].get("study_datetime"))
        if lnt and imaging_time:
            secs = (imaging_time - lnt).total_seconds()
            result["lnt_to_first_imaging_seconds"] = secs
            result["lnt_to_first_imaging_minutes"] = round(secs / 60, 1)
            result["lnt_to_first_imaging_display"] = _duration_display(secs)
            evidences.append(
                _ev(
                    f"{_BASE}.study_list[0].study_datetime",
                    study_list[0].get("study_datetime"),
                    source_file,
                )
            )
        else:
            result["lnt_to_first_imaging_seconds"] = None
            result["lnt_to_first_imaging_minutes"] = None
            result["lnt_to_first_imaging_display"] = None

    return result, evidences


def extract_studies(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    study_list = _studies(raw)
    evidences: list[Evidence] = []
    modality_counts: dict[str, int] = {}
    study_summaries = []

    for i, study in enumerate(study_list):
        modality = study.get("modality", "UNKNOWN")
        modality_counts[modality] = modality_counts.get(modality, 0) + 1
        summary = {
            "study_id": study.get("study_id"),
            "study_datetime": study.get("study_datetime"),
            "study_description": study.get("study_description"),
            "modality": modality,
            "series_count": study.get("series_count"),
        }
        study_summaries.append(summary)
        evidences.append(
            _ev(f"{_BASE}.study_list[{i}].study_datetime", study.get("study_datetime"), source_file)
        )

    result = {
        "study_count": len(study_list),
        "modality_counts": modality_counts,
        "studies": study_summaries,
    }
    return result, evidences


def extract_imaging_ai(raw: dict, model_key: str, source_file: str = "") -> tuple[dict, list[Evidence]]:
    sequences = _sequences(raw)
    result: dict = {"model_key": model_key, "results": []}
    evidences: list[Evidence] = []

    for i, seq in enumerate(sequences):
        ai = seq.get("ai_result", {})
        if ai.get("model") == model_key:
            entry = {
                "sequence_id": seq.get("sequence_id"),
                "observation_time": seq.get("observation_time"),
                "metrics": {k: v for k, v in ai.items() if k not in ("model", "version")},
                "model_version": ai.get("version"),
            }
            result["results"].append(entry)
            evidences.append(_ev(f"{_BASE}.sequence[{i}].ai_result", ai, source_file))
            evidences.append(
                _ev(
                    f"{_BASE}.sequence[{i}].observation_time",
                    seq.get("observation_time"),
                    source_file,
                )
            )

    if not result["results"]:
        result["missing"] = True

    return result, evidences


def extract_medications(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    med_keys = {
        "antiplatelet": f"{_CLIN}.antiplatelet",
        "anticoagulant": f"{_CLIN}.anticoagulant",
        "statin": f"{_CLIN}.statin",
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for field, path in med_keys.items():
        val = data.get(field)
        result[field] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences
