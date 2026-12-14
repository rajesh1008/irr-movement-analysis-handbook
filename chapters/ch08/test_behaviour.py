"""Chapter 8 tests: deposit beta over a window, lag versus partial pass-through, mix, floor, register, lineage,
prepayment and the two settings (Rajesh Ranjan Mahapatra)."""
import datetime as dt
import importlib.util
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import behaviour as bh
from irr_walk import cash_flows as cf
from irr_walk import curves as cv
from irr_walk import earnings as er
from irr_walk.close_calendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
D8 = ROOT / "data" / "ch08"
HIST = bh.load_history(D8 / "rate_history.csv")
CAL = Calendar.load(ROOT / "data" / "ch05")
BASE = cv.build(cv.load_quotes(ROOT / "data" / "ch07" / "curve_quotes.csv"), "CRV-XTS-20270129", CAL)
SC = cv.load_scenarios(ROOT / "data" / "ch07" / "scenarios.json")
RUN = dt.date(2027, 1, 29)


def test_beta_is_a_ratio_of_changes_over_a_stated_window():
    assert bh.beta_window(HIST, "ia", "2025-06-30", "2026-06-30")["beta"] == F(1, 5)
    assert bh.beta_window(HIST, "ia", "2025-06-30", "2025-12-31")["beta"] == F(1, 10)
    assert bh.beta_window(HIST, "ia", "2025-12-31", "2026-06-30")["beta"] == F(2, 5)
    assert bh.beta_window(HIST, "nt", "2025-06-30", "2026-06-30")["beta"] == F(3, 5)


def test_small_reference_move_is_refused():
    with pytest.raises(bh.BehaviourError, match="below the 25 bp minimum"):
        bh.beta_window(HIST, "ia", "2026-12-31", "2027-01-29")
    with pytest.raises(bh.BehaviourError):
        bh.beta_window(HIST, "ia", "2026-06-30", "2025-06-30")
    with pytest.raises(bh.BehaviourError):
        bh.beta_window(HIST, "xx", "2025-06-30", "2026-06-30")


def test_window_choice_changes_the_measured_beta():
    t = [r for r in bh.beta_table(HIST, "ia") if r["beta"] is not None and r["months"] == 3]
    assert min(r["beta"] for r in t) == 0 and max(r["beta"] for r in t) == F(3, 5)


def test_segment_total_is_constant_so_the_move_is_migration():
    tot = {r["ia_bal"] + r["nt_bal"] for r in HIST}
    assert tot == {F(2400000)}


def test_lag_and_partial_tie_at_twelve_months_and_differ_elsewhere():
    assert bh.step_cost(F(1, 2), 0, 12, 1430000) == bh.step_cost(1, 6, 12, 1430000) == 7150
    assert bh.step_cost(F(1, 2), 0, 3, 1430000) == F(357500, 200) and bh.step_cost(1, 6, 3, 1430000) == 0
    assert bh.step_cost(1, 6, 24, 1430000) - bh.step_cost(F(1, 2), 0, 24, 1430000) == 7150


def test_mix_decomposition_closes_in_both_orders():
    m = bh.mix_decomposition(HIST, "2025-12-31", "2026-03-31")
    assert sum(m["rate_then_mix"]) == sum(m["mix_then_rate"]) == m["total"]
    assert m["rate_then_mix"][0] - m["mix_then_rate"][1] == -m["interaction"]
    assert m["apparent_beta"] > m["fixed_mix_beta"]


def test_pure_mix_move_with_unchanged_product_rates():
    m = bh.mix_decomposition(HIST, "2026-06-30", "2027-01-29")
    assert m["rate_then_mix"][0] == 0 and m["total"] > 0 and abs(m["d_ref"]) * 100 < 25


def test_lag_delays_the_shocked_path_and_anchor_keeps_base_at_r0():
    sh = BASE.shifted(SC["SCN-PAR-UP-200"])
    ps = bh.deposit_rates(0.005, 0.2, 3, 0.0, BASE, sh, RUN)
    pb = bh.deposit_rates(0.005, 0.2, 3, 0.0, BASE, BASE, RUN)
    assert all(x["rate"] == 0.005 for x in ps[:3]) and ps[3]["rate"] > 0.008
    assert pb[0]["rate"] == 0.005 and pb[3]["rate"] == 0.005


def test_floor_makes_the_deposit_asymmetric():
    up, dn = BASE.shifted(SC["SCN-PAR-UP-200"]), BASE.shifted(SC["SCN-PAR-DN-200"])
    s = lambda beta, c: -(bh.deposit_interest(1430000, bh.deposit_rates(0.005, beta, 3, 0.0, BASE, c, RUN))
                          - bh.deposit_interest(1430000, bh.deposit_rates(0.005, beta, 3, 0.0, BASE, BASE, RUN)))
    assert round(s(0.4, up), 2) == -8289.47 and round(s(0.4, dn), 2) == 5390.73
    assert any(x["floored"] for x in bh.deposit_rates(0.005, 0.4, 3, 0.0, BASE, dn, RUN))


