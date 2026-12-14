#!/usr/bin/env python3
"""Chapter 14 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch14_interactions.py PROBE
Probes: pencil pairs oat additive orders teaching-oracle second average acceptance table symmetry subsets cost regroup desk floor hedged
        paper book admissible chain sampling stop practicum reproduction mix key-answers
Reads data/ch14 (and data/ch12, data/ch13 for the book probes). Synthetic.
"""
import sys
import itertools
import time
from decimal import Decimal as D
from fractions import Fraction as F
from math import factorial, prod
from pathlib import Path

from irr_walk import bridge as br
from irr_walk import counterfactual as cf
from irr_walk import interactions as ix

ROOT = Path(__file__).resolve().parents[1]
D14 = ROOT / "data" / "ch14"
sys.path.insert(0, str(ROOT / "tools"))
G = lambda gid: ix.load(D14, gid)
f4 = lambda x: ix.fmt(x, 4)
s4 = lambda x, w=0: ix.sfmt(x, 4, w)


def row(label, vals, w=12):
    print("  " + label.ljust(26) + "".join(s4(v, w) for v in vals))


def pencil():
    g = G("pair")
    print(f"f(q, r) = q x r; q {g.spec['old']['quantity']} -> {g.spec['new']['quantity']}, r {g.spec['old']['rate']} -> {g.spec['new']['rate']}")
    print(f"opening {f4(g.opening)}, closing {f4(g.closing)}, change {s4(g.total)}")
    for name, order in (("forward (quantity first)", ["quantity", "rate"]), ("reverse (rate first)", ["rate", "quantity"])):
        m = ix.sequential(g, order)
        print(f"  {name:<26}quantity {s4(m['quantity'], 9)}  rate {s4(m['rate'], 9)}  sum {s4(sum(m.values(), F(0)), 9)}")
    o = ix.oat(g)
    print(f"  one-at-a-time             quantity {s4(o['quantity'], 9)}  rate {s4(o['rate'], 9)}  sum {s4(sum(o.values(), F(0)), 9)}")
    print(f"  interaction (change minus the one-at-a-time sum): {s4(g.total - sum(o.values(), F(0)))}")
    d = ix.dividends(g)
    print(f"  dividend of quantity+rate: {s4(d[('quantity', 'rate')])}")
    a = ix.average_orders(g)
    print(f"  order average             quantity {s4(a['quantity'], 9)}  rate {s4(a['rate'], 9)}")


def oat():
    for gid in ("pair", "interest3", "second"):
        g = G(gid)
        o = ix.oat(g)
        print(f"{g.title}: change {s4(g.total)}")
        for f, x in o.items():
            print(f"  one-at-a-time {f:<10}{s4(x, 14)}")
        print(f"  sum {s4(sum(o.values(), F(0)), 14)}; unexplained {s4(g.total - sum(o.values(), F(0)), 14)}")


def orders(gid="interest3"):
    g = G(gid)
    print(f"{g.title}: opening {f4(g.opening)}, closing {f4(g.closing)}")
    print("  order".ljust(24) + "".join(f.rjust(12) for f in g.factors) + "         sum")
    for p, m in ix.all_orders(g).items():
        print("  " + " > ".join(p).ljust(22) + "".join(s4(m[f], 12) for f in g.factors) + s4(sum(m.values(), F(0)), 12))
    for f, r in ix.ranges(g).items():
        print(f"  range of {f:<8}{f4(r['min'])} to {f4(r['max'])} (width {f4(r['range'])})")


def teaching_oracle():
    """The standard-library teaching oracle of the brief, then the production-style solution on the same inputs."""
    old = {"balance": D(100), "rate": D("0.04"), "fx": D("1")}
    new = {"balance": D(120), "rate": D("0.05"), "fx": D("1.10")}
    total = prod(new.values()) - prod(old.values())
    runs = []
    for order in itertools.permutations(old):
        state = old.copy()
        moves = {}
        for key in order:
            before = prod(state.values())
            state[key] = new[key]
            moves[key] = prod(state.values()) - before
        assert sum(moves.values()) == total == D("2.6")
        runs.append(moves)
    print("teaching oracle (Decimal, hand-written loops):")
    for key in old:
        vals = [r[key] for r in runs]
        print(f"  {key}: {min(vals):.4f} to {max(vals):.4f}, mean {sum(vals) / 6:.4f}")
    print("  sum of the three rounded means:", f"{round(sum(D(f'{sum(r[k] for r in runs) / 6:.4f}') for k in old), 4)}")
    g = G("interest3")
    a = ix.average_orders(g)
    rg = ix.ranges(g)
    print("production-style solution (Fractions, engine module):")
    for f in g.factors:
        print(f"  {f}: {f4(rg[f]['min'])} to {f4(rg[f]['max'])}, mean {f4(a[f])}  exact {a[f]}")
    same = all(min(r[k] for r in runs) == D(str(float(rg[k]["min"]))) for k in old)
    print("  agreement of minima with the teaching oracle:", same)
    print("  sum of exact means:", sum(a.values(), F(0)))


