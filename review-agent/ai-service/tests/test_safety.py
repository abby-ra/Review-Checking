"""Cases where the review could otherwise give a wrong or misleading result."""
import re
from pathlib import Path

import pytest

from app.catalog import load_catalog
from app.checks import run_all_checks
from app.crs import ensure_coverage, finalize_code, judge_text_requirements
from app.normalize import normalize_fact, parse_raw_value
from app.pipeline import run_review

from .fake_llm import FakeLLM

SAMPLE = Path(__file__).parent / "sample" / "sample_cb_submission.pdf"
RAW = [{"id": "C-001", "severity": "MANDATORY", "category": "CONSISTENCY", "title": "t", "observation": "o",
        "required": "r"}]


class FailingLLM(FakeLLM):
    def __init__(self, fail_pages=None):
        super().__init__()
        self.fail_pages = fail_pages    # None = every page

    def call_tool(self, *, content, tool_name, **kw):
        if tool_name == "record_page":
            n = int(re.search(r"Page (\d+) of", content[-1]["text"]).group(1))
            if self.fail_pages is None or n in self.fail_pages:
                raise RuntimeError("429 rate limit")
        return super().call_tool(content=content, tool_name=tool_name, **kw)


def _review(llm, tmp_path):
    return run_review(llm=llm, vendor_pdf=str(SAMPLE), design_basis_pdf=None,
                      equipment_type="circuit_breaker", pages_dir=str(tmp_path))


def test_review_fails_when_no_page_can_be_read(tmp_path):
    with pytest.raises(RuntimeError, match="None of the 25 vendor pages"):
        _review(FailingLLM(), tmp_path)


def test_unread_page_does_not_become_a_vendor_fault(tmp_path):
    r = _review(FailingLLM({23}), tmp_path)     # 23 = rating plate
    assert not any(f.get("absence") for f in r["raw_findings"])
    assert any(f["category"] == "CONSISTENCY" for f in r["raw_findings"])
    assert any("page 23 could not be read: Rating plate" in w for w in r["warnings"])
    assert r["summary"].startswith("INCOMPLETE REVIEW: vendor page 23")


def test_downgraded_finding_and_code_are_corrected():
    out = finalize_code(ensure_coverage(
        {"comments": [{"source_ids": ["C-001"], "severity": "ADVISORY"}], "suggested_code": "B"}, RAW))
    assert out["comments"][0]["severity"] == "MANDATORY"
    assert out["suggested_code"] == "C"


def test_code_a_not_kept_when_dropped_finding_is_restored():
    out = finalize_code(ensure_coverage({"comments": [], "suggested_code": "A"}, RAW))
    assert len(out["comments"]) == 1 and out["suggested_code"] == "C"


@pytest.mark.parametrize("comments,code,expected", [
    ([], "A", "A"), ([{"severity": "ADVISORY"}], "A", "B"), ([{"severity": "ADVISORY"}], "B", "B"),
    ([{"severity": "MANDATORY"}], "E", "E"),
])
def test_finalize_code(comments, code, expected):
    assert finalize_code({"comments": comments, "suggested_code": code})["suggested_code"] == expected


@pytest.mark.parametrize("param,value,unit,expected", [
    ("lightning_impulse_withstand", 1050, "kV", 1050),
    ("rated_making_current", 125, "kA", 125),
    ("rated_making_current", 125000, "A", 125),
])
def test_peak_value_without_peak_suffix(param, value, unit, expected):
    cat = load_catalog("circuit_breaker")
    f = normalize_fact({"parameter": param, "raw_value": str(value), "comparator": "=", "value": value, "unit": unit,
                        "page": 4, "page_type": "GTP"}, cat["param_units"])
    assert f["unit_problem"] is None and f["value_n"] == pytest.approx(expected)
    assert not [x for x in run_all_checks([], [f], [], cat)["findings"] if x["parameter"] == param]


def test_wrong_dimension_is_still_flagged():
    units = load_catalog("circuit_breaker")["param_units"]
    assert normalize_fact({"parameter": "lightning_impulse_withstand", "raw_value": "1050", "comparator": "=",
                           "value": 1050, "unit": "mm"}, units)["unit_problem"]


@pytest.mark.parametrize("raw,value,vmax", [
    ("4,000 A", 4000, None), ("1,05,000", 105000, None), ("1,000 to 2,500", 1000, 2500), ("1,050.5", 1050.5, None),
    ("0,125", 0.125, None), ("5,5 to 6,5", 5.5, 6.5), ("10000", 10000, None),
])
def test_thousands_and_decimal_commas(raw, value, vmax):
    p = parse_raw_value(raw)
    assert (p["value"], p["value_max"]) == (value, vmax)


def test_unjudged_requirements_become_warnings():
    class Judge:
        def call_tool(self, **_):
            return {"results": [
                {"req_index": 0, "status": "COMPLIES", "explanation": "", "pages": []},
                {"req_index": 1, "status": "UNCLEAR", "explanation": "Ambiguous.", "pages": []},
                {"req_index": 3, "status": "DEVIATES", "explanation": "No.", "pages": [2]}]}

    reqs = [{"clause": f"Cl. {i}", "page": 1, "raw_value": f"req {i}"} for i in range(4)]
    findings, warnings = judge_text_requirements(Judge(), reqs, [])
    assert len(findings) == 1 and "Cl. 3" in findings[0]["observation"]
    assert len(warnings) == 2 and "Cl. 1" in warnings[0] and "Ambiguous" in warnings[0] and "Cl. 2" in warnings[1]
