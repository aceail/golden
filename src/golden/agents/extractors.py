"""Clinical-field extractors aligned with the real AI-SCAN patient schema.

Path convention: `result.data_list[0]` holds a patient record with

- `clinical_information[0].data.*` — flat clinical fields (43 keys observed)
- `study_list[*]` → `series_list[*]` → `sequence[*]` → `ai_result`
  where `ai_result` is a dict keyed by model name (e.g., "JLK-DWI", "JLK-ICH"),
  each value a list of `{pk, model_version, result_data}` items.

All functions return `(dict, list[Evidence])` with `json_path` traceable back
to the raw response so the AnswerComposer can cite evidence per §11.
"""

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
    except (KeyError, IndexError, TypeError):
        return {}


def _studies(raw: dict) -> list[dict]:
    try:
        return raw["result"]["data_list"][0]["study_list"] or []
    except (KeyError, IndexError, TypeError):
        return []


def _iter_sequences(raw: dict):
    """Yield `(study_idx, series_idx, seq_idx, study, series, seq)` tuples."""
    for si, study in enumerate(_studies(raw)):
        for ri, series in enumerate(study.get("series_list") or []):
            for qi, seq in enumerate(series.get("sequence") or []):
                yield si, ri, qi, study, series, seq


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Demographics — §6.3
# ---------------------------------------------------------------------------
# Real fields: age, ht, wt, male (0/1), smok, hx_htn, hx_dm, hx_af, hx_hl,
#              hx_chd, hx_pad, hx_str, hx_tia, hx_ca, a_aca
_RISK_KEYS = (
    "hx_htn",
    "hx_dm",
    "hx_af",
    "hx_hl",
    "hx_chd",
    "hx_pad",
    "hx_str",
    "hx_tia",
    "hx_ca",
    "smok",
    "a_aca",
)