def second():
    g = G("second")
    print(f"{g.title}: opening {f4(g.opening)}, closing {f4(g.closing)}, change {s4(g.total)}")
    a = ix.average_orders(g)
    rg = ix.ranges(g)
    for f in g.factors:
        print(f"  {f:<8}min {s4(rg[f]['min'], 14)}  max {s4(rg[f]['max'], 14)}  mean {s4(a[f], 14)}")
    print(f"  sum of means {s4(sum(a.values(), F(0)))}; total {s4(g.total)}")
    d = ix.dividends(g)
    print("  largest dividend:", max(d.items(), key=lambda kv: abs(kv[1]))[0])


def average():
    g = G("interest3")
    a = ix.average_orders(g)
    for f, x in a.items():
        print(f"  {f:<8} {x} = {f4(x)}")
    print(f"  sum {sum(a.values(), F(0))} = {f4(sum(a.values(), F(0)))}")
    print(f"  observed change {g.total}")


def acceptance():
    for gid in ("pair", "interest3", "second", "floored", "hedged"):
        g = G(gid)
        ac = ix.acceptance(g)
        print(f"{gid:<10} orders {ac['orders']:>3}  multiset {ac['multiset_ok']}  every order closes {ac['every_order_closes']}  average sum {ac['average_sum']}  total {ac['total']}  "
              f"average closes {ac['average_closes']}  subset form agrees {ac['subsets_agree']}  dividend form agrees {ac['dividends_agree']}")
    g = G("interest3")
    all_rows = list(ix.all_orders(g).items())
    # Counterexample 1: omit balance -> rate -> fx (5 orders weighted 1/5 each) -> arithmetic still closes to 13/5!
    five_rows = [(p, m) for p, m in all_rows if p != ("balance", "rate", "fx")]
    c5 = ix.verify_order_set(g, five_rows)
    print(f"omitted balance>rate>fx (5 orders): average closes {c5['average_closes']} (sum {c5['average_sum']}); "
          f"balance {c5['average']['balance']}, rate {c5['average']['rate']}, fx {c5['average']['fx']}; "
          f"count_ok {c5['count_ok']}; multiset_ok {c5['multiset_ok']}")
    # Counterexample 2: replace omitted path with a duplicate -> count=6 and arithmetic close, multiset FAILS!
    dup_rows = five_rows + [five_rows[0]]
    c6 = ix.verify_order_set(g, dup_rows)
    print(f"duplicated order restoring count=6: count_ok {c6['count_ok']}; average closes {c6['average_closes']}; "
          f"multiset_ok {c6['multiset_ok']}; overall passed {c6['passed']}")
    # Counterexample 3: corrupt one marginal by one cent (1/100) -> arithmetic FAILS!
    bad_rows = [(p, dict(m)) for p, m in all_rows]
    bad_rows[0][1]["rate"] += F(1, 100)
    cb = ix.verify_order_set(g, bad_rows)
    print(f"corrupted one marginal by +0.01: multiset_ok {cb['multiset_ok']}; every order closes {cb['every_order_closes']}; "
          f"average closes {cb['average_closes']}; overall passed {cb['passed']}")
    a = ix.average_orders(g)
    shown = {f: F(f"{float(x):.4f}") for f, x in a.items()}
    print("rounded to four places, the three allocations add to", sum(shown.values(), F(0)), "against", g.total, "-> exact agreement lost:", sum(shown.values(), F(0)) != g.total)
    bad = dict(a, rate=a["rate"] + F(1, 10 ** 9))
    print("one allocation nudged by 1e-9: sum equals total?", sum(bad.values(), F(0)) == g.total)


