import copy
import json
from pathlib import Path

import pytest

from irr_walk import ValidationError, dual_metric_report, load_fixture, revalue_counterfactual

DATA = Path(__file__).resolve().parents[1] / "data" / "opening_case"
ORACLE = json.loads((DATA / "oracle.json").read_text())["dual_metric"]
FX = DATA / "dual_metric_fixture.json"


def test_dual_metric_matches_closed_form_oracle():
    rep = dual_metric_report(load_fixture(FX))
    for scen in ("+200bp", "-200bp"):
        for k, v in ORACLE[scen].items():
            assert rep[scen][k] == pytest.approx(v, abs=1e-9), (scen, k)


def test_metrics_tell_different_stories():
    rep = dual_metric_report(load_fixture(FX))["+200bp"]
    assert rep["EARN_SENS_12M"] == pytest.approx(-1.0)
    assert rep["EV_SENS_contractual"] < -8.6 and rep["EV_SENS_behavioural"] > -1.0
    assert abs(rep["EV_SENS_contractual"]) > 9 * abs(rep["EV_SENS_behavioural"])


def test_beta_override_moves_only_earnings():
    fx = load_fixture(FX)
    o = {"positions": {"DEP-001": {"beta": 0.3}}}
    assert revalue_counterfactual(fx, "EARN_SENS_12M", 200, o) == pytest.approx(-0.6)
    assert revalue_counterfactual(fx, "EV_SENS", 200, o) == pytest.approx(ORACLE["+200bp"]["EV_SENS_behavioural"])


def test_three_year_loan_separates_the_measures():
    fx = load_fixture(FX)
    o = {"positions": {"LOAN-001": {"maturity_years": 3}}}
    assert revalue_counterfactual(fx, "EARN_SENS_12M", 200, o) == pytest.approx(-1.0)
    assert revalue_counterfactual(fx, "EV_SENS", 200, o) > 0


def test_units_horizons_owners_required():
    raw = json.loads(FX.read_text())
    bad = copy.deepcopy(raw); bad["metrics"]["EV_SENS"]["owner"] = ""
    p = FX.parent / "_tmp_bad_fixture.json"
    p.write_text(json.dumps(bad))
    try:
        with pytest.raises(ValidationError, match="owner"):
            load_fixture(p)
    finally:
        p.unlink()


def test_unknown_metric_rejected():
    with pytest.raises(ValidationError):
        revalue_counterfactual(load_fixture(FX), "VAR", 200)
