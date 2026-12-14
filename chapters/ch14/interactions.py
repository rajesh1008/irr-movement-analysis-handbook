"""Chapter 14: interactions and ordering (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A game is a set of named factors, an opening and a closing value for each, and a kernel that values any state. A state is
a coalition: the set of factors already moved to their closing value. Every number is an exact Fraction. The module
computes the one-at-a-time effects, any sequential order, all n! orders and their average, the same average from the 2^n
subset values with the Shapley weights, the Moebius interaction dividends, regroupings of the factors, a seeded sample of
orders with its standard error, and a stopping rule.
"""
from __future__ import annotations

import itertools
import json
import math
from decimal import Decimal as D, getcontext
from fractions import Fraction as F
from pathlib import Path

getcontext().prec = 40


class GameError(ValueError):
    """The game, the order or the request is not valid."""


def fr(x) -> F:
    return F(str(x))


def fmt(x: F, places=4, w=0) -> str:
    """Half-up decimal display of an exact fraction (display only)."""
    scaled = x * 10 ** places
    n, d = scaled.numerator, scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    s = f"{abs(r) // 10 ** places:,}" + (f".{abs(r) % 10 ** places:0{places}d}" if places else "")
    s = ("-" + s) if r < 0 else s
    return s.rjust(w)


def sfmt(x: F, places=4, w=0) -> str:
    s = fmt(x, places)
    if not s.startswith("-") and set(s) - set("0.,"):
        s = "+" + s
    return s.rjust(w)


# ------------------------------------------------------------------ kernels
def _kernel(name, params):
    p = params or {}
    if name == "product":
        def k(s):
            out = F(1)
            for v in s.values():
                out *= v
            return out
        return k
    if name == "product_except":
        ign = set(p.get("ignore", []))

        def k(s):
            out = F(1)
            for f, v in s.items():
                if f not in ign:
                    out *= v
            return out
        return k
    if name == "floored_product":
        floor = fr(p["floor"])

        def k(s):
            out = F(1)
            for f, v in s.items():
                out *= max(v, floor) if f == p["rate"] else v
            return out
        return k
    if name == "hedged_equity":
        x0, y0 = fr(p["x0"]), fr(p["y0"])
        return lambda s: s[p["x"]] * s[p["y"]] + y0 * (x0 - s[p["x"]])
    raise GameError(f"unknown kernel {name}")


class Game:
    def __init__(self, gid, spec, start=None, end=None):
        self.id = gid
        self.title = spec.get("title", gid)
        self.spec = spec
        self.factors = list(spec["factors"])
        self.old = {f: fr(v) for f, v in (start or spec["old"]).items()}
        self.new = {f: fr(v) for f, v in (end or spec["new"]).items()}
        self.kernel = _kernel(spec["kernel"], spec.get("params"))
        self._cache: dict = {}
        self.evals = 0

    def state(self, moved):
        return {f: (self.new[f] if f in moved else self.old[f]) for f in self.factors}

    def v(self, moved) -> F:
        key = frozenset(moved)
        if key not in self._cache:
            self._cache[key] = self.kernel(self.state(key))
            self.evals += 1
        return self._cache[key]

    @property
    def opening(self):
        return self.v(frozenset())

    @property
    def closing(self):
        return self.v(frozenset(self.factors))

    @property
    def total(self):
        return self.closing - self.opening

    def between(self, start, end):
        return Game(self.id, self.spec, start, end)


class BlockGame(Game):
    """A game whose players are blocks of an underlying game: moving a block moves every factor in it."""

    def __init__(self, base, blocks):
        flat = [f for b in blocks.values() for f in b]
        if sorted(flat) != sorted(base.factors):
            raise GameError("the blocks must contain every factor exactly once")
        self.base, self.blocks = base, {k: list(v) for k, v in blocks.items()}
        self.id, self.title, self.spec = base.id, base.title + " (regrouped)", base.spec
        self.factors = list(blocks)
        self._cache, self.evals = {}, 0

    def v(self, moved) -> F:
        key = frozenset(moved)
        if key not in self._cache:
            inner = frozenset(f for b in key for f in self.blocks[b])
            self._cache[key] = self.base.v(inner)
            self.evals += 1
        return self._cache[key]