def pairs():
    print("distinct marginal contributions (a factor added to a coalition that does not hold it) against the work done by the orders")
    for gid in ("pair", "interest3", "symmetric"):
        g = G(gid)
        n = len(g.factors)
        seen = set()
        for p in itertools.permutations(g.factors):
            moved = set()
            for f in p:
                seen.add((frozenset(moved), f))
                moved.add(f)
        print(f"  {gid:<10} n={n}: distinct (coalition, factor) pairs {len(seen)} = n x 2^(n-1) = {n * 2 ** (n - 1)}; steps over all orders {factorial(n) * n}")
    bk = br.Book(ROOT / "data" / "ch12")
    n = len(bk.factors)
    print(f"  Chapter 12 book n={n}: distinct pairs n x 2^(n-1) = {n * 2 ** (n - 1)}; steps over all orders {factorial(n) * n}; states 2^n = {2 ** n}")


def table():
    g = G("interest3")
    d = ix.dividends(g)
    a = ix.average_orders(g)
    print("interaction table (exact dividends; each coalition's dividend is split equally among its members)")
    print("  coalition".ljust(26) + "dividend".rjust(12) + "".join(f.rjust(10) for f in g.factors))
    for s, x in d.items():
        share = x / len(s)
        print("  " + "+".join(s).ljust(24) + s4(x, 12) + "".join(s4(share, 10) if f in s else " " * 10 for f in g.factors))
    print("  " + "order average".ljust(24) + s4(sum(a.values(), F(0)), 12) + "".join(s4(a[f], 10) for f in g.factors))
    main = sum((x for s, x in d.items() if len(s) == 1), F(0))
    print(f"  main effects {s4(main)}, interactions {s4(g.total - main)}, share of interactions in the change {float((g.total - main) / g.total) * 100:.1f}%")


def symmetry():
    for gid in ("symmetric", "dummy", "interest3"):
        g = G(gid)
        pr = ix.properties(g)
        a = ix.average_orders(g)
        print(f"{gid}: efficiency {pr['efficiency']}; symmetric pairs {pr['symmetric_pairs']}; dummies {pr['dummies']}")
        print("   " + ", ".join(f"{f} {f4(x)}" for f, x in a.items()))
        if gid == "symmetric":
            m = ix.all_orders(g)
            print("   in one order a and b differ:", [ (p, f4(x['a']), f4(x['b'])) for p, x in list(m.items())[:2]])


def additive():
    """Linearity: the order average of a sum of values is the sum of the order averages, so a book can be split by position."""
    bk = br.Book(ROOT / "data" / "ch12")
    fs = bk.factors
    rows = {}
    for mask in range(1 << len(fs)):
        moved = frozenset(f for i, f in enumerate(fs) if mask >> i & 1)
        st = {f: (bk.closing[f] if f in moved else bk.opening[f]) for f in fs}
        rows[moved] = bk.state_rows(st)
    keys = sorted({k for r in rows.values() for k in r})

    class One(ix.Game):
        def __init__(self, k):
            self.id, self.title, self.spec = k, k, {}
            self.factors, self.old, self.new = list(fs), dict(bk.opening), dict(bk.closing)
            self._cache, self.evals = {}, 0
            self.k = k

        def v(self, moved):
            return rows[frozenset(moved)].get(self.k, F(0))
    tot = {f: F(0) for f in fs}
    per = {}
    for k in keys:
        sv = ix.shapley_subsets(One(k))
        per[k] = sv
        for f in fs:
            tot[f] += sv[f]
    book_sv = ix.average_orders(ix.book_game(bk))
    print(f"{len(keys)} positions; order average computed position by position and summed, against the book computed as a whole:")
    for f in fs:
        print(f"  {f:<12}{br.signed(tot[f], 16)}{br.signed(book_sv[f], 16)}  equal {tot[f] == book_sv[f]}")
    big = max(keys, key=lambda k: abs(per[k]["POSITIONS"]))
    print("  largest position under POSITIONS:", big, br.money(per[big]["POSITIONS"]))


