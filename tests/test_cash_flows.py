"""Chapter 6 tests: cash-flow tape, roll-forward, exits, weekend maturities, PV schedule (Rajesh Ranjan Mahapatra)."""
import datetime as dt
import json
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

from irr_walk import cash_flows as cf

ROOT = Path(__file__).resolve().parents[1]
D6 = ROOT / "data" / "ch06"


@pytest.fixture(scope="module")
def pf():
    return cf.load_portfolio(D6)


@pytest.fixture(scope="module")
def ev(pf):
    return cf.load_events(D6 / "events.csv", pf)


def test_annuity_and_full_amortisation(pf, ev):
    assert cf.annuity(D("1200000.00"), D("0.005"), 12) == D("103279.72")
    s = cf.schedule(pf, "LN-0001", ev)
    assert sum(f["amount"] for f in s if f["leg"] == "PRIN") == D("1200000.00")
    assert sum(f["amount"] for f in s if f["leg"] == "INT") == D("39356.58")
    assert s[-2]["amount"] + s[-1]["amount"] == D("103279.66")


def test_balance_identity_per_position(pf, ev):
    rows = {r["position_id"]: r for r in cf.rollforward(pf, ev)}
    assert all(r["closes"] for r in rows.values())
    r = rows["LN-0002"]
    assert r["opening"] - r["scheduled"] - r["prepayments"] == r["closing"] == D("1759943.56")
    assert rows["LN-0003"]["opening"] + rows["LN-0003"]["draws"] == D("650000.00")


def test_holiday_instalment_rolls_to_monday(pf, ev):
    f = next(x for x in cf.schedule(pf, "LN-0002", ev) if x["key"] == "LN-0002|PRIN|SCHEDULED|2027-01-01")
    assert f["pay_date"] == dt.date(2027, 1, 4)


def test_recast_keeps_keys_and_changes_amounts(pf, ev):
    a = {f["key"]: f["amount"] for f in cf.schedule(pf, "LN-0002", [])}
    b = {f["key"]: f["amount"] for f in cf.schedule(pf, "LN-0002", ev) if f["flow_type"] != "PREPAYMENT"}
    assert set(a) == set(b)
    assert a["LN-0002|PRIN|SCHEDULED|2027-02-01"] != b["LN-0002|PRIN|SCHEDULED|2027-02-01"]


def test_prepayment_off_instalment_date_rejected(pf):
    bad = [{"event_id": "X", "position_id": "LN-0002", "event_type": "PREPAYMENT", "effective_date": dt.date(2027, 1, 15), "amount": D("1000"), "reason": "", "known_at": ""}]
    with pytest.raises(cf.TapeError):
        cf.schedule(pf, "LN-0002", bad)


def test_weekend_maturity_conventions(pf, ev):
    mf = [f for f in cf.schedule(pf, "DP-0003", ev) if f["leg"] == "INT"][0]
    fo = [f for f in cf.schedule(pf, "DP-0003", ev, bdc="following") if f["leg"] == "INT"][0]
    assert mf["pay_date"] == dt.date(2027, 1, 29) and fo["pay_date"] == dt.date(2027, 2, 1)
    assert mf["amount"] == D("-12764.93") and fo["amount"] == D("-12975.34")
    assert not cf.in_perimeter(pf, "DP-0003", dt.date(2027, 1, 29), ev)
    assert cf.in_perimeter(pf, "DP-0003", dt.date(2027, 1, 29), ev, "following")


def test_unadjusted_accrual_ignores_the_roll(pf, ev):
    a = [f for f in cf.schedule(pf, "LN-0001", ev, bdc="following") if f["leg"] == "INT"][-1]
    b = [f for f in cf.schedule(pf, "LN-0001", ev, bdc="preceding") if f["leg"] == "INT"][-1]
    assert a["amount"] == b["amount"] == D("513.83") and a["pay_date"] != b["pay_date"]


def test_modified_following_stays_in_month(pf):
    cal = pf["calendar"]
    assert cf.adjust(cal, dt.date(2027, 1, 31), "modified_following") == dt.date(2027, 1, 29)
    assert cf.adjust(cal, dt.date(2027, 1, 31), "following") == dt.date(2027, 2, 1)
    assert cf.adjust(cal, dt.date(2027, 1, 1), "following") == dt.date(2027, 1, 4)
    assert cf.adjust(cal, dt.date(2028, 1, 29), "modified_following") == dt.date(2028, 1, 31)


def test_exits_are_exclusive(pf, ev):
    ex = {x["position_id"]: x["exit"] for x in cf.exits(pf, ev)}
    assert ex == {"LN-0004": "REMOVAL", "DP-0001": "REDEMPTION", "DP-0003": "REDEMPTION"}


def test_double_exit_rejected(pf):
    bad = cf.load_events(D6 / "events_double_exit.csv", pf)
    with pytest.raises(cf.TapeError, match="cannot run off twice"):
        cf.exits(pf, bad)


def test_naive_runoff_breaks_identity_by_double_count(pf, ev):
    rf = cf.rollforward(pf, ev)
    correct = sum(r["scheduled"] + r["prepayments"] for r in rf)
    assert correct == D("1563620.58")
    assert cf.naive_runoff(pf, ev) - correct == D("1600000.00")
    opening = sum(r["opening"] for r in rf)
    other = sum(r["new"] + r["draws"] + r["balance_changes"] for r in rf)
    closing = sum(r["closing"] for r in rf)
    assert opening + other - cf.naive_runoff(pf, ev) - closing == D("-1300000.00")