def load(folder, gid=None):
    cfg = json.loads((Path(folder) / "games.json").read_text(encoding="utf-8"))
    if gid is None:
        return cfg
    if gid not in cfg["games"]:
        raise GameError(f"unknown game {gid}; choose from {', '.join(cfg['games'])}")
    return Game(gid, cfg["games"][gid])


def scaling_game(n, kernel="product"):
    spec = {"title": f"{n} factors", "kernel": "product", "factors": [f"f{i}" for i in range(1, n + 1)],
            "old": {f"f{i}": "1" for i in range(1, n + 1)}, "new": {f"f{i}": str(F(10 + i, 10)) for i in range(1, n + 1)}}
    return Game(f"scaling{n}", spec)


# ------------------------------------------------------------------ attributions
def sequential(g, order):
    order = list(order)
    if sorted(order) != sorted(g.factors):
        raise GameError(f"the order must name each factor once: {', '.join(g.factors)}")
    moved, moves = set(), {}
    for f in order:
        before = g.v(moved)
        moved.add(f)
        moves[f] = g.v(moved) - before
    return moves


def oat(g):
    return {f: g.v({f}) - g.opening for f in g.factors}


def first_order(g, steps=10 ** 6):
    """Linear (slope times move) effect of each factor, with the slope read at the opening state.

    The slope of factor f is the forward difference over a step of one millionth of its move, taken from the opening
    state in the direction of the move. A factor that does not move has no effect. At a kink the slope depends on the
    side from which the step is taken, which is why the step direction is part of the definition.
    """
    out = {}
    for f in g.factors:
        d = g.new[f] - g.old[f]
        if d == 0:
            out[f] = F(0)
            continue
        h = d / steps
        st = dict(g.old)
        st[f] = g.old[f] + h
        out[f] = (g.kernel(st) - g.opening) / h * d
    return out


def all_orders(g):
    return {p: sequential(g, p) for p in itertools.permutations(g.factors)}


def average_orders(g, orders=None):
    orders = orders or all_orders(g)
    return {f: sum((m[f] for m in orders.values()), F(0)) / len(orders) for f in g.factors}


def shapley_subsets(g):
    """The same average from the 2^n coalition values: each marginal contribution weighted by |S|!(n-|S|-1)!/n!."""
    n = len(g.factors)
    out = {}
    for f in g.factors:
        others = [x for x in g.factors if x != f]
        tot = F(0)
        for r in range(n):
            w = F(math.factorial(r) * math.factorial(n - r - 1), math.factorial(n))
            for s in itertools.combinations(others, r):
                tot += w * (g.v(set(s) | {f}) - g.v(set(s)))
        out[f] = tot
    return out


def dividends(g):
    """Moebius dividends of every non-empty coalition (exact): the part of the value that belongs to the coalition alone."""
    fs = g.factors
    out = {}
    for r in range(1, len(fs) + 1):
        for s in itertools.combinations(fs, r):
            d = F(0)
            for k in range(r + 1):
                for t in itertools.combinations(s, k):
                    d += (-1) ** (r - k) * g.v(set(t))
            out[s] = d
    return out


def shapley_from_dividends(g):
    out = {f: F(0) for f in g.factors}
    for s, d in dividends(g).items():
        for f in s:
            out[f] += d / len(s)
    return out


def ranges(g, orders=None):
    orders = orders or all_orders(g)
    out = {}
    for f in g.factors:
        lo = min(orders.items(), key=lambda kv: (kv[1][f], kv[0]))
        hi = max(orders.items(), key=lambda kv: (kv[1][f], kv[0]))
        out[f] = {"min": lo[1][f], "min_order": lo[0], "max": hi[1][f], "max_order": hi[0], "range": hi[1][f] - lo[1][f]}
    return out