def subsets():
    g = G("interest3")
    g2 = G("interest3")
    ix.all_orders(g)
    ix.shapley_subsets(g2)
    print(f"evaluations of the kernel with the cache: all orders {g.evals}, subset form {g2.evals} (both are 2^3 = 8 distinct states)")
    print("weights |S|!(n-|S|-1)!/n! for n = 3:", {r: str(F(factorial(r) * factorial(3 - r - 1), factorial(3))) for r in range(3)})
    n = 4
    print("weights for n = 4:", {r: str(F(factorial(r) * factorial(n - r - 1), factorial(n))) for r in range(n)})
    uncached = 0
    for p in itertools.permutations(g.factors):
        uncached += len(p) + 1
    print(f"without any cache the six orders ask for {uncached} valuations; with the cache {g.evals}")
    sv = ix.shapley_subsets(g2)
    print("subset-form result:", {f: str(x) for f, x in sv.items()})


def cost():
    print(ix.table([[r["n"], f"{r['orders']:,}", f"{r['naive_valuations']:,}", r["one_order"], f"{r['subsets']:,}", f"{r['sampled']:,}"] for r in ix.cost_rows(range(2, 13))],
                   ["n", "orders n!", "naive valuations", "one order", "subsets 2^n", "100 sampled"], [4, 14, 20, 12, 14, 14]))
    print("measured distinct valuations with a cache:")
    for n in range(2, 9):
        g = ix.scaling_game(n)
        t0 = time.perf_counter()
        ix.all_orders(g) if n <= 7 else None
        e_all = g.evals if n <= 7 else "-"
        g2 = ix.scaling_game(n)
        ix.shapley_subsets(g2)
        g3 = ix.scaling_game(n)
        ix.sampled(g3, 100, 11)
        print(f"  n={n}: all orders {e_all}, subset form {g2.evals}, 100 sampled orders {g3.evals}")


def regroup():
    g = G("interest3")
    for spec in ("balance;rate;fx", "balance;rate+fx", "balance+rate;fx", "balance+fx;rate", "balance+rate+fx"):
        bg, sv = ix.regroup(g, ix.parse_blocks(spec))
        print(f"  {spec:<20}" + "  ".join(f"{f} {f4(x)}" for f, x in sv.items()))
    print("splitting a factor: rate = level + spread, with the rate moving 0.04 -> 0.05 as level 0.04 -> 0.046 and spread 0 -> 0.004")
    spec = {"title": "four factors", "kernel": "product_sum", "factors": ["balance", "level", "spread", "fx"]}
    old = {"balance": F(100), "level": F("0.04"), "spread": F(0), "fx": F(1)}
    new = {"balance": F(120), "level": F("0.046"), "spread": F("0.004"), "fx": F("1.10")}

    class G4(ix.Game):
        def __init__(self):
            self.id, self.title, self.spec = "four", "four", spec
            self.factors, self.old, self.new = spec["factors"], old, new
            self._cache, self.evals = {}, 0
            self.kernel = lambda s: s["balance"] * (s["level"] + s["spread"]) * s["fx"]
    g4 = G4()
    sv4 = ix.average_orders(g4)
    print("  four players:      " + "  ".join(f"{f} {f4(x)}" for f, x in sv4.items()))
    print(f"  level + spread = {f4(sv4['level'] + sv4['spread'])} against the three-player rate {f4(ix.average_orders(g)['rate'])}")
    print(f"  total {f4(g4.total)} in both")
    print("splitting the balance multiplicatively: balance = units x price, units 100 -> 110 and price 1 -> 12/11 (the product is still 100 -> 120)")
    spec2 = {"title": "four factors, multiplicative split", "kernel": "product", "factors": ["units", "price", "rate", "fx"],
             "old": {"units": "100", "price": "1", "rate": "0.04", "fx": "1"}, "new": {"units": "110", "price": str(F(12, 11)), "rate": "0.05", "fx": "1.10"}}
    g5 = ix.Game("split", spec2)
    sv5 = ix.average_orders(g5)
    print("  four players:      " + "  ".join(f"{f} {f4(x)}" for f, x in sv5.items()))
    print(f"  units + price = {f4(sv5['units'] + sv5['price'])} against the balance of the three-player game {f4(ix.average_orders(g)['balance'])}; total {f4(g5.total)}")
    print("Chapter 12 book at five, three and two players:")
    bk = br.Book(ROOT / "data" / "ch12")
    cfg = ix.load(D14)["book_groups"]
    for name in ("five", "three", "two"):
        bg = ix.book_game(bk, cfg[name])
        sv = ix.average_orders(bg)
        print(f"  {name:<6}" + "  ".join(f"{f} {br.money(x)}" for f, x in sv.items()))


