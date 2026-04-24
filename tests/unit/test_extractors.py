from __future__ import annotations

import json
from pathlib import Path

import pytest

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
from golden.agents.schema import Evidence

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "pat_json"


def _load(pid: str) -> dict:
    return json.loads((FIXTURES_DIR / f"{pid}.json").read_text())


@pytest.fixture
def raw_001():
    return _load("CN-TEST-001")


@pytest.fixture
def raw_002():
    return _load("CN-TEST-002")


class TestExtractDemographics:
    def test_age_sex(self, raw_001):
        vals, evs = extract_demographics(raw_001, "test.json")
        assert vals["age"] == 72
        assert vals["sex"] == "남성"

    def test_positive_risk_factors(self, raw_001):
        vals, _ = extract_demographics(raw_001)
        assert "hx_htn" in vals["positive_risk_factors"]
        assert "hx_af" in vals["positive_risk_factors"]
        assert "hx_dm" not in vals["positive_risk_factors"]

    def test_evidence_json_paths(self, raw_001):
        _, evs = extract_demographics(raw_001, "src.json")
        paths = [e.json_path for e in evs]
        assert any("age" in p for p in paths)
        assert any("sex" in p for p in paths)

    def test_all_evidence_are_Evidence_instances(self, raw_001):
        _, evs = extract_demographics(raw_001)
        assert all(isinstance(e, Evidence) for e in evs)


class TestExtractEventTimes:
    def test_lnt_fat_arrival(self, raw_001):
        vals, evs = extract_event_times(raw_001)
        assert vals["lnt"] == "2024-01-14T22:00:00"
        assert vals["fat"] == "2024-01-14T22:30:00"
        assert vals["arrival"] == "2024-01-14T23:00:00"

    def test_ia_times(self, raw_001):
        vals, _ = extract_event_times(raw_001)
        assert vals["ia_start"] == "2024-01-15T00:30:00"
        assert vals["ia_end"] == "2024-01-15T01:45:00"

    def test_null_ia_for_iv_patient(self, raw_002):
        vals, _ = extract_event_times(raw_002)
        assert vals["ia_start"] is None
        assert vals["ia_end"] is None


class TestExtractOutcomes:
    def test_initial_nihss(self, raw_001):
        vals, evs = extract_outcomes(raw_001)
        assert vals["initial_nihss"] == 12

    def test_discharge_nihss(self, raw_001):
        vals, _ = extract_outcomes(raw_001)
        assert vals["discharge_nihss"] == 5

    def test_three_month_mrs(self, raw_001):
        vals, _ = extract_outcomes(raw_001)
        assert vals["three_month_mrs"] == 2

    def test_evidence_path_contains_ini_nih(self, raw_001):
        _, evs = extract_outcomes(raw_001, "src.json")
        paths = [e.json_path for e in evs]
        assert any("ini_nih" in p for p in paths)

    def test_all_outcome_keys_present(self, raw_001):
        vals, _ = extract_outcomes(raw_001)
        for key in (
            "initial_nihss",
            "one_day_nihss",
            "discharge_nihss",
            "pre_mrs",
            "discharge_mrs",
            "three_month_mrs",
        ):
            assert key in vals


class TestExtractTreatment:
    def test_tici_values(self, raw_001):
        vals, _ = extract_treatment(raw_001)
        assert vals["pre_tici"] == "0"
        assert vals["post_tici"] == "3"

    def test_thrombolysis_tx(self, raw_001):
        vals, _ = extract_treatment(raw_001)
        assert vals["thrombolysis_tx"] == "IA"

    def test_null_tici_for_iv_patient(self, raw_002):
        vals, _ = extract_treatment(raw_002)
        assert vals["pre_tici"] is None
        assert vals["post_tici"] is None


class TestExtractIntervals:
    def test_arrival_to_puncture(self, raw_001):
        vals, _ = extract_intervals(raw_001)
        assert vals["arrival_to_puncture_minutes"] == pytest.approx(90.0)
        assert vals["arrival_to_puncture_display"] is not None

    def test_lnt_to_puncture(self, raw_001):
        vals, _ = extract_intervals(raw_001)
        assert vals["lnt_to_puncture_minutes"] == pytest.approx(150.0)

    def test_no_ia_gives_none(self, raw_002):
        vals, _ = extract_intervals(raw_002)
        assert vals["arrival_to_puncture_seconds"] is None
        assert vals["arrival_to_puncture_display"] is None

    def test_lnt_to_first_imaging(self, raw_001):
        vals, _ = extract_intervals(raw_001)
        assert vals["lnt_to_first_imaging_minutes"] is not None
        assert vals["lnt_to_first_imaging_minutes"] == pytest.approx(75.0)


class TestExtractStudies:
    def test_study_count(self, raw_001):
        vals, _ = extract_studies(raw_001)
        assert vals["study_count"] == 2

    def test_modality_counts(self, raw_001):
        vals, _ = extract_studies(raw_001)
        assert vals["modality_counts"]["MR"] == 1
        assert vals["modality_counts"]["CT"] == 1

    def test_evidence_datetime_path(self, raw_001):
        _, evs = extract_studies(raw_001, "src.json")
        assert any("study_datetime" in (e.json_path or "") for e in evs)


class TestExtractImagingAI:
    def test_jlk_dwi_found(self, raw_001):
        vals, evs = extract_imaging_ai(raw_001, "JLK-DWI", "src.json")
        assert not vals.get("missing")
        assert len(vals["results"]) >= 1
        metrics = vals["results"][0]["metrics"]
        assert "dwi_lesion_volume_ml" in metrics
        assert metrics["dwi_lesion_volume_ml"] == pytest.approx(4.2)

    def test_jlk_ich_found(self, raw_001):
        vals, _ = extract_imaging_ai(raw_001, "JLK-ICH")
        assert not vals.get("missing")
        assert vals["results"][0]["metrics"]["ich_volume_ml"] == 0.0

    def test_missing_model_returns_missing_flag(self, raw_001):
        vals, evs = extract_imaging_ai(raw_001, "JLK-NONEXISTENT")
        assert vals.get("missing") is True
        assert vals["results"] == []

    def test_evidence_has_observation_time(self, raw_001):
        _, evs = extract_imaging_ai(raw_001, "JLK-DWI", "src.json")
        paths = [e.json_path or "" for e in evs]
        assert any("observation_time" in p for p in paths)


class TestExtractMedications:
    def test_medication_fields(self, raw_001):
        vals, evs = extract_medications(raw_001)
        assert vals["antiplatelet"] == 1
        assert vals["anticoagulant"] == 1
        assert vals["statin"] == 1

    def test_no_anticoagulant_for_iv_patient(self, raw_002):
        vals, _ = extract_medications(raw_002)
        assert vals["anticoagulant"] == 0