def verify_order_set(g, order_rows, weights=None):
    """Verify an explicit list of (permutation, marginal_dict) rows against exact permutation multiset,
    uniform 1/n! weights, per-order telescoping, total closure, and Shapley subset equality.

    Why this exists: any five complete orders with weights summing to one still close to g.total, and
    replacing an omitted permutation with a duplicate restores the factorial count n! while still closing.
    Only comparing the exact permutation multiset and weights catches both defects.
    """
    expected = list(itertools.permutations(g.factors))
    n_expected = len(expected)
    perms = [tuple(p) for p, _ in order_rows]
    if weights is None:
        w = [F(1, len(order_rows))] * len(order_rows) if order_rows else []
    else:
        w = [fr(x) for x in weights]
    count_ok = len(order_rows) == n_expected
    multiset_ok = sorted(perms) == sorted(expected)
    weights_ok = len(w) == n_expected and all(x == F(1, n_expected) for x in w) and sum(w, F(0)) == F(1)
    every_order_closes = bool(order_rows) and all(sum(m.values(), F(0)) == g.total for _, m in order_rows)
    avg = {f: sum((w[i] * order_rows[i][1][f] for i in range(len(order_rows))), F(0)) for f in g.factors} if order_rows else {f: F(0) for f in g.factors}
    avg_sum = sum(avg.values(), F(0))
    average_closes = avg_sum == g.total
    subsets_agree = shapley_subsets(g) == avg
    return {
        "orders": len(order_rows),
        "expected_orders": n_expected,
        "count_ok": count_ok,
        "multiset_ok": multiset_ok,
        "weights_ok": weights_ok,
        "every_order_closes": every_order_closes,
        "average": avg,
        "average_sum": avg_sum,
        "total": g.total,
        "average_closes": average_closes,
        "subsets_agree": subsets_agree,
        "passed": count_ok and multiset_ok and weights_ok and every_order_closes and average_closes and subsets_agree,
    }


def acceptance(g):
    """The acceptance challenge: every order closes on the observed total, exact permutation multiset & weights match,
    and the order average closes on the observed total and matches subset and dividend forms exactly."""
    orders = all_orders(g)
    chk = verify_order_set(g, list(orders.items()))
    avg = chk["average"]
    return {"orders": chk["orders"], "every_order_closes": chk["every_order_closes"],
            "multiset_ok": chk["multiset_ok"], "weights_ok": chk["weights_ok"],
            "average_sum": chk["average_sum"], "total": g.total, "average_closes": chk["average_closes"],
            "subsets_agree": chk["subsets_agree"], "dividends_agree": shapley_from_dividends(g) == avg}


def properties(g):
    """Efficiency, symmetry and dummy checks on the order average."""
    sv = average_orders(g)
    eff = sum(sv.values(), F(0)) == g.total
    sym = []
    for a, b in itertools.combinations(g.factors, 2):
        inter = all(g.v(s | {a}) == g.v(s | {b}) for s in _subsets([x for x in g.factors if x not in (a, b)]))
        if inter:
            sym.append((a, b, sv[a] == sv[b]))
    dummies = [f for f in g.factors if all(g.v(s | {f}) == g.v(s) for s in _subsets([x for x in g.factors if x != f]))]
    return {"efficiency": eff, "symmetric_pairs": sym, "dummies": [(f, sv[f] == 0) for f in dummies]}


def _subsets(items):
    for r in range(len(items) + 1):
        for s in itertools.combinations(items, r):
            yield frozenset(s)


def regroup(g, blocks):
    bg = BlockGame(g, blocks)
    return bg, average_orders(bg)


def parse_blocks(spec):
    """'balance;rate+fx' -> {'balance': ['balance'], 'rate+fx': ['rate', 'fx']}"""
    out = {}
    for part in spec.split(";"):
        names = [x for x in part.split("+") if x]
        out["+".join(names)] = names
    return out


