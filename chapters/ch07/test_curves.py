"""Chapter 7 tests: curve grid, units, interpolation, off-grid reset repair, scenarios, curve diff (Rajesh Ranjan Mahapatra)."""
import datetime as dt
import importlib.util
import json
import math
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import cash_flows as cf
from irr_walk import curves as cv
from irr_walk.close_calendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
D7 = ROOT / "data" / "ch07"
CAL = Calendar.load(ROOT / "data" / "ch05")
Q = cv.load_quotes(D7 / "curve_quotes.csv")
POL = cv.load_policy(D7)
SC = cv.load_scenarios(D7 / "scenarios.json")


def lab():
    spec = importlib.util.spec_from_file_location("ch07lab", ROOT / "labs" / "ch07_curves.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def b():
    return cv.build(Q, "CRV-XTS-20270129", CAL)


def test_pillar_dates_roll_on_the_calendar(b):
    d = {p[0]: p[1] for p in b.pillars}
    assert d["ON"] == dt.date(2027, 2, 1) and d["1M"] == dt.date(2027, 2, 26) and d["12M"] == dt.date(2028, 1, 31)


def test_deposit_discount_factor_exact(b):
    ten, d, t, df = b.pillars[3]
    assert abs(df - float(1 / (1 + F(33, 1000) * F(181, 365)))) < 1e-15


def test_units_round_trip(b):
    t = b.pillars[0][2]
    df = b.pillars[0][3]
    assert abs(cv.to_unit(df, t, "simple") - 0.0335) < 1e-12
    for u in cv.UNITS:
        r = cv.to_unit(df, t, u)
        back = {"annual": (1 + r) ** -t, "continuous": math.exp(-r * t), "simple": 1 / (1 + r * t)}[u]
        assert abs(back - df) < 1e-14
    with pytest.raises(cv.CurveError):
        cv.to_unit(df, t, "bp")


def test_forward_from_two_deposits_exact(b):
    o = json.loads((D7 / "oracle.json").read_text())
    f = F(o["forward_6x12_exact"])
    assert abs(b.forward(b.pillars[3][1], b.pillars[4][1]) - float(f)) < 1e-12
    q6, q12 = F(33, 1000), F(336, 10000)
    assert (1 + q6 * F(181, 365)) * (1 + f * F(186, 365)) == 1 + q12 * F(367, 365)


def test_methods_agree_on_pillars_and_differ_between(b):
    lz = b.with_method("linear_zero")
    for p in b.pillars:
        assert abs(b.df(p[2]) - lz.df(p[2])) < 1e-14
    t = b.t_of(dt.date(2027, 10, 29))
    assert abs(b.df(t) - lz.df(t)) > 1e-6


def test_log_df_gives_flat_forwards_between_pillars(b):
    f1 = b.forward(dt.date(2027, 7, 29), dt.date(2027, 9, 29))
    f2 = b.forward(dt.date(2027, 9, 29), dt.date(2027, 11, 29))
    cont = lambda d1, d2: -math.log(b.df_on(d2) / b.df_on(d1)) / (b.t_of(d2) - b.t_of(d1))
    assert abs(cont(dt.date(2027, 7, 29), dt.date(2027, 9, 29)) - cont(dt.date(2027, 9, 29), dt.date(2027, 11, 29))) < 1e-12
    assert abs(f1 - f2) < 1e-5


def test_off_grid_reset_forward_repaired(b):
    m = lab()
    s, e = dt.date(2027, 10, 29), dt.date(2028, 1, 31)
    assert abs(m.forward_repaired(b, s, e) - b.forward(s, e)) < 1e-14
    assert abs(m.forward_as_found(b, s, e) - b.forward(s, e)) * 1e4 > 5
    on = (dt.date(2027, 4, 29), dt.date(2027, 7, 29))
    assert abs(m.forward_as_found(b, *on) - b.forward(*on)) < 1e-12


def test_scenarios_exact_at_pillars(b):
    for sid in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP"):
        s = b.shifted(SC[sid])
        for i, p in enumerate(b.pillars):
            assert abs((s.pillar_zero(i) - b.pillar_zero(i)) * 1e4 - cv.scenario_bp(SC[sid], p[0])) < 1e-8


def test_scenario_missing_pillar_rejected(b):
    with pytest.raises(cv.CurveError):
        b.shifted({"scenario_id": "BAD", "pillar_bp": {"ON": 10}})


def test_diff_acceptance(b):
    a = cv.build(Q, "CRV-XTS-20270128", CAL)
    d = cv.curve_diff(a, b, POL)
    assert abs(d["mean_bp"]) < 1 and not d["average_alert"]
    assert d["flags"] == ["ON", "1M"] and d["max"]["tenor"] == "ON" and d["max"]["bp"] > 25


def test_diff_refuses_currencies(b):
    with pytest.raises(cv.CurveError, match="different currencies"):
        cv.curve_diff(b, cv.build(Q, "CRV-XTR-20270129", CAL), POL)


def test_loader_refuses_units(tmp_path):
    f = tmp_path / "q.csv"
    f.write_text((D7 / "curve_quotes.csv").read_text().replace("3.35,pct", "335,bp", 1))
    with pytest.raises(cv.CurveError):
        cv.load_quotes(f)


def test_curve_rejects_bad_pillars():
    with pytest.raises(cv.CurveError):
        cv.Curve("X", "XTS", dt.date(2027, 1, 29), [("1M", None, 0.1, 0.99), ("ON", None, 0.05, 0.999)])
    with pytest.raises(cv.CurveError):
        cv.Curve("X", "XTS", dt.date(2027, 1, 29), [("ON", None, 0.01, 0.999)], method="cubic")


def test_projection_uses_forwards_and_pv_matches_oracle(b):
    o = json.loads((D7 / "oracle.json").read_text())
    pf = cf.load_portfolio(ROOT / "data" / "ch06")
    ev = cf.load_events(ROOT / "data" / "ch06" / "events.csv", pf)
    rows = cv.project_floating(cf.tape(pf, pf["closing_date"], ev), b, {})
    assert sum(1 for r in rows if r["status"] == "FORWARD") == 3
    assert abs(cv.pv(rows, b) - o["tape_pv"]["base"]) < 1e-6


def test_negative_rates_allowed_but_visible():
    x = cv.build(Q, "CRV-XTR-20270129", CAL).shifted(SC["SCN-PAR-DN-200"])
    assert x.pillars[0][3] > 1.0
    with pytest.raises(cv.CurveError):
        cv.build(Q, "CRV-XTR-20270129", CAL).shifted({"scenario_id": "X", "parallel_bp": -20000})


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch07_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH07 ORACLE CHECK: PASS" in p.stdout


def test_cli_rejection_exit_code():
    p = subprocess.run([sys.executable, "-m", "irr_walk", "curves", "data/ch07", "--diff", "CRV-XTS-20270129,CRV-XTR-20270129"],
                       cwd=ROOT, capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})
    assert p.returncode == 2 and "REJECTED" in p.stdout


def test_parallel_scenario_names_match_their_shifts():
    for sid, s in SC.items():
        if s["kind"] == "parallel":
            size = int(sid.rsplit("-", 1)[1])
            sign = 1 if "-UP-" in sid else -1
            assert s["parallel_bp"] == sign * size, sid