def test_register_resolution_respects_effective_date_and_status():
    reg = bh.load_register(D8 / "parameters.csv")
    assert bh.resolve(reg, "PRM-BETA-IA", dt.date(2027, 1, 29))["version"] == 1
    assert bh.resolve(reg, "PRM-BETA-IA", dt.date(2027, 2, 1))["version"] == 2
    assert bh.resolve(reg, "PRM-CPR-LN-0002", dt.date(2027, 3, 1))["version"] == 1
    assert bh.resolve(reg, "PRM-CPR-LN-0002", dt.date(2027, 3, 1), include_proposed=True)["version"] == 2
    with pytest.raises(bh.BehaviourError):
        bh.resolve(reg, "PRM-BETA-IA", dt.date(2026, 6, 1))


def test_known_at_cutoff_is_enforced():
    reg = bh.load_register(D8 / "parameters.csv")
    with pytest.raises(bh.BehaviourError):
        bh.resolve(reg, "PRM-CPR-LN-0002", dt.date(2027, 1, 29), cutoff=dt.datetime(2026, 6, 30, 12), include_proposed=True)


def test_day_late_beta_affects_one_level_and_two_walks():
    sh = BASE.shifted(SC["SCN-PAR-UP-200"])
    d = bh.lineage_diff(bh.load_register(D8 / "parameters.csv"), bh.load_register(D8 / "parameters_as_loaded.csv"),
                        [dt.date(2027, 1, 29), dt.date(2027, 2, 1), dt.date(2027, 2, 2)], BASE, sh, 1430000.0, 0.005)
    assert d[0]["run"] == dt.date(2027, 2, 1) and d[0]["node"] == "parameter"
    nodes = [(x["run"].isoformat(), x["node"]) for x in d]
    assert ("2027-02-02", "sensitivity") not in nodes and ("2027-02-02", "walk_line") in nodes
    rp = {x["node"]: x["first_period"] for x in d if x["node"].startswith("rate_path")}
    assert rp == {"rate_path_base": 4, "rate_path_shock": 3}


def test_mortgage_projection_at_cpr_zero_matches_the_chapter6_tape():
    pf = cf.load_portfolio(ROOT / "data" / "ch06")
    ev = cf.load_events(ROOT / "data" / "ch06" / "events.csv", pf)
    tape = {f["pay_date"]: f["amount"] for f in cf.tape(pf, "2027-01-29", ev) if f["position_id"] == "LN-0002" and f["leg"] == "PRIN"}
    rows = bh.mortgage_projection(1759943.56, 0.048, 29, dt.date(2027, 2, 1), 12, 0.0, CAL)
    assert all(abs(r["scheduled"] - tape[r["pay"]]) <= cf.D("0.05") for r in rows)


def test_smm_and_incentive():
    assert abs(bh.smm(0.06) - 0.0051430128) < 1e-9
    assert bh.cpr_incentive(0.06, 4.0, 0.048, 0.0691, 0.30) == 0.0
    with pytest.raises(bh.BehaviourError):
        bh.smm(1.0)


def test_mortgage_slice_at_cpr_zero_equals_the_earnings_engine_lines():
    book = er.Book(ROOT / "data" / "ch09")
    r = er.run_pair(book, "PAIR-PAR-UP-200")
    eng = sum(x["base"] for x in r["rows"] if x["position_id"] == "LN-0002" and not x["transfer_id"])
    sl = bh.mortgage_slice(1759943.56, 0.048, 29, dt.date(2027, 2, 1), RUN, book.curve("CRV-XTS-20270129", "SCN-BASE"), 0.0, "0.0140", CAL)
    assert abs(sl["total"] - eng) < 0.5


def test_eme_breakeven_is_exact_and_down_differs():
    bank = bh.load_json(D8 / "eme_bank.json")
    e = bh.eme_breakeven(bank)
    assert e["breakeven_fast_share"] == F(83, 126) and e["dnii"](e["breakeven_fast_share"], 100) == 0
    assert e["dnii"](e["breakeven_fast_share"], -100, bank["slow_segment"]["rate"]) != 0


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch08_oracle.py"), "--check"], capture_output=True, text=True)
    assert p.returncode == 0 and "CH08 ORACLE CHECK: PASS" in p.stdout


def test_cli_rejections_exit_2():
    run = lambda *a: subprocess.run([sys.executable, "-m", "irr_walk", "behaviour", str(D8), *a], capture_output=True, text=True,
                                    env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert run("--beta", "ia:2026-12-31,2027-01-29").returncode == 2
    assert run("--beta", "ia:2025-06-30,2026-06-30").returncode == 0
    assert "first affected run: 2027-02-01" in run("--late").stdout


def test_every_lab_probe_runs():
    spec = importlib.util.spec_from_file_location("ch08lab", ROOT / "labs" / "ch08_behaviour.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert set(m.PROBES) >= {"lag-vs-partial", "competing", "eme", "mutual", "investigation2", "key-answers"}


def test_register_rejects_duplicate_versions_and_unknown_status(tmp_path):
    lines = (D8 / "parameters.csv").read_text(encoding="utf-8").splitlines()
    dup = tmp_path / "dup.csv"
    dup.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
    with pytest.raises(bh.BehaviourError, match="duplicate"):
        bh.load_register(dup)
    bad = tmp_path / "bad.csv"
    bad.write_text("\n".join([lines[0], lines[1].replace("APPROVED", "DRAFT")]) + "\n", encoding="utf-8")
    with pytest.raises(bh.BehaviourError, match="unknown status"):
        bh.load_register(bad)
