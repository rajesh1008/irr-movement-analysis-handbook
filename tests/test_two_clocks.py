"""Chapter 2, Two clocks for rates (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from irr_walk import ValidationError
from irr_walk import two_clocks as tc

ROOT = Path(__file__).resolve().parents[1]
D2 = ROOT / "data" / "ch02"
ORACLE = json.loads((D2 / "oracle.json").read_text())
FX = tc.load_fixture(D2 / "two_clocks_fixture.json")
UP = FX["scenarios"]["SCN-PAR-UP-200"]
DN = FX["scenarios"]["SCN-PAR-DN-200"]
D0 = "2026-12-31"
MS = ROOT / "manuscript" / "part1" / "ch02_two_clocks.md"


def fx(name):
    return tc.load_fixture(D2 / f"{name}_fixture.json")


def run_cli(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "irr_walk", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def probe(name):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, str(ROOT / "labs" / "ch02_two_clocks.py"), name], cwd=ROOT, env=env,
                          capture_output=True, text=True, check=True).stdout


# ---- calendar arithmetic -------------------------------------------------------------------------------

@pytest.mark.parametrize("d,n,exp", [("2027-01-31", 1, "2027-02-28"), ("2027-02-28", 1, "2027-03-31"),
                                     ("2028-01-31", 1, "2028-02-29"), ("2026-12-31", 12, "2027-12-31"),
                                     ("2027-01-15", 1, "2027-02-15"), ("2027-03-31", -1, "2027-02-28")])
def test_add_months_month_end_rule(d, n, exp):
    assert tc.add_months(tc.parse_date(d), n).isoformat() == exp


def test_quarterly_schedule_of_loan():
    p = FX["positions"][0]
    assert [x.isoformat() for x in tc.pay_dates(p)] == ["2026-09-30", "2026-12-31", "2027-03-31", "2027-06-30",
                                                       "2027-09-30", "2027-12-31", "2028-03-31", "2028-06-30"]


def test_curve_interpolation_and_flat_extrapolation():
    c = tc.Curve([(0, 0.04), (1, 0.0425), (2, 0.045)])
    assert c.zero(0.5) == pytest.approx(0.04125)
    assert c.zero(30) == pytest.approx(0.045)
    assert c.df(0) == 1.0


# ---- oracle agreement ----------------------------------------------------------------------------------

CASES = [("base_12m_up200", "two_clocks", D0, 12, UP, "CRV-20261231"),
         ("base_12m_dn200", "two_clocks", D0, 12, DN, "CRV-20261231"),
         ("leap_20271231_12m_up200", "two_clocks", "2027-12-31", 12, UP, "CRV-20271231"),
         ("sign_split_12m_up200", "sign_split", D0, 12, UP, "CRV-20261231"),
         ("sign_split_60m_up200", "sign_split", D0, 60, UP, "CRV-20261231"),
         ("mutual_12m_up200", "mutual_fix_end", D0, 12, UP, "CRV-20261231"),
         ("mutual_24m_up200", "mutual_fix_end", D0, 24, UP, "CRV-20261231"),
         ("act360_12m_up200", "cross_border_act360", D0, 12, UP, "CRV-20261231"),
         ("jan_unchanged", "two_clocks", "2027-01-31", 12, UP, "CRV-20270131"),
         ("jan_steep", "two_clocks", "2027-01-31", 12, UP, "CRV-20270131-STEEP")]


@pytest.mark.parametrize("key,name,d0,h,scn,curve", CASES)
def test_engine_matches_independent_oracle(key, name, d0, h, scn, curve):
    w = tc.two_horizon_worksheet(fx(name), d0, h, scn, curve)
    o = ORACLE[key]
    assert w["EARN_SENS"] == pytest.approx(o["EARN_SENS"], abs=1e-9)
    assert w["EV_SENS"] == pytest.approx(o["EV_SENS"], abs=1e-9)
    assert w["ev_base"] == pytest.approx(o["EV"], abs=1e-9)
    assert w["nii_base"] == pytest.approx(o["NII_base"], abs=1e-9)
    assert w["horizon_days"] == o["days"]
    for r in w["rows"]:
        assert r["earn_sens"] == pytest.approx(o["rows"][r["position_id"]]["earn_sens"], abs=1e-9)
        assert r["ev_sens"] == pytest.approx(o["rows"][r["position_id"]]["ev_sens"], abs=1e-9)


def test_slide_matches_oracle():
    got = {str(r["horizon_months"]): r["EARN_SENS"] for r in tc.slide_horizon(FX, D0, [3, 6, 12, 18, 19, 24, 36], UP)}
    for k, v in ORACLE["slide_up200"].items():
        assert got[k] == pytest.approx(v, abs=1e-9), k


def test_stored_oracle_is_fresh():
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch02_oracle.py"), "--check"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "PASS" in out.stdout


def test_oracle_does_not_import_the_engine():
    src = (ROOT / "tools" / "derive_ch02_oracle.py").read_text()
    assert "import irr_walk" not in src and "from irr_walk" not in src


# ---- the chapter's claims ------------------------------------------------------------------------------

def test_hand_figures_of_the_base_worksheet():
    w = tc.two_horizon_worksheet(FX, D0, 12, UP)
    assert w["EARN_SENS"] == pytest.approx(-2.0) and w["nii_base"] == pytest.approx(1.0)
    loan = w["rows"][0]
    assert loan["earn_sens"] == 0.0 and loan["ev_sens"] == pytest.approx(-2.771997, abs=1e-6)
    assert w["EV_SENS"] == pytest.approx(-2.772257, abs=1e-6)


def test_earnings_freeze_after_the_reset_and_value_is_window_free():
    s = tc.slide_horizon(FX, D0, [18, 24, 36], UP)
    assert s[0]["EARN_SENS"] == pytest.approx(s[1]["EARN_SENS"]) == pytest.approx(s[2]["EARN_SENS"])
    assert s[0]["EARN_SENS"] == pytest.approx(-2 * 547 / 365)
    assert len({round(r["EV_SENS"], 12) for r in s}) == 1


def test_window_ending_on_maturity_has_no_replacement_days():
    r18 = {x["position_id"]: x for x in tc.two_horizon_worksheet(FX, D0, 18, UP)["rows"]}
    r19 = {x["position_id"]: x for x in tc.two_horizon_worksheet(FX, D0, 19, UP)["rows"]}
    assert r18["LOAN-201"]["replacement_days"] == 0 and r19["LOAN-201"]["replacement_days"] == 31


def test_leap_year_window_has_366_days():
    w = tc.two_horizon_worksheet(FX, "2027-12-31", 12, UP)
    assert w["horizon_days"] == 366
    fund = next(r for r in w["rows"] if r["position_id"] == "FUND-201")
    assert fund["earn_sens"] == pytest.approx(-2 * 366 / 365)


def test_act360_changes_earnings_by_the_basis_ratio():
    w = tc.two_horizon_worksheet(fx("cross_border_act360"), D0, 12, UP)
    assert w["EARN_SENS"] == pytest.approx(-2 * 365 / 360)


def test_acceptance_challenge_value_moves_with_contractual_interest_unchanged():
    for curve in ("CRV-20270131", "CRV-20270131-STEEP"):
        c = tc.compare_dates(FX, D0, "CRV-20261231", "2027-01-31", curve, 12, UP)
        assert c["contractual_interest_unchanged"]
        assert c["moves"]["EARN_SENS"] == pytest.approx(0.0, abs=1e-12)
        assert c["moves"]["nii_base"] == pytest.approx(0.0, abs=1e-12)
        assert abs(c["moves"]["EV"]) > 0.1 and abs(c["moves"]["EV_SENS"]) > 0.1


def test_signs_can_disagree_and_the_pencil_rule_predicts_it():
    w = tc.two_horizon_worksheet(fx("sign_split"), D0, 12, UP)
    assert w["signs"] == "-/+" and w["signs_disagree"] and w["prediction"]["predicted_signs"] == "-/+"
    w60 = tc.two_horizon_worksheet(fx("sign_split"), D0, 60, UP)
    assert w60["signs"] == "+/+" and not w60["signs_disagree"]


def test_down_shock_is_not_assumed_symmetric_but_is_here():
    up = tc.two_horizon_worksheet(FX, D0, 12, UP)
    dn = tc.two_horizon_worksheet(FX, D0, 12, DN)
    assert dn["EARN_SENS"] == pytest.approx(-up["EARN_SENS"])
    assert dn["EV_SENS"] > -up["EV_SENS"]          # convexity: the fall is smaller than the rise


def test_flow_map_principal_never_earns_and_replacements_never_value():
    rows = tc.classify_flows(FX, D0, 12)
    assert all(r["earnings"] == 0 for r in rows if r["flow"] == "principal")
    assert all(not r["value"] for r in rows if r["flow"] in ("rollover interest", "replacement interest"))
    nii = sum((1 if r["position_id"].startswith("LOAN") else -1) * r["earnings"] for r in rows)
    assert nii == pytest.approx(tc.two_horizon_worksheet(FX, D0, 12, UP)["nii_base"])


def test_flow_on_reporting_date_has_settled():
    cal = tc.contractual_calendar(FX["positions"][0], "2027-03-31", tc.market_curve(FX, "CRV-20270331"))
    assert cal[0]["date"].isoformat() == "2027-06-30"


def test_mid_month_demand_value_includes_past_fixings():
    cal = tc.contractual_calendar(FX["positions"][1], "2027-01-15", tc.market_curve(FX, "CRV-20270115"), UP)
    assert cal[0]["days_before_d0"] == 15
    assert cal[0]["amount"] == pytest.approx(100 * (0.04 * 15 + 0.06) / 365)


def test_margin_identity_and_link_between_clocks():
    assert "difference +0.00e+00" in probe("margin-identity") or "difference -0.00e+00" in probe("margin-identity")
    out = probe("discounted-earnings")
    m = re.search(r"difference ([+-][\d.e+-]+)", out)
    assert abs(float(m.group(1))) < 1e-9


def test_carry_decomposition_closes():
    out = probe("carry")
    m = re.search(r"residual ([+-][\d.e+-]+)", out)
    assert abs(float(m.group(1))) < 1e-9
    assert "PV(31 Jan) = 101.872050" in out


def test_reset_survives_into_value_replacement_does_not():
    out = probe("reset-vs-maturity").splitlines()
    a, b = out[1].split()[-4:], out[2].split()[-4:]
    assert a[:3] == b[:3] and a[3] != b[3]


def test_mutual_pass_through_moves_value_not_12m_earnings():
    rows = [l.split() for l in probe("mutual-beta").splitlines()[1:]]
    assert {r[1] for r in rows} == {"-1.000000"} and len({r[3] for r in rows}) == 3


def test_cash_basis_is_a_false_friend():
    assert "H=20m to 2028-08-31: LOAN-201 accrual basis +0.339726 | cash basis (replacement coupons paid in window) +0.000000" in probe("cash-vs-accrual")


# ---- rejection paths -----------------------------------------------------------------------------------

def _bad(mutate):
    raw = json.loads((D2 / "two_clocks_fixture.json").read_text())
    mutate(raw)
    return raw


@pytest.mark.parametrize("mutate,msg", [
    (lambda f: f["positions"][0].update(currency="XXX"), "translate"),
    (lambda f: f["positions"][0].update(maturity="2028-05-15"), "payment schedule"),
    (lambda f: f["positions"][0].update(reset={"date": "2027-02-14", "base_rate": 0.05}), "reset date"),
    (lambda f: f["positions"][0].update(day_count="30/360"), "day count"),
    (lambda f: f["positions"][0].update(kind="floating"), "kind"),
    (lambda f: f["positions"][1].update(balance=0), "balance"),
    (lambda f: f["metrics"]["EV_SENS"].update(owner=""), "owner"),
    (lambda f: f["market_curves"]["CRV-20261231"].update(pillars=[[1, 0.04]]), "pillar at 0"),
    (lambda f: f["positions"][0].update(start="2029-01-01"), "start must be before"),
])
def test_fixture_rejections(mutate, msg):
    with pytest.raises(ValidationError, match=msg):
        tc.validate_fixture(_bad(mutate))


def test_stale_and_ambiguous_curves_rejected():
    with pytest.raises(ValidationError, match="not the reporting date"):
        tc.two_horizon_worksheet(FX, "2027-01-31", 12, UP, "CRV-20261231")
    with pytest.raises(ValidationError, match="name one"):
        tc.two_horizon_worksheet(FX, "2027-01-31", 12, UP)
    with pytest.raises(ValidationError, match="no market curve"):
        tc.two_horizon_worksheet(FX, "2027-02-28", 12, UP)


def test_other_rejections():
    with pytest.raises(ValidationError, match="positive number of months"):
        tc.two_horizon_worksheet(FX, D0, 0, UP)
    with pytest.raises(ValidationError, match="after the opening date"):
        tc.compare_dates(FX, "2027-01-31", "CRV-20270131", D0, "CRV-20261231", 12, UP)
    with pytest.raises(ValidationError, match="exactly one"):
        tc.two_horizon_worksheet(FX, D0, 12, {"scenario_id": "X", "parallel_bp": 1, "pillar_bp": {"0": 1}})
    late = copy.deepcopy(FX)
    late["positions"][0]["start"] = "2027-03-31"
    late["positions"][0]["maturity"] = "2028-03-31"
    with pytest.raises(ValidationError, match="starts after the reporting date"):
        tc.two_horizon_worksheet(late, D0, 12, UP)


def test_with_overrides_never_mutates_the_original():
    before = json.dumps(FX, sort_keys=True)
    tc.with_overrides(FX, {"LOAN-201": {"rate": 0.07}})
    assert json.dumps(FX, sort_keys=True) == before


def test_non_parallel_scenario_interpolates():
    s = {"scenario_id": "SCN-STEEPEN", "pillar_bp": {"0": 0, "2": 100}}
    w = tc.two_horizon_worksheet(FX, D0, 12, s)
    assert w["EARN_SENS"] == pytest.approx(0.0, abs=1e-12)   # overnight unshifted, loan does not reprice in 12m
    assert w["EV_SENS"] < 0


# ---- command line --------------------------------------------------------------------------------------

def test_cli_worksheet_and_exit_codes():
    ok = run_cli("two-clocks", "data/ch02/two_clocks_fixture.json")
    assert ok.returncode == 0 and "EARN_SENS_12M" in ok.stdout and "-2.772257" in ok.stdout
    bad = run_cli("two-clocks", "data/ch02/two_clocks_fixture.json", "--date", "2027-01-31")
    assert bad.returncode == 2 and "REJECTED" in bad.stderr
    unk = run_cli("two-clocks", "data/ch02/two_clocks_fixture.json", "--scenario", "SCN-NOPE")
    assert unk.returncode == 2


# ---- manuscript ----------------------------------------------------------------------------------------

@pytest.mark.skipif(not MS.exists(), reason="chapter 2 not assembled yet")
def test_ch02_manuscript_assembled_and_clean():
    text = MS.read_text(encoding="utf-8")
    assert "@@RUN" not in text and "PROVISIONAL" not in text and "Rajesh Ranjan Mahapatra" in text
    for n in range(1, 14):
        assert f"## 2.{n} " in text
    assert "[exit code" not in text.split("## 2.9 ")[0] or "REJECTED" in text


def test_no_repeated_long_sentences_across_chapters():
    texts = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "manuscript").rglob("*.md"))]
    sents = []
    for t in texts:
        body = re.sub(r"~~~.*?~~~", "", t, flags=re.S)
        sents += [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if len(s.split()) >= 12 and not s.lstrip().startswith("|")]
    seen, dup = set(), set()
    for s in sents:
        (dup if s in seen else seen).add(s)
    assert not dup, sorted(dup)[:3]