# ------------------------------------------------------------------ cost
def cost_rows(ns, m=None):
    rows = []
    for n in ns:
        mm = m or 100
        rows.append({"n": n, "orders": math.factorial(n), "naive_valuations": math.factorial(n) * n + math.factorial(n),
                     "one_order": n + 1, "subsets": 2 ** n, "sampled": mm * n + 1})
    return rows


# ------------------------------------------------------------------ sampling
class Lcg:
    def __init__(self, seed, a=1103515245, c=12345, m=2 ** 31):
        self.x, self.a, self.c, self.m = seed % m, a, c, m

    def next(self):
        self.x = (self.a * self.x + self.c) % self.m
        return self.x >> 16


def sample_orders(factors, m, seed, cfg=None):
    rng = Lcg(seed)
    out = []
    for _ in range(m):
        p = list(factors)
        for i in range(len(p) - 1, 0, -1):
            j = rng.next() % (i + 1)
            p[i], p[j] = p[j], p[i]
        out.append(tuple(p))
    return out


def dsqrt(x: F) -> D:
    return (D(x.numerator) / D(x.denominator)).sqrt()


def sampled(g, m, seed, orders=None):
    orders = orders or sample_orders(g.factors, m, seed)
    moves = [sequential(g, p) for p in orders]
    n = len(moves)
    out = {}
    for f in g.factors:
        xs = [mv[f] for mv in moves]
        mean = sum(xs, F(0)) / n
        var = sum(((x - mean) ** 2 for x in xs), F(0)) / (n - 1) if n > 1 else F(0)
        out[f] = {"mean": mean, "sd": dsqrt(var), "se": dsqrt(var / n)}
    return out, orders


def stop_rule(g, factor, tolerance: F, seed, batch=6, cap=600, z=F(49, 25)):
    """Draw orders in batches until z times the standard error of one factor falls to the tolerance, or the cap is reached."""
    orders = sample_orders(g.factors, cap, seed)
    used = 0
    while used < cap:
        used = min(cap, used + batch)
        est, _ = sampled(g, used, seed, orders[:used])
        half = D(z.numerator) / D(z.denominator) * est[factor]["se"]
        if used >= 2 * batch and half <= D(tolerance.numerator) / D(tolerance.denominator):
            return {"used": used, "half_width": half, "mean": est[factor]["mean"], "stopped": True}
    return {"used": used, "half_width": half, "mean": est[factor]["mean"], "stopped": False}


# ------------------------------------------------------------------ chaining sub-intervals
def chain(g, mid):
    """Order-averaged attribution over two sub-intervals, added, against the single interval."""
    first = g.between(g.old, {f: fr(mid[f]) for f in g.factors})
    second = g.between({f: fr(mid[f]) for f in g.factors}, g.new)
    a, b, whole = average_orders(first), average_orders(second), average_orders(g)
    return {"first": a, "second": b, "chained": {f: a[f] + b[f] for f in g.factors}, "single": whole}


# ------------------------------------------------------------------ the Chapter 12 and Chapter 13 books
def book_game(bk, groups=None):
    from . import bridge as br

    class _BookGame(Game):
        def __init__(self):
            self.id, self.title, self.spec = "ch12-book", "Chapter 12 five-factor book", {}
            self.bk = bk
            self.factors = list(bk.factors)
            self.old, self.new = dict(bk.opening), dict(bk.closing)
            self._cache, self.evals = {}, 0

        def v(self, moved):
            key = frozenset(moved)
            if key not in self._cache:
                st = {f: (bk.closing[f] if f in key else bk.opening[f]) for f in bk.factors}
                self._cache[key] = bk.value(st)
                self.evals += 1
            return self._cache[key]

    g = _BookGame()
    if groups:
        blocks = {"+".join(b): list(b) for b in groups}
        return BlockGame(g, blocks)
    return g