def test_removal_must_equal_outstanding(pf):
    bad = [{"event_id": "X", "position_id": "LN-0004", "event_type": "REMOVAL", "effective_date": dt.date(2027, 1, 20), "amount": D("250000.00"), "reason": "", "known_at": ""}]
    with pytest.raises(cf.TapeError, match="outstanding"):
        cf.balance_at(pf, "LN-0004", dt.date(2027, 1, 29), bad)


def test_tape_never_uses_future_information(pf, ev):
    t = {f["key"]: f for f in cf.tape(pf, dt.date(2026, 12, 31), ev)}
    assert t["HG-0001|FLT|INTEREST|2027-04-29"]["rate"] == D("0.031") and t["HG-0001|FLT|INTEREST|2027-04-29"]["status"] == "PROJECTED"
    assert "LN-0004|PRIN|MATURITY|2028-03-31" in t
    assert t["LN-0003|INT|INTEREST|2027-01-20"]["amount"] == D("2378.08")


def test_tape_keys_unique_and_stable(pf, ev):
    a, b = cf.tape(pf, dt.date(2026, 12, 31), ev), cf.tape(pf, dt.date(2027, 1, 29), ev)
    d = cf.tape_diff(a, b, dt.date(2026, 12, 31), dt.date(2027, 1, 29))
    counts = {s: sum(1 for x in d if x["status"] == s) for s in ("UNCHANGED", "CHANGED", "SETTLED", "DROPPED", "NEW")}
    assert counts == {"UNCHANGED": 6, "CHANGED": 81, "SETTLED": 9, "DROPPED": 6, "NEW": 2}


def test_revolver_draw_interest_and_limit(pf, ev):
    f = next(x for x in cf.schedule(pf, "LN-0003", ev) if x["key"] == "LN-0003|INT|INTEREST|2027-01-20")
    assert f["amount"] == D("2761.64")
    bad = [*ev, {"event_id": "X", "position_id": "LN-0003", "event_type": "DRAW", "effective_date": dt.date(2027, 1, 26), "amount": D("400000.00"), "reason": "", "known_at": ""}]
    with pytest.raises(cf.TapeError, match="limit"):
        cf.schedule(pf, "LN-0003", bad)


def test_swap_notional_steps_are_not_cash(pf, ev):
    p = cf.pos(pf, "HG-0001")
    assert cf.notional_at(p, dt.date(2026, 12, 31)) == D("1000000.00") and cf.notional_at(p, dt.date(2027, 1, 29)) == D("750000.00")
    assert not any(f["leg"] == "PRIN" for f in cf.schedule(pf, "HG-0001", ev))


def test_feed_reconciliation_and_convention_break(pf, ev):
    ok = cf.check_feed(pf, ev, cf.load_balances(D6 / "closing_balances.csv"), dt.date(2027, 1, 29))
    assert all(r[3] for r in ok)
    b = cf.check_feed(pf, ev, cf.load_balances(D6 / "closing_balances_feed_b.csv"), dt.date(2027, 1, 29))
    assert [r[0] for r in b if not r[3]] == ["DP-0003"]
    assert all(r[3] for r in cf.check_feed(pf, ev, cf.load_balances(D6 / "closing_balances_feed_b.csv"), dt.date(2027, 1, 29), "following"))


def test_pv_schedule_matches_oracle(pf, ev):
    o = json.loads((D6 / "oracle.json").read_text())
    for d, k in ((pf["opening_date"], "pv_opening"), (pf["closing_date"], "pv_closing")):
        assert abs(sum(r["pv"] for r in cf.pv_schedule(cf.tape(pf, d, ev), d, pf["flat_rate_for_pv"])) - o[k]) < 1e-6


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch06_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH06 ORACLE CHECK: PASS" in p.stdout


def test_cli_rejection_exit_code():
    env = {"PYTHONPATH": str(ROOT / "src")}
    p = subprocess.run([sys.executable, "-m", "irr_walk", "cash-flows", "data/ch06", "--events", "data/ch06/events_double_exit.csv", "--exits"],
                       cwd=ROOT, capture_output=True, text=True, env=env)
    assert p.returncode == 2 and "REJECTED" in p.stdout
    p = subprocess.run([sys.executable, "-m", "irr_walk", "cash-flows", "data/ch06", "--feed", "data/ch06/closing_balances_feed_b.csv@2027-01-29"],
                       cwd=ROOT, capture_output=True, text=True, env=env)
    assert p.returncode == 2 and "FAIL" in p.stdout


def test_bad_inputs_rejected(pf, tmp_path):
    f = tmp_path / "e.csv"
    f.write_text("event_id,position_id,event_type,effective_date,amount,reason,known_at\nA,LN-0002,REFINANCE,2027-01-04,1,x,\n")
    with pytest.raises(cf.TapeError):
        cf.load_events(f, pf)
    f.write_text("event_id,position_id,event_type,effective_date,amount,reason,known_at\nA,LN-9999,DRAW,2027-01-04,1,x,\n")
    with pytest.raises(cf.TapeError):
        cf.load_events(f, pf)
    f.write_text("event_id,position_id,event_type,effective_date,amount,reason,known_at\nA,LN-0003,DRAW,2027-01-04,-5,x,\n")
    with pytest.raises(cf.TapeError):
        cf.load_events(f, pf)
    with pytest.raises(cf.TapeError):
        cf.adjust(pf["calendar"], dt.date(2027, 1, 31), "nearest")


def test_event_after_removal_rejected(pf, ev):
    bad = [*ev, {"event_id": "X", "position_id": "LN-0004", "event_type": "PREPAYMENT", "effective_date": dt.date(2027, 1, 22), "amount": D("300000.00"), "reason": "", "known_at": ""}]
    with pytest.raises(cf.TapeError, match="left the perimeter"):
        cf.exits(pf, bad)