def desk():
    g = G("interest3")
    d = ix.dividends(g)
    owners = {"balance": "business desk", "rate": "treasury desk", "fx": "currency desk"}
    pol = {}
    pol["order average"] = ix.average_orders(g)
    for pname, order in (("fixed order balance, rate, fx", ["balance", "rate", "fx"]), ("fixed order fx, rate, balance", ["fx", "rate", "balance"])):
        pol[pname] = ix.sequential(g, order)
    o = ix.oat(g)
    inter = g.total - sum(o.values(), F(0))
    pol["one-at-a-time, interaction in its own line"] = dict(o, **{"interaction": inter})
    print("allocation by policy (the total is always " + f4(g.total) + ")")
    names = ["balance", "rate", "fx", "interaction"]
    print("  " + "policy".ljust(46) + "".join(n.rjust(12) for n in names) + "         sum")
    for k, m in pol.items():
        print("  " + k.ljust(46) + "".join((s4(m[n], 12) if n in m else " " * 12) for n in names) + s4(sum(m.values(), F(0)), 12))
    print("the rate desk's figure ranges from", f4(min(m["rate"] for m in ix.all_orders(g).values())), "to", f4(max(m["rate"] for m in ix.all_orders(g).values())))
    print("owners:", owners)
    print(f"interaction dividends: {', '.join('+'.join(s) + ' ' + f4(x) for s, x in d.items() if len(s) > 1)}")


def floor():
    g = G("floored")
    orders("floored")
    a = ix.average_orders(g)
    o = ix.oat(g)
    print("order average:", {f: f4(x) for f, x in a.items()})
    print("one-at-a-time:", {f: f4(x) for f, x in o.items()}, "unexplained", f4(g.total - sum(o.values(), F(0))))
    print("the rate moves 0.04 -> 0.05 but the floor 0.045 holds the opening rate up: opening kernel rate", max(g.old["rate"], F("0.045")))
    d = ix.dividends(g)
    print("dividends:", {"+".join(s): f4(x) for s, x in d.items()})


def hedged():
    g = G("hedged")
    print(f"{g.title}")
    for p in itertools.permutations(g.factors):
        m = ix.sequential(g, p)
        print(f"  {' > '.join(p):<8} x {s4(m['x'], 10)}  y {s4(m['y'], 10)}")
    a = ix.average_orders(g)
    o = ix.oat(g)
    print(f"  one-at-a-time x {s4(o['x'], 10)} y {s4(o['y'], 10)}; order average x {s4(a['x'], 10)} y {s4(a['y'], 10)}")
    print(f"  value with only x moved: {f4(g.v({'x'}))}; opening {f4(g.opening)} -> the hedge makes the one-at-a-time effect of x zero")
    print(f"  value with y at its closing value and x moved: {f4(g.v({'x', 'y'}) - g.v({'y'}))}")


def paper():
    g = G("paper_example")
    print("Equation as printed in the source: P(X, Y) = X*Y + Y(0)*(X(0) - X); X 0.95 -> 0.79, Y 880 -> 1110 (inputs as printed)")
    print(f"  P(0) = {ix.fmt(g.opening, 1)}  P(1) = {ix.fmt(g.closing, 1)}  change {ix.fmt(g.total, 1)}  ({float(g.total / g.opening) * 100:.1f}%)")
    o = ix.oat(g)
    a = ix.average_orders(g)
    print(f"  one-at-a-time: X {s4(o['x'], 10)}  Y {s4(o['y'], 10)}")
    print(f"  X first: X {s4(ix.sequential(g, ['x', 'y'])['x'], 10)};  Y first: X {s4(ix.sequential(g, ['y', 'x'])['x'], 10)}")
    print(f"  order average from the printed inputs: X {s4(a['x'], 10)}  Y {s4(a['y'], 10)}")
    print("  the source reports order-average contributions of 20.45 for X and 161.25 for Y; the printed inputs do not reproduce them")
    print("  the first two statements of the source (P(0) = 836.0, P(1) = 1017.7, OAT contribution of X zero) are reproduced")