def extract_demographics(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    base_fields = {
        "age": ("age", f"{_CLIN}.age"),
        "sex_is_male": ("male", f"{_CLIN}.male"),
        "height_cm": ("ht", f"{_CLIN}.ht"),
        "weight_kg": ("wt", f"{_CLIN}.wt"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in base_fields.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))

    for k in _RISK_KEYS:
        result[k] = data.get(k)
        evidences.append(_ev(f"{_CLIN}.{k}", data.get(k), source_file))

    result["positive_risk_factors"] = [k for k in _RISK_KEYS if data.get(k) == 1]
    return result, evidences


# ---------------------------------------------------------------------------
# Event times — §6.3
# ---------------------------------------------------------------------------
# Real fields: lnt, fat, arrival, ia_start, ia_end, dis_d
def extract_event_times(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    time_keys = {
        "lnt": f"{_CLIN}.lnt",
        "fat": f"{_CLIN}.fat",
        "arrival": f"{_CLIN}.arrival",
        "ia_start": f"{_CLIN}.ia_start",
        "ia_end": f"{_CLIN}.ia_end",
        "dis_d": f"{_CLIN}.dis_d",
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for field, path in time_keys.items():
        val = data.get(field)
        result[field] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


# ---------------------------------------------------------------------------
# Outcomes — §6.3
# ---------------------------------------------------------------------------
# Real fields: ini_nih, nih_1d, dis_nih, pre_mrs, dis_mrs, mrs3mo
def extract_outcomes(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    outcome_keys = {
        "initial_nihss": ("ini_nih", f"{_CLIN}.ini_nih"),
        "one_day_nihss": ("nih_1d", f"{_CLIN}.nih_1d"),
        "discharge_nihss": ("dis_nih", f"{_CLIN}.dis_nih"),
        "pre_mrs": ("pre_mrs", f"{_CLIN}.pre_mrs"),
        "discharge_mrs": ("dis_mrs", f"{_CLIN}.dis_mrs"),
        "three_month_mrs": ("mrs3mo", f"{_CLIN}.mrs3mo"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in outcome_keys.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


# ---------------------------------------------------------------------------
# Treatment — §6.3
# ---------------------------------------------------------------------------
# Real fields: tx_throm (IV|IA|IVIA|None), ia_start, ia_end,
#              pre_evt_state (e.g., "TICI 0"), post_evt_state (e.g., "TICI 3")
def extract_treatment(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    treatment_keys = {
        "thrombolysis_tx": ("tx_throm", f"{_CLIN}.tx_throm"),
        "ia_start": ("ia_start", f"{_CLIN}.ia_start"),
        "ia_end": ("ia_end", f"{_CLIN}.ia_end"),
        "pre_evt_state": ("pre_evt_state", f"{_CLIN}.pre_evt_state"),
        "post_evt_state": ("post_evt_state", f"{_CLIN}.post_evt_state"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in treatment_keys.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences


# ---------------------------------------------------------------------------
# Intervals — §6.3
# ---------------------------------------------------------------------------
# Real API pre-computes some intervals; we also derive from timestamps.


def _duration_display(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    if mins >= 60:
        return f"{mins // 60}h {mins % 60}m {secs}s"
    return f"{mins}m {secs}s"


def _triple(seconds: float | None) -> dict:
    if seconds is None:
        return {"seconds": None, "minutes": None, "display": None}
    return {
        "seconds": seconds,
        "minutes": round(seconds / 60, 1),
        "display": _duration_display(seconds),
    }


def extract_intervals(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    lnt = _parse_dt(data.get("lnt"))
    fat = _parse_dt(data.get("fat"))
    arrival = _parse_dt(data.get("arrival"))
    ia_start = _parse_dt(data.get("ia_start"))

    result: dict = {}
    evidences: list[Evidence] = []

    def _push(label: str, seconds: float | None, path_a: str, path_b: str, val_a: Any, val_b: Any):
        result[label] = _triple(seconds)
        evidences.append(_ev(path_a, val_a, source_file))
        evidences.append(_ev(path_b, val_b, source_file))

    # API-provided intervals take priority (already in seconds)
    api_interval_keys = {
        "arrival_to_puncture": "arrival_to_puncture_time",
        "lnt_to_puncture": "lnt_to_puncture_time",
        "lnt_to_first_imaging": "lnt_to_first_imaging_time",
    }
    for label, key in api_interval_keys.items():
        if key in data and data.get(key) is not None:
            result[label] = _triple(float(data[key]))
            evidences.append(_ev(f"{_CLIN}.{key}", data[key], source_file))

    # Derive any missing from timestamps
    if "arrival_to_puncture" not in result and arrival and ia_start:
        _push(
            "arrival_to_puncture",
            (ia_start - arrival).total_seconds(),
            f"{_CLIN}.arrival",
            f"{_CLIN}.ia_start",
            data.get("arrival"),
            data.get("ia_start"),
        )
    if "lnt_to_puncture" not in result and lnt and ia_start:
        _push(
            "lnt_to_puncture",
            (ia_start - lnt).total_seconds(),
            f"{_CLIN}.lnt",
            f"{_CLIN}.ia_start",
            data.get("lnt"),
            data.get("ia_start"),
        )
    if fat and ia_start:
        _push(
            "fat_to_puncture",
            (ia_start - fat).total_seconds(),
            f"{_CLIN}.fat",
            f"{_CLIN}.ia_start",
            data.get("fat"),
            data.get("ia_start"),
        )

    # Fallback: lnt → first study datetime
    if "lnt_to_first_imaging" not in result:
        studies = _studies(raw)
        if studies:
            imaging_time = _parse_dt(studies[0].get("study_datetime"))
            if lnt and imaging_time:
                secs = (imaging_time - lnt).total_seconds()
                result["lnt_to_first_imaging"] = _triple(secs)
                evidences.append(
                    _ev(
                        f"{_BASE}.study_list[0].study_datetime",
                        studies[0].get("study_datetime"),
                        source_file,
                    )
                )

    return result, evidences


# ---------------------------------------------------------------------------
# Studies — §6.3
# ---------------------------------------------------------------------------


def extract_studies(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    studies = _studies(raw)
    evidences: list[Evidence] = []
    modality_counts: dict[str, int] = {}
    summaries = []

    for i, study in enumerate(studies):
        modality = study.get("modality", "UNKNOWN")
        modality_counts[modality] = modality_counts.get(modality, 0) + 1
        series_count = len(study.get("series_list") or [])
        summary = {
            "study_key": study.get("study_key"),
            "study_datetime": study.get("study_datetime"),
            "study_date": study.get("study_date"),
            "study_desc": study.get("study_desc"),
            "modality": modality,
            "series_count": series_count,
        }
        summaries.append(summary)
        evidences.append(
            _ev(f"{_BASE}.study_list[{i}].study_datetime", study.get("study_datetime"), source_file)
        )

    return {
        "study_count": len(studies),
        "modality_counts": modality_counts,
        "studies": summaries,
    }, evidences


# ---------------------------------------------------------------------------
# Imaging AI — §6.3
# ---------------------------------------------------------------------------
# Real structure:
#   sequence.ai_result = {"JLK-DWI": [{pk, model_version, result_data}], ...}


def extract_imaging_ai(raw: dict, model_key: str, source_file: str = "") -> tuple[dict, list[Evidence]]:
    result: dict = {"model_key": model_key, "results": []}
    evidences: list[Evidence] = []

    for si, ri, qi, _study, _series, seq in _iter_sequences(raw):
        ai = seq.get("ai_result")
        if not isinstance(ai, dict):
            continue
        items = ai.get(model_key)
        if not isinstance(items, list):
            continue
        for ii, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            base_path = (
                f"{_BASE}.study_list[{si}].series_list[{ri}].sequence[{qi}].ai_result.{model_key}[{ii}]"
            )
            entry = {
                "sequence_name": seq.get("name"),
                "series_datetime": _series_datetime(raw, si, ri),
                "model_version": item.get("model_version"),
                "result_data": item.get("result_data"),
            }
            result["results"].append(entry)
            evidences.append(_ev(f"{base_path}.result_data", item.get("result_data"), source_file))

    if not result["results"]:
        result["missing"] = True
    return result, evidences


def _series_datetime(raw: dict, si: int, ri: int) -> str | None:
    try:
        return raw["result"]["data_list"][0]["study_list"][si]["series_list"][ri].get("series_datetime")
    except (KeyError, IndexError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Medications — §6.3
# ---------------------------------------------------------------------------
# Real fields split by time:
#   admission (atx_plt, atx_coa),
#   discharge (dtx_plt, dtx_coa),
#   home      (htx_plt, htx_coa, htx_statin)


def extract_medications(raw: dict, source_file: str = "") -> tuple[dict, list[Evidence]]:
    data = _clin(raw)
    med_keys = {
        "antiplatelet_admission": ("atx_plt", f"{_CLIN}.atx_plt"),
        "antiplatelet_discharge": ("dtx_plt", f"{_CLIN}.dtx_plt"),
        "antiplatelet_home": ("htx_plt", f"{_CLIN}.htx_plt"),
        "anticoagulant_admission": ("atx_coa", f"{_CLIN}.atx_coa"),
        "anticoagulant_discharge": ("dtx_coa", f"{_CLIN}.dtx_coa"),
        "anticoagulant_home": ("htx_coa", f"{_CLIN}.htx_coa"),
        "statin_home": ("htx_statin", f"{_CLIN}.htx_statin"),
    }
    result: dict = {}
    evidences: list[Evidence] = []
    for label, (key, path) in med_keys.items():
        val = data.get(key)
        result[label] = val
        evidences.append(_ev(path, val, source_file))
    return result, evidences