def admissible_orders(cb):
    """Orders of the five factors in which no state visited is undefined for the Chapter 13 readers."""
    from . import counterfactual as cf
    ok = []
    for p in itertools.permutations(cb.factors):
        cur = dict(cb.opening)
        good = True
        for f in p:
            cur = cb.with_factor(cur, f, cb.closing[f])
            try:
                cb.value(cur)
            except cf.HybridError:
                good = False
                break
        if good:
            ok.append(p)
    return ok


def table(rows, header, widths):
    line = "".join(h.ljust(w) if i == 0 else h.rjust(w) for i, (h, w) in enumerate(zip(header, widths)))
    out = [line]
    for r in rows:
        out.append("".join(str(c).ljust(w) if i == 0 else str(c).rjust(w) for i, (c, w) in enumerate(zip(r, widths))))
    return "\n".join(out)


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk interactions")
    ap.add_argument("folder")
    ap.add_argument("--game", default="interest3")
    for fl in ("orders", "linear", "oat", "shapley", "dividends", "ranges", "accept", "properties", "chain", "json", "book", "admissible"):
        ap.add_argument("--" + fl, action="store_true")
    ap.add_argument("--order")
    ap.add_argument("--regroup")
    ap.add_argument("--sample", type=int)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--stop")
    ap.add_argument("--factor")
    ap.add_argument("--mid", default="mid")
    ap.add_argument("--cost", type=int)
    ap.add_argument("--places", type=int, default=4)
    a = ap.parse_args(argv)
    P = a.places
    try:
        if a.cost:
            rows = cost_rows(range(2, a.cost + 1))
            print(table([[r["n"], f"{r['orders']:,}", f"{r['naive_valuations']:,}", r["one_order"], f"{r['subsets']:,}", f"{r['sampled']:,}"] for r in rows],
                        ["n", "orders n!", "naive valuations", "one order", "subsets 2^n", "100 sampled"], [4, 14, 20, 12, 14, 14]))
            return 0
        if a.book or a.admissible:
            from . import bridge as br
            from . import counterfactual as cf
            if a.admissible:
                cb = cf.CfBook(Path(a.folder) / ".." / "ch13")
                ok = admissible_orders(cb)
                print(f"admissible orders: {len(ok)} of 120 (the reader of method 1 cannot read the schema-2 curve)")
                for p in ok[:3]:
                    print("  " + ",".join(p))
                return 0
            bk = br.Book(Path(a.folder) / ".." / "ch12")
            groups = load(a.folder)["book_groups"][a.regroup or "five"]
            g = book_game(bk, groups)
            ac = acceptance(g) if len(g.factors) <= 5 else None
            sv = average_orders(g)
            print(f"Chapter 12 book as {len(g.factors)} players; total {br.money(g.total)}; subset evaluations {g.evals}")
            for f, x in sv.items():
                print(f"  {f:<36}{br.signed(x, 16)}")
            print(f"  orders {ac['orders']}; every order closes {ac['every_order_closes']}; average closes {ac['average_closes']}")
            return 0 if ac["every_order_closes"] and ac["average_closes"] else 2
        g = load(a.folder, a.game)
        if a.regroup:
            bg, sv = regroup(g, parse_blocks(a.regroup))
            print(f"{g.title}: players {', '.join(bg.factors)}")
            for f, x in sv.items():
                print(f"  {f:<22}{sfmt(x, P, 14)}")
            print(f"  sum {sfmt(sum(sv.values(), F(0)), P, 14)} (total {sfmt(g.total, P, 14)})")
            return 0
        if a.order:
            mv = sequential(g, a.order.split(","))
            print(f"order {a.order}")
            for f, x in mv.items():
                print(f"  {f:<12}{sfmt(x, P, 14)}")
            print(f"  sum {sfmt(sum(mv.values(), F(0)), P, 14)} (total {sfmt(g.total, P, 14)})")
            return 0 if sum(mv.values(), F(0)) == g.total else 2
        if a.sample:
            est, ords = sampled(g, a.sample, a.seed)
            print(f"{g.title}: {a.sample} sampled orders, seed {a.seed}")
            for f, e in est.items():
                print(f"  {f:<12}mean {sfmt(e['mean'], P, 12)}  se {float(e['se']):.{P}f}")
            return 0
        if a.stop:
            fac = a.factor or g.factors[0]
            r = stop_rule(g, fac, fr(a.stop), a.seed)
            print(f"stop rule for {fac}: tolerance {a.stop}; used {r['used']} orders; half-width {float(r['half_width']):.{P}f}; "
                  f"mean {sfmt(r['mean'], P)}; stopped {r['stopped']}")
            return 0 if r["stopped"] else 2
        if a.chain:
            c = chain(g, load(a.folder)["games"][g.id][a.mid])
            print(f"{g.title}: two sub-intervals against one interval (order-averaged)")
            for f in g.factors:
                print(f"  {f:<12}first {sfmt(c['first'][f], P, 11)} second {sfmt(c['second'][f], P, 11)} chained {sfmt(c['chained'][f], P, 11)} single {sfmt(c['single'][f], P, 11)}")
            return 0
        if a.json:
            ac = acceptance(g)
            print(json.dumps({"game": g.id, "shapley": {f: str(x) for f, x in average_orders(g).items()}, "oat": {f: str(x) for f, x in oat(g).items()},
                              "total": str(g.total)}, indent=1))
            return 0
        print(f"{g.title}: opening {fmt(g.opening, P)}, closing {fmt(g.closing, P)}, change {sfmt(g.total, P)}")
        if a.orders or not any([a.linear, a.oat, a.shapley, a.dividends, a.ranges, a.accept, a.properties]):
            orders = all_orders(g)
            print("  " + "order".ljust(22) + "".join(f.rjust(12) for f in g.factors) + "         sum")
            for p, m in orders.items():
                print("  " + ",".join(x[:3] for x in p).ljust(22) + "".join(sfmt(m[f], P, 12) for f in g.factors) + sfmt(sum(m.values(), F(0)), P, 12))
        if a.linear:
            lo = first_order(g)
            for f, x in lo.items():
                print(f"  first-order {f:<12}{sfmt(x, P, 14)}")
            print(f"  sum {sfmt(sum(lo.values(), F(0)), P, 14)}; change {sfmt(g.total, P, 14)}; error {sfmt(g.total - sum(lo.values(), F(0)), P, 14)}")
        if a.oat:
            o = oat(g)
            for f, x in o.items():
                print(f"  one-at-a-time {f:<10}{sfmt(x, P, 14)}")
            print(f"  sum {sfmt(sum(o.values(), F(0)), P, 14)}; unexplained {sfmt(g.total - sum(o.values(), F(0)), P, 14)}")
        if a.shapley:
            sv = average_orders(g)
            for f, x in sv.items():
                print(f"  order average {f:<10}{sfmt(x, P, 14)}   exact {x}")
            print(f"  sum {sfmt(sum(sv.values(), F(0)), P, 14)}")
        if a.dividends:
            for s, d in dividends(g).items():
                print(f"  {'+'.join(s):<22}{sfmt(d, P, 14)}")
        if a.ranges:
            for f, r in ranges(g).items():
                print(f"  {f:<10}min {sfmt(r['min'], P, 12)} ({','.join(x[:3] for x in r['min_order'])})  max {sfmt(r['max'], P, 12)} ({','.join(x[:3] for x in r['max_order'])})  range {fmt(r['range'], P)}")
        if a.properties:
            print(f"  {properties(g)}")
        if a.accept:
            ac = acceptance(g)
            for k, v in ac.items():
                print(f"  {k}: {v}")
            return 0 if ac["every_order_closes"] and ac["average_closes"] and ac["subsets_agree"] and ac["dividends_agree"] else 2
        return 0
    except (GameError, KeyError, FileNotFoundError, ValueError) as e:
        print(f"REJECTED: {e}")
        return 2
