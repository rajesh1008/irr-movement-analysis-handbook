"""Chapter 10 tests: economic value sensitivity, decomposition, behavioural cash flows and separation from earnings
(Rajesh Ranjan Mahapatra)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from irr_walk import earnings as er
from irr_walk import value as vl

ROOT = Path(__file__).resolve().parents[1]
D10 = ROOT / "data" / "ch10"
TAPE6 = {"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001"}


@pytest.fixture(scope="module")
def bk():
    return vl.Book(D10)


@pytest.fixture(scope="module")
def cb(bk):
    return bk.curve()


def test_chapter7_closing_tape_value_is_reproduced(bk, cb):
    rows = vl.flows(bk, cb, cb, False, include=TAPE6)
    assert round(vl.pv(rows, cb), 2) == 653038.03


def test_chapter7_parallel_up_change_is_reproduced(bk):
    assert round(vl.sensitivity(bk, "SCN-PAR-UP-200", include=TAPE6)["ev_sens"], 2) == -45993.54


def test_book_value_is_sum_of_parts(bk, cb):
    rows = vl.flows(bk, cb, cb, False)
    parts = sum(vl.pv(vl.flows(bk, cb, cb, False, include={i}), cb) for i in {r["position_id"] for r in rows})
    assert abs(vl.pv(rows, cb) - parts) < 1e-6
    assert round(vl.pv(rows, cb), 2) == 1691594.83


def test_headline_ev_sens(bk):
    r = vl.sensitivity(bk, "SCN-PAR-UP-200")
    assert round(r["ev_sens"], 2) == -74414.84 and round(r["discount_only"], 2) == -99174.32
    assert round(r["cash_flow_after_discount"], 2) == 24759.48


def test_decomposition_adds_up_in_both_orders(bk):
    for sid in bk.policy["scenarios"]:
        for beh in (False, True):
            r = vl.sensitivity(bk, sid, beh)
            assert abs(r["discount_only"] + r["cash_flow_after_discount"] - r["ev_sens"]) < 1e-6
            assert abs(r["cash_flow_first"] + r["discount_after_cash_flow"] - r["ev_sens"]) < 1e-6
            assert abs(r["interaction"] - (r["cash_flow_after_discount"] - r["cash_flow_first"])) < 1e-6


def test_fixed_instrument_has_no_cash_flow_change(bk):
    r = vl.sensitivity(bk, "SCN-PAR-UP-200", include={"NT-0006"})
    assert r["cash_flow_after_discount"] == 0.0 and abs(r["interaction"]) < 1e-9
    assert r["ev_sens"] == r["discount_only"] and round(r["ev_sens"], 2) == -25189.33


def test_floating_loan_discount_only_is_misleading(bk):
    r = vl.sensitivity(bk, "SCN-PAR-UP-200", include={"LN-0005"})
    assert abs(r["ev_sens"]) < abs(r["discount_only"]) / 4


def test_identity_scenario_is_exactly_zero(bk):
    for beh in (False, True):
        r = vl.sensitivity(bk, "SCN-BASE", beh)
        assert r["ev_sens"] == 0.0 and r["discount_only"] == 0.0 and r["cash_flow_first"] == 0.0


def test_zero_shaped_scenario_is_exactly_zero(bk):
    assert vl.sensitivity(bk, "SCN-ZERO-SHAPED")["ev_sens"] == 0.0


def test_note_pays_nothing_inside_the_horizon(bk, cb):
    rows = vl.flows(bk, cb, cb, False, include={"NT-0006"})
    assert all(r["pay_date"] > bk.horizon_end for r in rows)
    e = vl.note_earnings(bk, None, None)["NT-0006"]
    assert e["delta"] == 0.0 and e["cash_inside_horizon"] == 0 and round(e["base"], 2) == 16400.00


def test_sensitivity_separation_signs_differ_on_every_policy_scenario(bk):
    eb = er.Book(ROOT / "data" / "ch09")
    ids = TAPE6 | {"LN-0005"}
    for sid, pid in (("SCN-PAR-UP-200", "PAIR-PAR-UP-200"), ("SCN-PAR-DN-200", "PAIR-PAR-DN-200"), ("SCN-TWIST-STEEP", "PAIR-TWIST-STEEP"), ("SCN-SHORT-UP-100", "PAIR-SHORT-UP-100")):
        e = er.run_pair(eb, pid)["consolidation"]["delta"]
        v = vl.sensitivity(bk, sid, include=ids)["ev_sens"]
        assert e * v < 0
    assert round(er.run_pair(eb, "PAIR-PAR-UP-200")["consolidation"]["delta"], 2) == 14696.11


def test_ev_sens_does_not_depend_on_the_earnings_horizon_setting(bk):
    a = vl.sensitivity(bk, "SCN-PAR-UP-200")["ev_sens"]
    bk2 = vl.Book(D10)
    bk2.policy["earnings_horizon_months"] = 6
    bk2.horizon_end = vl.cf.add_months(bk2.as_of, 6, False)
    assert vl.sensitivity(bk2, "SCN-PAR-UP-200")["ev_sens"] == a


def test_horizon_split_adds_to_total(bk, cb):
    rows = vl.flows(bk, cb, cb, False)
    h = vl.horizon_split(bk, rows, cb)
    assert abs(h["inside"] + h["after"] - vl.pv(rows, cb)) < 1e-6 and h["after"] > 2_000_000


def test_flows_after_as_of_only(bk, cb):
    assert all(r["pay_date"] > bk.as_of for r in vl.flows(bk, cb, cb, True))


def test_future_curve_is_refused(bk):
    cs = bk.curve()
    with pytest.raises(vl.ValueError_, match="infeasible state"):
        vl.flows(bk, cs, cs, False, as_of=vl.cf._date("2027-01-28"))


def test_deposit_behaviour_has_franchise_value(bk, cb):
    bal = 1430000.0
    be = vl.deposit_flows(bk, cb, cb, bal)
    st = [x for x in vl.flows(bk, cb, cb, False) if x["position_id"] == "DP-0002"]
    assert vl.pv(be, cb) - vl.pv(st, cb) > 100000
    prin = -sum(x["amount"] for x in be if x["kind"] == "PRIN")
    assert abs(prin - bal) < 1e-6


def test_deposit_beta_one_nearly_removes_value_change(bk):
    r0 = vl.sensitivity(bk, "SCN-PAR-UP-200", True, {"DP-0002"}, 0.0)["ev_sens"]
    r1 = vl.sensitivity(bk, "SCN-PAR-UP-200", True, {"DP-0002"}, 1.0)["ev_sens"]
    assert r0 > 70000 and abs(r1) < 3000


def test_mortgage_cpr_follows_the_incentive(bk):
    assert abs(vl.mortgage_cpr(bk, bk.curve())["cpr"] - 0.0556) < 1e-9
    assert vl.mortgage_cpr(bk, bk.curve("SCN-PAR-UP-200"))["cpr"] == 0.0
    assert vl.mortgage_cpr(bk, bk.curve("SCN-PAR-DN-200"))["cpr"] > 0.13


def test_mortgage_with_zero_cpr_matches_the_tape(bk, cb):
    tape = [x for x in vl.flows(bk, cb, cb, False) if x["position_id"] == "LN-0002"]
    bal = vl.cf.balance_at(bk.pf, "LN-0002", bk.as_of, bk.events)
    rows = vl.bh.mortgage_projection(bal, "0.048", 29, vl._d("2027-02-01"), 29, 0.0, bk.cal)
    assert abs(sum(float(r["interest"] + r["scheduled"]) for r in rows) - sum(x["amount"] for x in tape)) < 0.05


def test_convexity_asymmetry(bk):
    bk.scen["SCN-T-UP"] = {"scenario_id": "SCN-T-UP", "kind": "parallel", "parallel_bp": 200}
    up, dn = vl.sensitivity(bk, "SCN-PAR-UP-200")["ev_sens"], vl.sensitivity(bk, "SCN-PAR-DN-200")["ev_sens"]
    assert up < 0 < dn and up + dn > 0


def test_key_rate_sum_close_to_parallel(bk):
    tot = 0.0
    for t in ("ON", "1M", "3M", "6M", "12M", "2Y", "3Y", "5Y", "7Y", "10Y"):
        sc = vl.pillar_scenario({t: 100})
        bk.scen[sc["scenario_id"]] = sc
        tot += vl.sensitivity(bk, sc["scenario_id"])["ev_sens"]
    bk.scen["SCN-P100"] = {"scenario_id": "SCN-P100", "kind": "parallel", "parallel_bp": 100}
    par = vl.sensitivity(bk, "SCN-P100")["ev_sens"]
    assert abs(par - tot) < 0.01 * abs(par)


def test_unknown_scenario_rejected(bk):
    with pytest.raises(vl.ValueError_):
        vl.sensitivity(bk, "SCN-NOPE")


def test_missing_fixing_rejected(bk, cb):
    bk2 = vl.Book(D10)
    bk2.loan = {**bk2.loan, "fixings": {}}
    with pytest.raises(vl.ValueError_, match="no fixing"):
        vl.loan_flows(bk2, cb)


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch10_oracle.py"), "--check"], capture_output=True, text=True)
    assert p.returncode == 0 and "CH10 ORACLE CHECK: PASS" in p.stdout


def test_cli_rejects_future_curve():
    p = subprocess.run([sys.executable, "-m", "irr_walk", "value", str(D10), "--as-of", "2027-01-28"], capture_output=True, text=True, cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert p.returncode == 2 and "REJECTED" in p.stdout


def test_cli_scenario_prints_headline():
    p = subprocess.run([sys.executable, "-m", "irr_walk", "value", str(D10), "--scenario", "SCN-PAR-UP-200"], capture_output=True, text=True, cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert p.returncode == 0 and "-74,414.84" in p.stdout
