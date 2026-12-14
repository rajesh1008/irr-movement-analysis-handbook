"""Chapter 14 tests: interactions and ordering (Rajesh Ranjan Mahapatra)."""
import itertools
import json
import subprocess
import sys
from fractions import Fraction as F
from math import factorial
from pathlib import Path

import pytest

from irr_walk import bridge as br
from irr_walk import interactions as ix

ROOT = Path(__file__).resolve().parents[1]
D14 = ROOT / "data" / "ch14"
ENV = {"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}
GAMES = list(json.loads((D14 / "games.json").read_text())["games"])


def cli(*args):
    p = subprocess.run([sys.executable, "-m", "irr_walk", "interactions", str(D14), *args], capture_output=True, text=True, env=ENV, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


def G(gid):
    return ix.load(D14, gid)


def test_investigation_one_numbers():
    g = G("pair")
    assert (g.opening, g.closing, g.total) == (4, 6, 2)
    assert ix.sequential(g, ["quantity", "rate"]) == {"quantity": F(4, 5), "rate": F(6, 5)}
    assert ix.sequential(g, ["rate", "quantity"]) == {"rate": F(1), "quantity": F(1)}
    assert g.total - sum(ix.oat(g).values(), F(0)) == F(1, 5)
    assert ix.average_orders(g) == {"quantity": F(9, 10), "rate": F(11, 10)}


def test_advanced_case_ranges_and_means():
    g = G("interest3")
    assert g.total == F(13, 5)
    rg = ix.ranges(g)
    assert (rg["balance"]["min"], rg["balance"]["max"]) == (F(4, 5), F(11, 10))
    assert (rg["rate"]["min"], rg["rate"]["max"]) == (F(1), F(33, 25))
    assert (rg["fx"]["min"], rg["fx"]["max"]) == (F(2, 5), F(3, 5))
    assert ix.average_orders(g) == {"balance": F(71, 75), "rate": F(347, 300), "fx": F(149, 300)}


@pytest.mark.parametrize("gid", GAMES)
def test_every_order_closes_and_average_closes(gid):
    g = G(gid)
    ac = ix.acceptance(g)
    assert ac["every_order_closes"] and ac["average_closes"] and ac["subsets_agree"] and ac["dividends_agree"]
    assert ac["orders"] == factorial(len(g.factors))


@pytest.mark.parametrize("gid", GAMES)
def test_oat_unexplained_equals_sum_of_interaction_dividends(gid):
    g = G(gid)
    d = ix.dividends(g)
    inter = sum((x for s, x in d.items() if len(s) > 1), F(0))
    assert g.total - sum(ix.oat(g).values(), F(0)) == inter


def test_rounded_allocations_do_not_add_to_total():
    g = G("interest3")
    shown = [F(f"{float(x):.4f}") for x in ix.average_orders(g).values()]
    assert sum(shown) == F(26001, 10000) != g.total


def test_symmetry_and_dummy():
    g = G("symmetric")
    a = ix.average_orders(g)
    assert a["a"] == a["b"] != a["c"]
    d = G("dummy")
    assert ix.average_orders(d)["label"] == 0
    assert ix.properties(d)["dummies"] == [("label", True)]


def test_hedged_zero_trap():
    g = G("hedged")
    assert ix.sequential(g, ["x", "y"])["x"] == 0
    assert ix.sequential(g, ["y", "x"])["x"] == -12
    assert ix.average_orders(g)["x"] == -6 and ix.oat(g)["x"] == 0


def test_paper_example_printed_inputs():
    g = G("paper_example")
    assert (g.opening, g.closing) == (F(836), F("1017.7"))
    assert ix.oat(g)["x"] == 0
    a = ix.average_orders(g)
    assert (a["x"], a["y"]) == (F("-18.4"), F("200.1"))


def test_floored_oat_unexplained():
    g = G("floored")
    assert g.opening == F("4.5") and g.total - sum(ix.oat(g).values(), F(0)) == F(1, 4)


def test_regroup_efficiency_and_dependence_on_factor_choice():
    g = G("interest3")
    _, two = ix.regroup(g, ix.parse_blocks("balance;rate+fx"))
    assert sum(two.values(), F(0)) == g.total and two["balance"] == F("0.95") != ix.average_orders(g)["balance"]
    with pytest.raises(ix.GameError):
        ix.regroup(g, ix.parse_blocks("balance;rate"))


def test_chain_even_midpoint_equal_and_uneven_not():
    g = G("interest3")
    cfg = json.loads((D14 / "games.json").read_text())["games"]["interest3"]
    even = ix.chain(g, cfg["mid_even"])
    assert even["chained"] == even["single"]
    odd = ix.chain(g, cfg["mid"])
    assert odd["chained"] != odd["single"]
    assert sum(odd["chained"].values(), F(0)) == g.total


def test_cost_rows_and_scaling():
    rows = {r["n"]: r for r in ix.cost_rows(range(2, 8))}
    assert rows[5]["orders"] == 120 and rows[5]["subsets"] == 32 and rows[7]["one_order"] == 8
    g = ix.scaling_game(5)
    ix.shapley_subsets(g)
    assert g.evals == 32


def test_sampler_is_reproducible_and_matches_oracle():
    g = G("interest3")
    a, _ = ix.sampled(g, 12, 7)
    b, _ = ix.sampled(g, 12, 7)
    assert {f: e["mean"] for f, e in a.items()} == {f: e["mean"] for f, e in b.items()}
    sys.path.insert(0, str(ROOT / "tools"))
    import derive_ch14_oracle as o
    other = o.sample(o.CFG["games"]["interest3"], 12, 7)
    assert all(str(a[f]["mean"]) == other[f][0] for f in g.factors)


def test_sample_orders_are_permutations():
    for p in ix.sample_orders(["a", "b", "c", "d"], 50, 3):
        assert sorted(p) == ["a", "b", "c", "d"]


def test_stop_rule_shrinks_half_width():
    g = G("interest3")
    loose = ix.stop_rule(g, "rate", F(13, 50), 2026)
    tight = ix.stop_rule(g, "rate", F(13, 500), 2026)
    assert tight["used"] > loose["used"] and tight["stopped"] and loose["half_width"] <= F(13, 50)


def test_book_game_matches_chapter12_shapley():
    bk = br.Book(ROOT / "data" / "ch12")
    g = ix.book_game(bk)
    assert ix.average_orders(g) == bk.shapley()
    assert g.evals == 32 and ix.acceptance(g)["every_order_closes"]


def test_book_regroup_three_players():
    bk = br.Book(ROOT / "data" / "ch12")
    cfg = ix.load(D14)["book_groups"]["three"]
    bg = ix.book_game(bk, cfg)
    sv = ix.average_orders(bg)
    assert sum(sv.values(), F(0)) == bk.value(bk.closing) - bk.value(bk.opening)
    assert br.money(sv["CURVES+FX"]) == "-14,312.98"


def test_admissible_orders_chapter13():
    from irr_walk import counterfactual as cf
    cb = cf.CfBook(ROOT / "data" / "ch13")
    ok = ix.admissible_orders(cb)
    assert len(ok) == 60 and all(p.index("METHOD") < p.index("CURVES") for p in ok)


def test_unidentified_line_same_in_every_order():
    from irr_walk import counterfactual as cf
    cb = cf.CfBook(ROOT / "data" / "ch13")
    vals = {cf.compatible_bridge(cb, p)["lines"][-1][1] for p in itertools.islice(itertools.permutations(cb.factors), 0, 120, 7)}
    assert len(vals) == 1 and br.money(vals.pop()) == "-1,528.57"


def test_bad_order_and_unknown_game():
    g = G("interest3")
    with pytest.raises(ix.GameError):
        ix.sequential(g, ["balance", "rate"])
    with pytest.raises(ix.GameError):
        G("nope")


def test_second_fixture_values():
    g = G("second")
    assert g.opening == F("6355") and g.total == F(-9311, 20)
    assert ix.average_orders(g)["balance"] == F("-1070.2")


def test_mix_game_signs():
    g = G("mix")
    assert g.total == F("-0.78") and ix.oat(g)["mix"] == F(-3)


def test_cli_exit_codes():
    assert cli("--game", "interest3", "--accept")[0] == 0
    rc, out = cli("--game", "nope")
    assert rc == 2 and "REJECTED" in out
    rc, out = cli("--game", "interest3", "--order", "balance,rate")
    assert rc == 2 and "REJECTED" in out
    rc, out = cli("--game", "interest3", "--regroup", "balance;rate")
    assert rc == 2
    rc, out = cli("--game", "interest3", "--stop", "0.0001", "--factor", "rate")
    assert rc == 2 and "stopped False" in out
    assert cli("--book")[0] == 0 and cli("--admissible")[0] == 0 and cli("--cost", "6")[0] == 0


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch14_oracle.py", "--check"], capture_output=True, text=True, env=ENV, cwd=ROOT)
    assert p.returncode == 0 and "CH14 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["pencil", "teaching-oracle", "acceptance", "table", "symmetry", "chain", "hedged", "paper", "mix", "reproduction"])
def test_lab_probes_run(probe):
    p = subprocess.run([sys.executable, "labs/ch14_interactions.py", probe], capture_output=True, text=True, env=ENV, cwd=ROOT)
    assert p.returncode == 0 and "Traceback" not in p.stderr and p.stdout.strip()


@pytest.mark.parametrize("gid", ["interest3", "second", "floored", "symmetric"])
def test_dividend_step_identity(gid):
    """In any order a factor's step is the sum of the dividends of every coalition that ends with that factor."""
    g = G(gid)
    divs = ix.dividends(g)
    for order in itertools.permutations(g.factors):
        steps = ix.sequential(g, order)
        for i, f in enumerate(order):
            before = set(order[:i])
            want = sum((d for s, d in divs.items() if f in s and set(s) <= before | {f}), F(0))
            assert steps[f] == want


@pytest.mark.parametrize("gid", ["interest3", "second", "floored"])
def test_permuting_factor_list_leaves_allocations(gid):
    g = G(gid)
    base = ix.average_orders(g)
    spec = dict(g.spec)
    spec["factors"] = list(reversed(spec["factors"]))
    h = ix.Game(gid, spec)
    assert ix.average_orders(h) == base


def test_adding_a_null_factor_leaves_others():
    base = ix.average_orders(G("interest3"))
    spec = dict(G("interest3").spec)
    spec["kernel"] = "product_except"
    spec["params"] = {"ignore": ["tag"]}
    spec["factors"] = spec["factors"] + ["tag"]
    spec["old"] = dict(spec["old"], tag="1")
    spec["new"] = dict(spec["new"], tag="9")
    h = ix.Game("null_added", spec)
    out = ix.average_orders(h)
    assert out["tag"] == 0 and all(out[f] == base[f] for f in base)


def test_verify_order_set_missing_duplicate_and_corrupted_marginals():
    """Ch14 §14.7 regression: 5 orders still close to 2.60; duplicate restores count=6 and still closes;
    only exact permutation multiset catches both; 1-cent marginal corruption fails arithmetic."""
    g = G("interest3")
    all_rows = list(ix.all_orders(g).items())

    ok = ix.verify_order_set(g, all_rows)
    assert ok["passed"] is True
    assert ok["average"] == {"balance": F(71, 75), "rate": F(347, 300), "fx": F(149, 300)}

    # Omit balance -> rate -> fx: remaining 5 orders still sum to 13/5 = 2.60!
    five = [(p, m) for p, m in all_rows if p != ("balance", "rate", "fx")]
    r5 = ix.verify_order_set(g, five)
    assert r5["average_closes"] is True and r5["average_sum"] == F(13, 5)
    assert r5["average"] == {"balance": F(122, 125), "rate": F(287, 250), "fx": F(119, 250)}
    assert r5["count_ok"] is False and r5["multiset_ok"] is False and r5["passed"] is False

    # Replace omitted order with a duplicate: count=6 and arithmetic close, multiset MUST fail!
    dup = five + [five[0]]
    rdup = ix.verify_order_set(g, dup)
    assert rdup["count_ok"] is True and rdup["average_closes"] is True
    assert rdup["multiset_ok"] is False and rdup["passed"] is False

    # Corrupt one marginal by 1 cent (+0.01): multiset passes, arithmetic MUST fail!
    bad = [(p, dict(m)) for p, m in all_rows]
    bad[0][1]["rate"] += F(1, 100)
    rbad = ix.verify_order_set(g, bad)
    assert rbad["multiset_ok"] is True and rbad["every_order_closes"] is False
    assert rbad["average_closes"] is False and rbad["passed"] is False