def book():
    bk = br.Book(ROOT / "data" / "ch12")
    g = ix.book_game(bk)
    t0 = time.perf_counter()
    ords = ix.all_orders(g)
    avg = ix.average_orders(g, ords)
    print(f"Chapter 12 book: {len(ords)} orders, {g.evals} distinct valuations, total {br.money(g.total)}")
    rg = ix.ranges(g, ords)
    for f in g.factors:
        r = rg[f]
        print(f"  {f:<12} min {br.signed(r['min'], 14)} ({','.join(x[:3] for x in r['min_order'])})  max {br.signed(r['max'], 14)} ({','.join(x[:3] for x in r['max_order'])})  average {br.signed(avg[f], 14)}")
    print("  every order closes:", all(sum(m.values(), F(0)) == g.total for m in ords.values()), "; average equals Book.shapley():", avg == bk.shapley())
    d = ix.dividends(g)
    big = sorted(d.items(), key=lambda kv: -abs(kv[1]))[:6]
    print("  largest dividends:")
    for s, x in big:
        print(f"    {'+'.join(s):<34}{br.signed(x, 14)}")
    o = ix.oat(g)
    print(f"  one-at-a-time sum {br.money(sum(o.values(), F(0)))}; unexplained {br.money(g.total - sum(o.values(), F(0)))}")


def admissible():
    cb = cf.CfBook(ROOT / "data" / "ch13")
    ok = ix.admissible_orders(cb)
    print(f"admissible orders: {len(ok)} of 120")
    firsts = {}
    for p in ok:
        firsts.setdefault(p.index("METHOD") < p.index("CURVES"), 0)
        firsts[p.index("METHOD") < p.index("CURVES")] += 1
    print("  METHOD before CURVES in every admissible order:", firsts == {True: 60})
    un = set()
    worst = None
    for p in itertools.permutations(cb.factors):
        r = cf.compatible_bridge(cb, p)
        un.add(r["lines"][-1][1])
        assert r["residual"] == 0
    print(f"  UNIDENTIFIED-001 over all 120 orders: {len(un)} distinct value(s): {br.money(list(un)[0])}")
    bk = br.Book(ROOT / "data" / "ch12")
    sums = {f: F(0) for f in cb.factors}
    for p in ok:
        r = bk.sequential(p)
        for s in r["steps"]:
            sums[s["factor"]] += s["delta"]
    fullavg = ix.average_orders(ix.book_game(bk))
    print("  order average over the 60 admissible orders against the 120-order average (Chapter 12 valuation; the reader rule is applied to admissibility only):")
    for f in cb.factors:
        print(f"    {f:<12}{br.signed(sums[f] / len(ok), 14)}{br.signed(fullavg[f], 14)}")
    cg = cb.value(cb.closing)
    print("  Chapter 13 closing value", br.money(cg), "and the Chapter 12 closing", br.money(bk.value(bk.closing)), "differ by", br.money(bk.value(bk.closing) - cg))
    pl = [(f, d) for f, d in cf.compatible_bridge(cb)["lines"]]
    print("  compatible bridge lines in the default order:", ", ".join(f"{f.split()[0]} {br.money(d)}" for f, d in pl))


def chain():
    g = G("interest3")
    cfg = ix.load(D14)["games"]["interest3"]
    for key in ("mid", "mid_even"):
        c = ix.chain(g, cfg[key])
        print(f"midpoint {key}: {cfg[key]}")
        for f in g.factors:
            print(f"  {f:<8}first {s4(c['first'][f], 10)} second {s4(c['second'][f], 10)} chained {s4(c['chained'][f], 10)} single {s4(c['single'][f], 10)} difference {s4(c['chained'][f] - c['single'][f], 10)}")
        print(f"  both add to {s4(sum(c['chained'].values(), F(0)))}")


def sampling():
    g = G("interest3")
    ex = ix.average_orders(g)
    print("sampled order average of the rate factor against the exact", f4(ex["rate"]))
    print("  m      mean        se     half-width(95%)   error")
    for m in (6, 12, 30, 100, 300, 1000):
        est, _ = ix.sampled(g, m, 2026)
        e = est["rate"]
        print(f"  {m:<5} {f4(e['mean']):>9} {float(e['se']):9.4f} {float(e['se']) * 1.96:12.4f} {float(e['mean'] - ex['rate']):+13.4f}")
    est, ords = ix.sampled(g, 12, 7)
    print("seed 7, 12 orders:", {f: f4(e["mean"]) for f, e in est.items()}, "orders drawn:", len(set(ords)), "distinct")
    import derive_ch14_oracle as o14
    print("independent sampler (tools/derive_ch14_oracle.py) agrees:", {f: v[0] == str(est[f]["mean"]) for f, v in o14.sample(o14.CFG["games"]["interest3"], 12, 7).items()})
    print("the standard error is a sampling error only; at m = 6 the sampler can repeat an order while missing another")


