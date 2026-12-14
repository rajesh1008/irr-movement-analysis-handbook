"""Chapter 18 tests: root-cause evidence (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import copy
import itertools
import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import rootcause as rc

ROOT = Path(__file__).resolve().parents[1]
D18 = ROOT / "data" / "ch18"
C = rc.Case(D18)
B, T, TS = C.state("S-0129"), C.state("S-0201"), C.state("S-0201-STALE")
CB, CT = C.state("C-0831"), C.state("C-0930")
OR = json.loads((D18 / "oracle.json").read_text())


def test_values_match_oracle_file():
    for sid, v in OR["values"].items():
        assert str(C.value(C.state(sid))) == v


def test_manifest_differs_in_three_slots_not_the_register():
    assert C.differing(C.manifest(B), C.manifest(T)) == ["POSITIONS", "CURVES", "CODE"]
    assert C.differing(C.manifest(B), C.manifest(TS)) == ["POSITIONS", "CODE"]


def test_manifest_is_deterministic_and_slot_specific():
    m1, m2 = C.manifest(B), C.manifest(B)
    assert m1 == m2
    assert len({m1[s]["sha256"] for s in rc.SLOTS}) == 4


def test_single_slot_swap_changes_only_that_slot():
    for s in rc.SLOTS:
        assert C.verify_single(B, T, s) in ([s], [])
    assert C.verify_single(B, T, "BETA") == []


def test_unknown_slot_and_state_rejected():
    with pytest.raises(rc.RootCauseError):
        C.verify_single(B, T, "FX")
    with pytest.raises(rc.RootCauseError):
        C.state("S-9999")


def test_claim_rejects_extra_slot_changes():
    ok, d = C.claim(B, TS, "POSITIONS")
    assert not ok and d == ["POSITIONS", "CODE"]
    ok, d = C.claim(TS, T, "CURVES")
    assert ok


def test_every_order_sums_to_the_movement():
    move = C.value(T) - C.value(B)
    for order, eff in C.all_orders(B, T).items():
        assert sum(eff.values(), F(0)) == move


def test_order_average_equals_subset_weight_and_oracle():
    at = C.attribution(B, T)
    for s in rc.SLOTS:
        assert str(at[s]["average"]) == OR["shapley"][s]
    assert sum((at[s]["average"] for s in rc.SLOTS), F(0)) == C.value(T) - C.value(B)


def test_order_dependence_is_real_for_curve():
    at = C.attribution(B, T)
    assert at["CURVES"]["first"] != at["CURVES"]["last"]
    assert at["CURVES"]["min"] == at["CURVES"]["first"] and at["CURVES"]["max"] == at["CURVES"]["last"]


def test_register_has_no_effect_in_main_case_and_h4_eliminated():
    ev = C.evaluate(B, T)
    h = {x["id"]: x for x in ev["hypotheses"]}
    assert h["H4"]["verdict"] == "ELIMINATED" and h["H4"]["first"] == 0


def test_verdicts_of_the_case():
    h = {x["id"]: x["verdict"] for x in C.evaluate(B, T)["hypotheses"]}
    assert h == {"H1": "SUPPORTED", "H2": "SUPPORTED", "H3": "OPPOSED", "H4": "ELIMINATED"}


def test_stale_run_eliminates_the_curve_hypothesis():
    h = {x["id"]: x["verdict"] for x in C.evaluate(B, TS)["hypotheses"]}
    assert h["H1"] == "ELIMINATED" and h["H2"] == "SUPPORTED"


def test_curve_signature_only_term_cohorts_move():
    moved = {p for _, p, d in C.cohort_diff(B, T, "CURVES") if d != 0}
    assert moved == {"TERM"}


def test_migration_conserves_balance_and_changes_mix():
    m0, m1 = C.mix(B), C.mix(T)
    assert sum(m0.values()) == sum(m1.values()) and m0 != m1


def test_null_rerun_isolates_the_release():
    assert C.null_rerun(B, T) == C.bridge(B, T, ["CODE"])[0][1] != 0


def test_replay_residual_is_the_stated_unexplained_amount():
    r = rc.run_report(C, "RUN-0201R")
    assert abs(r["residual"] - F("118.40")) < F("0.01")
    for rid in ("RUN-0129", "RUN-0201S", "RUN-0831", "RUN-0930"):
        assert abs(rc.run_report(C, rid)["residual"]) < F("0.01")


def test_falsifier_sees_the_missing_curve():
    assert not C.falsifier(B, T, "H1")["seen"]
    assert C.falsifier(B, TS, "H1")["seen"]


def test_falsifier_of_a_small_opposing_effect_is_not_seen_for_the_release():
    # regression: a release that opposes the movement still changes the figure (absolute measure), so it is not falsified
    assert not C.falsifier(B, T, "H3")["seen"]


def test_conference_orders_disagree_and_interaction_closes_the_gap():
    x = C.two_factor(CB, CT)
    a1, a2 = x["a_first"][0][1], x["a_first"][1][1]
    b1, b2 = x["b_first"][0][1], x["b_first"][1][1]
    assert a1 + a2 == b1 + b2 == x["total"]
    assert a1 != b2
    assert a2 - b1 == x["interaction"] and b2 - a1 == x["interaction"]
    assert x["interaction"] == F(OR["conference"]["interaction"])


def test_causality_spread_not_market():
    k = C.causality()
    assert k["tau_spread_lag1"][0] > F(1, 2)
    assert abs(k["tau_market_change_lag1"][0]) < F(1, 4)
    assert k["tau_market_level_lag1"][0] < 0
    assert str(k["tau_spread_lag1"][0]) == OR["tau"]["spread_lag1"]


def test_kendall_known_values():
    assert C.kendall([1, 2, 3], [1, 2, 3])[0] == 1
    assert C.kendall([1, 2, 3], [3, 2, 1])[0] == -1
    assert C.kendall([1, 1, 1], [1, 2, 3])[0] == 0


def test_workpaper_is_deterministic():
    a = C.workpaper("S-0129", "S-0201")["text"]
    assert a == C.workpaper("S-0129", "S-0201")["text"]
    assert "H2 deposit migration: SUPPORTED" in a and "preferred H1" in a


def test_threshold_changes_the_verdict_without_changing_the_numbers():
    c2 = copy.deepcopy(C)
    c2.pol["verdict"]["support_min"] = "0.60"
    h = {x["id"]: x["verdict"] for x in c2.evaluate(B, T)["hypotheses"]}
    assert h["H1"] == "PARTIAL"
    assert c2.evaluate(B, T)["movement"] == C.evaluate(B, T)["movement"]


def test_grid_of_slot_combinations_against_independent_formula():
    for key, v in OR["grid"].items():
        assert str(C.value(dict(zip(rc.SLOTS, key.split("|"))))) == v


def test_ceiling_never_makes_a_cohort_pay_less_than_zero_increase():
    for sid in C.states:
        for r in C.cohort_rows(C.state(sid)):
            assert r["increase"] >= 0 and F(0) <= r["share"] <= 1


def test_no_migration_makes_h2_refuted_by_signature():
    # the positions slot still differs because the cohorts aged, but the mix is unchanged
    rows = C.pos["POS-0129"]
    c2 = copy.deepcopy(C)
    c2.pos["POS-0201"] = [dict(r, balance=[x for x in rows if x["cohort"] == r["cohort"]][0]["balance"]) for r in c2.pos["POS-0201"]]
    h = {x["id"]: x["verdict"] for x in c2.evaluate(B, T)["hypotheses"]}
    assert h["H2"] == "REFUTED"


def run(*args):
    return subprocess.run([sys.executable, "-m", "irr_walk", *args], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)


def test_cli_commands_and_rejections():
    assert run("rootcause", "data/ch18", "--workpaper", "S-0129", "S-0201").returncode == 0
    assert run("rootcause", "data/ch18", "--orders", "S-0129", "S-0201").returncode == 0
    assert run("rootcause", "data/ch18", "--claim", "S-0129", "S-0201-STALE", "POSITIONS").returncode == 2
    assert run("rootcause", "data/ch18", "--swap", "S-0129", "S-0201", "FX").returncode == 2
    assert run("rootcause", "data/ch18", "--manifest", "S-9999").returncode == 2


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch18_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH18 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["inbound", "ladder", "manifest", "compare", "eliminate", "swap", "invalid", "h1", "h2", "h3", "orders", "verdicts",
                                   "residual", "acceptance", "workpaper", "lab", "conference", "causality", "oracle", "smaller", "practicum", "key-answers"])
def test_lab_probe_runs(probe):
    p = subprocess.run([sys.executable, "labs/ch18_rootcause.py", probe], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip()
