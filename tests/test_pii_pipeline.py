"""Tests for Korean PII pipeline (Task #7)."""

import pytest
from golden.guardrails.pii_pipeline import (
    drop_excluded_fields,
    scrub_text,
    scrub_dict,
    contains_pii,
)


# ---------------------------------------------------------------------------
# drop_excluded_fields
# ---------------------------------------------------------------------------

class TestDropExcludedFields:
    def test_removes_patient_name(self):
        data = {"patient_name": "홍길동", "patient_id": "CN-001"}
        result = drop_excluded_fields(data)
        assert "patient_name" not in result
        assert result["patient_id"] == "CN-001"

    def test_removes_all_blocked_fields(self):
        data = {
            "patient_name": "홍길동",
            "hospital_name": "서울병원",
            "patient_birth_date": "1980-01-01",
            "uploaded_at": "2024-01-01T00:00:00",
            "created_at": "2024-01-01",
            "modified_at": "2024-01-02",
            "manufacturer": "ACME",
            "institution_name": "연세대학교",
            "nihss_score": 5,
        }
        result = drop_excluded_fields(data)
        assert set(result.keys()) == {"nihss_score"}

    def test_non_excluded_fields_preserved(self):
        data = {"patient_id": "CN-001", "nihss_score": 5, "age": 65}
        result = drop_excluded_fields(data)
        assert result == data

    def test_empty_dict(self):
        assert drop_excluded_fields({}) == {}


# ---------------------------------------------------------------------------
# scrub_text — Korean regex patterns
# ---------------------------------------------------------------------------

class TestScrubText:
    def test_redacts_korean_ssn(self):
        text = "주민번호: 800101-1234567"
        result = scrub_text(text)
        assert "800101-1234567" not in result

    def test_redacts_korean_mobile(self):
        text = "연락처: 010-1234-5678"
        result = scrub_text(text)
        assert "010-1234-5678" not in result

    def test_redacts_korean_landline(self):
        text = "전화: 02-1234-5678"
        result = scrub_text(text)
        assert "02-1234-5678" not in result

    def test_empty_string_passthrough(self):
        assert scrub_text("") == ""
        assert scrub_text("   ") == "   "

    def test_clinical_text_without_pii_unchanged(self):
        text = "NIHSS 점수는 8점이며 mRS는 3입니다."
        result = scrub_text(text)
        # Clinical terms should survive
        assert "NIHSS" in result
        assert "mRS" in result


# ---------------------------------------------------------------------------
# contains_pii
# ---------------------------------------------------------------------------

class TestContainsPii:
    def test_detects_ssn(self):
        assert contains_pii("주민번호 800101-1234567") is True

    def test_detects_phone(self):
        assert contains_pii("010-9999-8888") is True

    def test_no_pii_in_clinical_text(self):
        assert contains_pii("NIHSS 8, mRS 3") is False

    def test_empty_string(self):
        assert contains_pii("") is False


# ---------------------------------------------------------------------------
# scrub_dict — recursive
# ---------------------------------------------------------------------------

class TestScrubDict:
    def test_drops_excluded_and_scrubs_values(self):
        data = {
            "patient_name": "홍길동",
            "patient_id": "CN-001",
            "contact": "010-1234-5678",
        }
        result = scrub_dict(data)
        assert "patient_name" not in result
        assert result["patient_id"] == "CN-001"
        assert "010-1234-5678" not in result.get("contact", "")

    def test_recursive_nested_dict(self):
        data = {
            "patient_id": "CN-001",
            "info": {
                "patient_name": "홍길동",
                "nihss": 5,
            },
        }
        result = scrub_dict(data)
        assert "patient_name" not in result["info"]
        assert result["info"]["nihss"] == 5

    def test_list_of_dicts(self):
        data = {
            "records": [
                {"patient_name": "A", "score": 1},
                {"patient_name": "B", "score": 2},
            ]
        }
        result = scrub_dict(data)
        for rec in result["records"]:
            assert "patient_name" not in rec

    def test_drop_fields_false_keeps_excluded(self):
        data = {"patient_name": "홍길동", "score": 5}
        result = scrub_dict(data, drop_fields=False, scrub_values=False)
        assert "patient_name" in result

    def test_scrub_values_false_preserves_raw_strings(self):
        data = {"note": "전화: 010-1234-5678", "score": 3}
        result = scrub_dict(data, drop_fields=False, scrub_values=False)
        assert result["note"] == "전화: 010-1234-5678"