def stop():
    g = G("interest3")
    total = g.total
    print(f"decision size: the interaction owner moves when a figure is uncertain by more than 2% of the change ({f4(total * F(2, 100))})")
    for pct in (10, 5, 2, 1):
        tol = total * F(pct, 100)
        r = ix.stop_rule(g, "rate", tol, 2026)
        print(f"  tolerance {pct:>2}% of change ({f4(tol)}): orders used {r['used']:>4}, half-width {float(r['half_width']):.4f}, mean {f4(r['mean'])}, stopped {r['stopped']}")
    print("six orders already give the exact answer at n = 3; the stopping rule can use more draws than the enumeration:")
    r = ix.stop_rule(g, "rate", total * F(1, 100), 2026)
    print(f"  1% rule uses {r['used']} sampled orders against 6 exact orders")


def practicum():
    print("Practicum study: exact subset form against a sampled average to a 1% tolerance, by factor count (product game, factor i moves 1 -> (10+i)/10)")
    print("  n   total      subset evals   sampled orders   sampled evals   exact f1        sampled f1      error")
    for n in (3, 4, 5, 6, 8, 10, 12):
        g = ix.scaling_game(n)
        ex = ix.shapley_subsets(g)
        e1 = g.evals
        gs = ix.scaling_game(n)
        r = ix.stop_rule(gs, "f1", g.total * F(1, 100), 2026, batch=12, cap=3000)
        err = float(r["mean"] - ex["f1"])
        print(f"  {n:<3} {float(g.total):9.3f} {e1:>11,} {r['used']:>16,} {gs.evals:>15,}   {float(ex['f1']):9.5f}   {float(r['mean']):9.5f}   {err:+.5f}")
    print("where the proposal loses: a kinked game, where the contribution varies strongly with the order")
    for gid in ("interest3", "floored", "hedged"):
        g = G(gid)
        mid = g.factors[0]
        r = ix.stop_rule(g, mid, abs(g.total) * F(1, 50), 2026, batch=6, cap=3000)
        ex = ix.average_orders(g)
        print(f"  {gid:<10} factor {mid:<8} 2% tolerance: orders used {r['used']:>5} (exact enumeration needs {factorial(len(g.factors))}), stopped {r['stopped']}")


def reproduction():
    import derive_ch14_oracle as o14
    spec = o14.CFG["games"]["second"]
    g = G("second")
    print("independent reproduction on different data: the second fixture, sampled 40 orders, seed 99, by two implementations")
    est, _ = ix.sampled(g, 40, 99)
    other = o14.sample(spec, 40, 99)
    for f in g.factors:
        print(f"  {f:<8} engine mean {f4(est[f]['mean']):>14} se {float(est[f]['se']):.4f} | oracle mean {f4(F(other[f][0])):>14} se {other[f][1][:7]} | equal {str(est[f]['mean']) == other[f][0]}")
    ex = ix.average_orders(g)
    print("  exact order average:", {f: f4(x) for f, x in ex.items()})


def mix():
    g = G("mix")
    print(f"{g.title}: income opening {f4(g.opening)}, closing {f4(g.closing)}, change {s4(g.total)}")
    a = ix.average_orders(g)
    o = ix.oat(g)
    for f in g.factors:
        print(f"  {f:<8} one-at-a-time {s4(o[f], 10)}  order average {s4(a[f], 10)}")
    print(f"  range of the mix effect over the six orders: {f4(ix.ranges(g)['mix']['min'])} to {f4(ix.ranges(g)['mix']['max'])}")


def key_answers():
    pencil()
    g = G("interest3")
    a = ix.average_orders(g)
    print("order average:", {f: f4(x) for f, x in a.items()})
    book()


PROBES = {"pencil": pencil, "pairs": pairs, "additive": additive, "oat": oat, "orders": orders, "teaching-oracle": teaching_oracle, "second": second, "average": average,
          "acceptance": acceptance, "table": table, "symmetry": symmetry, "subsets": subsets, "cost": cost, "regroup": regroup,
          "desk": desk, "floor": floor, "hedged": hedged, "paper": paper, "book": book, "admissible": admissible, "chain": chain,
          "sampling": sampling, "stop": stop, "practicum": practicum, "reproduction": reproduction, "mix": mix, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        raise SystemExit(2)
    PROBES[sys.argv[1]]()
