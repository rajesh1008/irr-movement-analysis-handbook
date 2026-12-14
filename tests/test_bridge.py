"""Chapter 12 tests: exact bridge arithmetic (Rajesh Ranjan Mahapatra)."""
import itertools
import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import bridge as br

ROOT = Path(__file__).resolve().parents[1]
D12 = ROOT / "data" / "ch12"


@pytest.fixture(scope="module")
def bk():
    return br.Book(D12)


def cli(*args):
    p = subprocess.run([sys.executable, "-m", "irr_walk", "bridge", str(D12), *args], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


def test_money_rounds_half_up_and_signs():
    assert br.money(F(5, 2000)) == "0.00" and br.money(F(1, 200)) == "0.01" and br.money(F(-1, 200)) == "-0.01"
    assert br.money(F(1234567, 1000)) == "1,234.57" and br.money(F(-3, 2), 0) == "-2" and br.money(F(1, 3), 0) == "0"
    assert br.signed(F(1), 8).strip() == "+1.00" and br.signed(F(0), 8).strip() == "0.00"


def test_steps_telescope_exactly(bk):
    r = bk.sequential()
    assert r["residual"] == 0 and sum((s["delta"] for s in r["steps"]), F(0)) == r["closing"] - r["opening"]
    assert br.money(r["opening"]) == "4,129,054.65" and br.money(r["closing"]) == "4,302,010.31"
    assert [br.money(s["delta"]) for s in r["steps"]] == ["187,211.33", "9,808.78", "-23,798.70", "-4,041.57", "3,775.82"]


def test_every_order_telescopes(bk):
    n, worst = bk.all_orders_close()
    assert n == 120 and worst == 0


def test_order_must_name_each_factor_once(bk):
    with pytest.raises(br.BridgeError):
        bk.sequential(["POSITIONS", "CURVES"])
    with pytest.raises(br.BridgeError):
        bk.sequential(["POSITIONS", "POSITIONS", "FX", "ASSUMPTIONS", "METHOD"])


def test_first_step_equals_one_at_a_time_and_later_ones_differ(bk):
    r, o = bk.sequential(), bk.one_at_a_time()
    assert r["steps"][0]["delta"] == o["effects"]["POSITIONS"]
    assert r["steps"][1]["delta"] != o["effects"]["CURVES"]
    assert br.money(o["residual"]) == "-557.92"


def test_one_at_a_time_leftover_is_the_sum_of_interactions(bk):
    dv = bk.dividends()["dividends"]
    assert sum((d for k, d in dv.items() if len(k) > 1), F(0)) == bk.one_at_a_time()["residual"]
    assert sum(dv.values(), F(0)) == bk.value(bk.closing) - bk.value(bk.opening)


def test_sequential_step_is_the_sum_of_dividends(bk):
    dv = bk.dividends()["dividends"]
    order = ["CURVES", "FX", "METHOD", "POSITIONS", "ASSUMPTIONS"]
    r = bk.sequential(order)
    done = set()
    for s in r["steps"]:
        done.add(s["factor"])
        assert s["delta"] == sum((d for k, d in dv.items() if s["factor"] in k and set(k) <= done), F(0))


def test_shapley_is_the_average_of_the_120_orders(bk):
    acc = {f: F(0) for f in bk.factors}
    for perm in itertools.permutations(bk.factors):
        for s in bk.sequential(perm)["steps"]:
            acc[s["factor"]] += s["delta"]
    sh = bk.shapley()
    assert all(acc[f] / 120 == sh[f] for f in bk.factors)
    assert sum(sh.values(), F(0)) == bk.value(bk.closing) - bk.value(bk.opening)


def test_ledger_columns_and_classes_add_up(bk):
    lg = bk.ledger()
    r = bk.sequential()
    for f, s in zip(lg["order"], r["steps"]):
        assert sum(lg["cols"][f].values(), F(0)) == s["delta"]
    cl = bk.positions_by_class()
    assert set(cl) == {"INCEPTION", "RUNOFF", "REMOVED", "SUCCESSION", "CONTINUING"}
    assert sum(cl.values(), F(0)) == r["steps"][0]["delta"]
    assert br.money(cl["INCEPTION"]) == "497,909.10"


def test_populations_tie_to_chapter_11(bk):
    assert bk.tie() == (0, 0)
    assert br.money(sum(bk.population("2027-01-29").values(), F(0))) == "5,005,709.39"


def test_no_change_in_any_factor_gives_zero_bridge(bk):
    same = br.Book(D12)
    same.closing = dict(same.opening)
    r = same.sequential()
    assert all(s["delta"] == 0 for s in r["steps"]) and r["residual"] == 0


def test_fx_step_is_rate_ratio_times_value_before(bk):
    r = bk.sequential()
    r0, r1 = bk.fx[bk.opening["FX"]], bk.fx[bk.closing["FX"]]
    assert r["steps"][2]["delta"] == r["steps"][1]["after"] * (r1 / r0 - 1)


def test_unchanged_classes_have_zero_assumption_and_method_steps(bk):
    lg = bk.ledger()
    for f in ("ASSUMPTIONS", "METHOD"):
        for k, x in lg["cols"][f].items():
            if bk.terms[k]["cls"] in ("AMORT", "REVOLVER", "FLOATING", "NOTE"):
                assert x == 0


def test_rounded_state_bridge_does_not_close(bk):
    rr = br.rounded_state_bridge(bk, 2)
    assert rr["residual"] != 0 and abs(rr["residual"]) < F(1, 100)
    assert abs(br.rounded_state_bridge(bk, 0)["residual"]) > F(1, 10)


def test_display_categories_sum_to_the_movement(bk):
    cat, r = bk.display_categories()
    assert sum(cat.values(), F(0)) == r["closing"] - r["opening"] and cat["residual"] == 0
    cat2, r2 = bk.display_categories(["CURVES", "FX", "ASSUMPTIONS", "METHOD", "POSITIONS"])
    assert sum(cat2.values(), F(0)) == r2["closing"] - r2["opening"]
    assert cat2["market"] != cat["market"]


def test_unknown_curve_and_missing_terms_are_refused(bk):
    with pytest.raises(br.BridgeError):
        bk.zero_curve("CRV-XTS-19990101")
    with pytest.raises(br.BridgeError):
        bk.value_position("XX-0000", F(1), bk.zero_curve("CRV-XTS-20270128"), 1, 1)


def test_date_consistency_flags_a_stale_curve():
    b = br.Book(D12)
    assert b.dates_consistent() == []
    b.closing["CURVES"] = "CRV-XTS-20270128"
    assert len(b.dates_consistent()) == 1


def test_wrong_balance_is_invisible_to_telescoping_but_caught_by_tie():
    b = br.Book(D12)
    b.override[("2027-01-29", "LN-0302")] = F(54000)
    assert b.sequential()["residual"] == 0
    assert b.tie() == (0, F(9000))


def test_gate_refuses_unexplained_exit():
    b = br.Book(D12)
    b.lb.successors = [r for r in b.lb.successors if r["old_key"] != "LN-0101"]
    assert b.gate()[1] == ["LN-0101"]


def test_cli_default_and_verify_pass():
    rc, out = cli()
    assert rc == 0 and "raw residual exactly zero: True" in out
    rc, out = cli("--verify")
    assert rc == 0 and "FAIL" not in out


def test_cli_rejections_exit_two():
    for args in (["--drop-successor", "LN-0101"], ["--order", "FX,CURVES"], ["--rounded-state", "0"], ["--verify", "--closing-curve", "CRV-XTS-20270128"],
                 ["--value", "CURVES=CRV-NOPE"]):
        rc, out = cli(*args)
        assert rc == 2, (args, out)


def test_cli_value_of_a_named_state():
    rc, out = cli("--value", "CURVES=CRV-XTS-20270129")
    assert rc == 0 and "4,137,323.75" in out


def test_json_matches_oracle_file():
    rc, out = cli("--json")
    got = json.loads(out)
    want = json.loads((D12 / "oracle.json").read_text())
    assert got["steps"] == want["steps"] and got["oat"] == want["oat"] and got["opening"] == want["opening"]


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch12_oracle.py"), "--check"], capture_output=True, text=True, cwd=ROOT,
                       env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert p.returncode == 0 and "CH12 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["one-position", "states", "gate", "mapping", "curves", "fx", "assumptions", "orders", "derivation", "two-factor", "conference",
                                   "oat-sum", "rounding", "acceptance", "ledger", "defects", "chain", "hedged-case", "display", "key-answers"])
def test_labs_run(probe):
    p = subprocess.run([sys.executable, str(ROOT / "labs" / "ch12_bridge.py"), probe], capture_output=True, text=True, cwd=ROOT,
                       env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert p.returncode == 0 and "Traceback" not in p.stdout + p.stderr and p.stdout.strip()
