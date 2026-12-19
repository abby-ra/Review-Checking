from pathlib import Path

import pytest

from app.catalog import load_catalog
from app.checks import evaluate
from app.normalize import canonical_unit, normalize_fact, normalize_text, parse_raw_value
from app.pipeline import run_review

from .fake_llm import FakeLLM

SAMPLE = Path(__file__).parent / "sample" / "sample_cb_submission.pdf"


# ------------------------------------------------------------ normalisation
@pytest.mark.parametrize("raw,comp,val,vmax,tol", [
    ("</= 50", "<=", 50, None, None),
    ("UPTO 4000A", "<=", 4000, None, None),
    ("6.0 +/- 0.3", "=", 6.0, None, 0.3),
    ("5.5 to 6.5", "range", 5.5, 6.5, None),
    ("≤60m.secs", "<=", 60, None, None),
    ("minimum 80 microns", ">=", 80, None, None),
])
def test_parse_raw_value(raw, comp, val, vmax, tol):
    p = parse_raw_value(raw)
    assert (p["comparator"], p["value"], p["value_max"], p["tolerance"]) == (comp, val, vmax, tol)


def test_units():
    assert canonical_unit("kV (rms)") == "kV"
    assert canonical_unit("Kvp") == "kVp"
    assert canonical_unit("m.secs") == "ms"
    assert canonical_unit("Kg/sq.cm") == "kg/cm2"
    assert canonical_unit("V DC") == "V"
    assert canonical_unit("kg/cm2/m/sec") is None


def test_operating_sequence_text_equal():
    assert normalize_text("O-0.3s-CO-3min-CO") == normalize_text("0-0.3 SEC-CO-3 MIN-CO")


def test_unit_conversion_and_problem():
    units = load_catalog("circuit_breaker")["param_units"]
    f = normalize_fact({"parameter": "break_time", "raw_value": "0.05", "comparator": "<=", "value": 0.05,
                        "unit": "s"}, units)
    assert f["value_n"] == pytest.approx(50)
    w = normalize_fact({"parameter": "wind_speed", "raw_value": "260/80", "comparator": "=", "value": 80,
                        "unit": "kg/cm2/m/sec"}, units)
    assert w["unit_problem"]


def test_evaluate_design_basis():
    req = {"comparator": "<", "value_n": 75}
    assert evaluate(req, {"comparator": "<=", "value_n": 70}) is True
    assert evaluate(req, {"comparator": "<=", "value_n": 100}) is False
    galv = {"comparator": ">=", "value_n": 80}
    assert evaluate(galv, {"comparator": "=", "value_n": 86}) is True
    assert evaluate(galv, {"comparator": "=", "value_n": 65}) is False


# ------------------------------------------------------------ full pipeline on the sample
@pytest.fixture(scope="module")
def result(tmp_path_factory):
    if not SAMPLE.exists():
        pytest.skip("sample PDF not present")
    out = tmp_path_factory.mktemp("pages")
    return run_review(llm=FakeLLM(), vendor_pdf=str(SAMPLE), design_basis_pdf=None,
                      equipment_type="circuit_breaker", pages_dir=str(out))


def _params(result, category):
    return {f["parameter"] for f in result["raw_findings"] if f["category"] == category}


def test_pages_rendered(result, tmp_path_factory):
    assert len(result["pages"]) == 25
    assert result["pages"][9]["page_type"] == "GA_DRAWING"


def test_consistency_catches_crs2_and_crs5(result):
    c = _params(result, "CONSISTENCY")
    # CRS 2: GTP vs GA / rating plate / schematic
    assert {"rated_normal_current", "closing_time", "break_time", "motor_voltage"} <= c
    # CRS 5: SF6 alarm settings GTP vs BOM
    assert "sf6_alarm_pressure" in c
    # same value written differently must NOT be flagged
    assert not {"rated_operating_sequence", "rated_voltage", "lightning_impulse_withstand",
                "sf6_rated_pressure", "creepage_distance", "rated_short_time_current"} & c


def test_rated_current_finding_text(result):
    f = next(f for f in result["raw_findings"] if f["parameter"] == "rated_normal_current")
    assert "2500 A" in f["observation"] and "≤ 4000 A" in f["observation"]
    assert 10 in f["pages"] and 2 in f["pages"]


def test_unit_problem_wind(result):
    assert "wind_speed" in _params(result, "UNIT")


def test_not_stated_crs3_crs7_crs10(result):
    n = _params(result, "NOT_STATED")
    assert {"dead_time_three_phase", "galvanising_thickness", "terminal_static_load"} <= n
    assert "rated_voltage" not in n


def test_missing_documents_crs10_crs17(result):
    titles = " ".join(f["title"] for f in result["raw_findings"] if f["category"] == "MISSING_DOCUMENT")
    assert "Quality assurance plan" in titles
    assert "test reports" in titles
    assert "Support structure" in titles
    assert "GTP" not in titles and "General arrangement" not in titles


def test_crs_coverage_safety_net(result):
    covered = {sid for c in result["comments"] for sid in c["source_ids"]}
    mandatory = {f["id"] for f in result["raw_findings"] if f["severity"] == "MANDATORY"}
    assert mandatory <= covered
    assert result["suggested_code"] == "C"
    assert result["observations"] and result["observations"][0]["page"] == 9
