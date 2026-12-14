"""Chapter 12: exact bridge arithmetic (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A five-factor substitution bridge of the value of the asset book between two business dates. The factors are the
population of positions, the curve version, the foreign-exchange rate, the assumption version and the method version.
A state is one choice of each factor. The bridge moves from the opening state to the closing state one factor at a time,
in a stated order, and every step is the exact difference of two values, held as Fractions (unrounded). The steps then
telescope: their sum equals closing minus opening with a raw residual of exactly zero. Rounding happens only when a
number is displayed.

The valuation is a teaching model, not the Chapter 10 cash-flow engine: each position pays an annual coupon at its own
rate times the accrual fraction of the method, prepays a constant fraction of its balance each year (the assumption
version), and repays the remainder at its tenor bucket (1, 2, 3 or 5 years). Flows are discounted at the zero curve
of the curve version, interpolated linearly in the zero rate between pillars, and translated at the FX version.
The population comes from the Chapter 11 lineage, which must have an empty unexplained class before a bridge starts.
"""
from __future__ import annotations

import csv
import itertools
import json
from decimal import ROUND_HALF_UP, Decimal as D
from fractions import Fraction as F
from pathlib import Path

from . import lineage as ln


class BridgeError(ValueError):
    """The bridge cannot be built or does not close."""


def _csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def fr(x) -> F:
    return F(str(x))


def money(x: F, places=2) -> str:
    """Half-up rounding of an exact Fraction for display only."""
    scaled = x * (10 ** places)
    n = scaled.numerator
    d = scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    s = f"{abs(r) // 10 ** places:,}" + (f".{abs(r) % 10 ** places:0{places}d}" if places else "")
    return ("-" + s) if r < 0 else s


def money_r(x: F, places=2) -> F:
    """The displayed (rounded) value as an exact Fraction."""
    scaled = x * (10 ** places)
    n, d = scaled.numerator, scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    return F(-r if n < 0 else r, 10 ** places)


def signed(x: F, w=15, places=2) -> str:
    s = money(x, places)
    return f"{('+' + s) if not s.startswith('-') and s != '0.00' else s:>{w}}"


class Book:
    def __init__(self, folder, lineage_folder=None):
        self.folder = Path(folder)
        self.cfg = json.loads((self.folder / "states.json").read_text(encoding="utf-8"))
        self.factors = list(self.cfg["factors"])
        self.opening = dict(self.cfg["opening"])
        self.closing = dict(self.cfg["closing"])
        self.terms = {r["key"]: {"cls": r["cls"], "coupon": fr(r["coupon"]), "years": int(r["years"])}
                      for r in _csv(self.folder / "terms.csv")}
        self.fx = {r["rate_id"]: fr(r["rate"]) for r in _csv(self.folder / "fx.csv")}
        self.cpr = {}
        for r in _csv(self.folder / "assumptions.csv"):
            self.cpr[(int(r["version"]), r["cls"])] = fr(r["cpr"])
        self.accr = {}
        self.accr_default = {}
        for r in _csv(self.folder / "methods.csv"):
            v = int(r["version"])
            a = F(int(r["accrual_num"]), int(r["accrual_den"]))
            if r["cls"] == "*":
                self.accr_default[v] = a
            else:
                self.accr[(v, r["cls"])] = a
        self.curve_rows = _csv(self.folder / ".." / "ch07" / "curve_quotes.csv")
        self.pillars = list(self.cfg["pillars"])
        self.tol = D(self.cfg["tolerance"])
        self.lineage_folder = Path(lineage_folder) if lineage_folder else self.folder / ".." / "ch11"
        self.lb = ln.Book(self.lineage_folder)
        self.override = {}   # optional {(date, key): balance} used by labs that corrupt an input
        self._pops = {}

    # ---------------------------------------------------------------- inputs
    def population(self, date) -> dict:
        """{key: balance} of the asset side on a date, straight from the Chapter 11 snapshot."""
        if date not in self._pops:
            rows = {r["key"]: F(str(r["balance"])) for r in ln.snapshot(self.lb, date) if r["side"] == "asset"}
            for (d, k), b in self.override.items():
                if d == date:
                    rows[k] = b
            self._pops[date] = rows
        return self._pops[date]

    def input_dates(self, state) -> dict:
        crows = [r for r in self.curve_rows if r["curve_id"] == state["CURVES"]]
        fxrows = [r for r in _csv(self.folder / "fx.csv") if r["rate_id"] == state["FX"]]
        if not crows or not fxrows:
            raise BridgeError("a curve or FX version in the state is not in the input files")
        return {"POSITIONS": state["POSITIONS"], "CURVES": crows[0]["curve_date"], "FX": fxrows[0]["as_of"]}

    def dates_consistent(self):
        bad = []
        for name, st in (("opening", self.opening), ("closing", self.closing)):
            d = self.input_dates(st)
            for f in ("CURVES", "FX"):
                if d[f] != d["POSITIONS"]:
                    bad.append(f"{name}: {f} dated {d[f]} but POSITIONS dated {d['POSITIONS']}")
        return bad

    def tie(self, res=None):
        """Population balances of the two states against the Chapter 11 reconciliation: (opening gap, closing gap)."""
        res = res or self.gate()[0]
        rec = ln.reconcile(res)["asset"]
        o = sum(self.population(self.opening["POSITIONS"]).values(), F(0)) - F(str(rec["opening"]))
        c = sum(self.population(self.closing["POSITIONS"]).values(), F(0)) - F(str(rec["closing"]))
        return o, c

    def zero_curve(self, curve_id) -> dict:
        rows = [r for r in self.curve_rows if r["curve_id"] == curve_id]
        if not rows:
            raise BridgeError(f"curve version {curve_id} is not in the quote file")
        want = {1: "12M", 2: "2Y", 3: "3Y", 5: "5Y"}
        z = {}
        for y, t in want.items():
            q = [r for r in rows if r["tenor"] == t]
            if not q:
                raise BridgeError(f"{curve_id} has no {t} pillar")
            z[y] = fr(q[0]["quote"]) / 100
        z[4] = (z[3] + z[5]) / 2
        return z

    def class_params(self, cls, assump, method):
        if (assump, cls) not in self.cpr:
            # a class with no row at a version keeps the version-1 value
            cpr = self.cpr[(1, cls)]
        else:
            cpr = self.cpr[(assump, cls)]
        accr = self.accr.get((method, cls), self.accr_default.get(method, self.accr_default[1]))
        return cpr, accr

    # ---------------------------------------------------------------- valuation
    def value_position(self, key, bal: F, curve: dict, assump, method) -> F:
        t = self.terms.get(key)
        if t is None:
            raise BridgeError(f"no valuation terms for {key}")
        cpr, accr = self.class_params(t["cls"], assump, method)
        s, pv = bal, F(0)
        for k in range(1, t["years"] + 1):
            interest = s * t["coupon"] * accr
            if k < t["years"]:
                pre = s * cpr
                cash = interest + pre
                s = s - pre
            else:
                cash = interest + s
            pv += cash / (1 + curve[k]) ** k
        return pv

    def state_rows(self, state: dict) -> dict:
        """{key: value in the reporting currency} for one state of the five factors."""
        pop = self.population(state["POSITIONS"])
        curve = self.zero_curve(state["CURVES"])
        fx = self.fx[state["FX"]]
        return {k: fx * self.value_position(k, b, curve, state["ASSUMPTIONS"], state["METHOD"]) for k, b in pop.items()}

    def value(self, state: dict) -> F:
        return sum(self.state_rows(state).values(), F(0))

    def with_factor(self, state, factor, to):
        s = dict(state)
        s[factor] = to
        return s

    # ---------------------------------------------------------------- the bridge
    def gate(self):
        """The Chapter 11 gate: the unexplained class must be empty before a bridge starts."""
        d0, d1 = self.cfg["pair"]
        res = ln.classify(self.lb, d0, d1)
        un = [x["key"] for x in res["lines"] if x["class"] == "UNEXPLAINED"]
        return res, un

    def sequential(self, order=None, start=None, end=None):
        order = list(order or self.factors)
        if sorted(order) != sorted(self.factors):
            raise BridgeError(f"the order must name each factor once: {', '.join(self.factors)}")
        start, end = dict(start or self.opening), dict(end or self.closing)
        cur = dict(start)
        v_prev = self.value(cur)
        v0 = v_prev
        steps = []
        for f in order:
            cur = self.with_factor(cur, f, end[f])
            v = self.value(cur)
            steps.append({"factor": f, "from": start[f], "to": end[f], "before": v_prev, "after": v, "delta": v - v_prev})
            v_prev = v
        v1 = self.value(end)
        total = sum((s["delta"] for s in steps), F(0))
        return {"order": order, "opening": v0, "closing": v1, "steps": steps, "sum": total, "residual": (v1 - v0) - total}

    def ledger(self, order=None):
        """Driver ledger: for each step, the per-key change in value, so that the columns sum to the steps."""
        order = list(order or self.factors)
        cur = dict(self.opening)
        prev = self.state_rows(cur)
        cols = {}
        for f in order:
            cur = self.with_factor(cur, f, self.closing[f])
            now = self.state_rows(cur)
            col = {}
            for k in sorted(set(prev) | set(now)):
                col[k] = now.get(k, F(0)) - prev.get(k, F(0))
            cols[f] = col
            prev = now
        keys = sorted({k for c in cols.values() for k in c})
        return {"order": order, "keys": keys, "cols": cols}

    def positions_by_class(self, res=None):
        """The positions step split by the Chapter 11 class, valued in the opening state of the other factors."""
        res = res or self.gate()[0]
        base = dict(self.opening)
        after = self.with_factor(base, "POSITIONS", self.closing["POSITIONS"])
        v0, v1 = self.state_rows(base), self.state_rows(after)
        cls_of = {}
        for x in res["lines"]:
            if x["class"] in ("SUCCEEDED", "SPLIT", "MERGED"):
                cls_of[x["key"]] = "SUCCESSION"
                for c in x["children"]:
                    cls_of[c] = "SUCCESSION"
            elif x["class"] == "INCEPTION":
                cls_of[x["key"]] = "INCEPTION"
            else:
                cls_of[x["key"]] = x["class"]
        out = {}
        for k in sorted(set(v0) | set(v1)):
            c = cls_of.get(k)
            if c is None:
                raise BridgeError(f"{k} is in a snapshot but has no lineage class")
            out[c] = out.get(c, F(0)) + v1.get(k, F(0)) - v0.get(k, F(0))
        order = ["CONTINUING", "SUCCESSION", "INCEPTION", "RUNOFF", "REMOVED"]
        return {c: out[c] for c in sorted(out, key=lambda c: (order.index(c) if c in order else len(order), c))}

    def dividends(self):
        """Harsanyi dividends of the five-factor value function over all 32 states (exact)."""
        fs = self.factors
        vals = {}
        for mask in range(1 << len(fs)):
            st = {f: (self.closing[f] if mask >> i & 1 else self.opening[f]) for i, f in enumerate(fs)}
            vals[mask] = self.value(st)
        div = {}
        for mask in range(1 << len(fs)):
            d = F(0)
            sub = mask
            while True:
                d += (-1) ** (bin(mask).count("1") - bin(sub).count("1")) * vals[sub]
                if sub == 0:
                    break
                sub = (sub - 1) & mask
            div[mask] = d
        names = lambda m: tuple(f for i, f in enumerate(fs) if m >> i & 1)
        return {"values": vals, "dividends": {names(m): d for m, d in div.items() if m}, "base": vals[0]}

    def one_at_a_time(self):
        out = {}
        for f in self.factors:
            st = self.with_factor(self.opening, f, self.closing[f])
            out[f] = self.value(st) - self.value(self.opening)
        v0, v1 = self.value(self.opening), self.value(self.closing)
        return {"effects": out, "residual": (v1 - v0) - sum(out.values(), F(0)), "opening": v0, "closing": v1}

    def shapley(self):
        """Average of all 120 sequential orders (computed from the dividends: each subset splits equally)."""
        dv = self.dividends()["dividends"]
        out = {f: F(0) for f in self.factors}
        for names, d in dv.items():
            for f in names:
                out[f] += d / len(names)
        return out

    def all_orders_close(self):
        worst = F(0)
        n = 0
        for perm in itertools.permutations(self.factors):
            r = self.sequential(perm)
            worst = max(worst, abs(r["residual"]))
            n += 1
        return n, worst

    def display_categories(self, order=None):
        """Display categories chosen after the interactions are known: they regroup exact lines, never rescale them."""
        r = self.sequential(order)
        by = {s["factor"]: s["delta"] for s in r["steps"]}
        cls = self.positions_by_class() if (order is None or list(order)[0] == "POSITIONS") else None
        out = {}
        if cls is not None:
            out["additions"] = cls.get("INCEPTION", F(0))
            out["runoff"] = cls.get("RUNOFF", F(0))
            out["removals"] = cls.get("REMOVED", F(0))
            out["mapping"] = cls.get("SUCCESSION", F(0))
            out["continuing balances"] = cls.get("CONTINUING", F(0))
        else:
            out["positions"] = by["POSITIONS"]
        out["market"] = by["CURVES"] + by["FX"]
        out["assumptions"] = by["ASSUMPTIONS"]
        out["method"] = by["METHOD"]
        out["residual"] = r["residual"]
        return out, r


# ------------------------------------------------------------------ broken bridges for the labs

def oat_bridge(bk: Book):
    return bk.one_at_a_time()


def rebased_bridge(bk: Book, order=None):
    """A bridge that restores the opening input after each step instead of carrying it: it is the one-at-a-time bridge
    in sequential clothes, and it does not telescope."""
    return bk.one_at_a_time()


def rounded_state_bridge(bk: Book, places=0, order=None):
    """A bridge whose intermediate values are rounded before the next step is taken."""
    order = list(order or bk.factors)
    cur = dict(bk.opening)
    prev = money_r(bk.value(cur), places)
    steps = []
    for f in order:
        cur = bk.with_factor(cur, f, bk.closing[f])
        v = money_r(bk.value(cur), places)
        steps.append((f, v - prev))
        prev = v
    v0, v1 = bk.value(bk.opening), bk.value(bk.closing)
    return {"steps": steps, "residual": (v1 - v0) - sum((d for _, d in steps), F(0))}


# ------------------------------------------------------------------ CLI

CODE = {'POSITIONS': 'POS', 'CURVES': 'CRV', 'FX': 'FX', 'ASSUMPTIONS': 'ASM', 'METHOD': 'MTH'}


def _line(label, x, w=34):
    return f"  {label:<{w}}{signed(x)}"


def main(argv) -> int:
    if not argv:
        print("usage: irr_walk bridge DATA_FOLDER [--gate | --classes | --ledger | --interactions | --oat | --order A,B,C,D,E | --display | --rounded | --telescope | --shapley | --value SPEC | --json | --broken | --curve-only]")
        return 2
    folder, flags = argv[0], argv[1:]
    try:
        bk = Book(folder)
        if "--drop-successor" in flags:
            gone = flags[flags.index("--drop-successor") + 1]
            bk.lb.successors = [r for r in bk.lb.successors if r["old_key"] != gone]
        if "--closing-curve" in flags:
            bk.closing["CURVES"] = flags[flags.index("--closing-curve") + 1]
        order = None
        if "--order" in flags:
            order = flags[flags.index("--order") + 1].split(",")
        res, un = bk.gate()
        if "--gate" in flags:
            print(f"Chapter 11 gate for {bk.cfg['pair'][0]} -> {bk.cfg['pair'][1]}: {len(res['lines'])} lineage lines, unexplained class: {len(un)}")
            counts = {}
            for x in res["lines"]:
                if x["side"] == "asset":
                    counts[x["class"]] = counts.get(x["class"], 0) + 1
            print("  asset lines by class: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
            rec = ln.reconcile(res)["asset"]
            print(f"  asset opening {money(F(str(rec['opening'])))} closing {money(F(str(rec['closing'])))} residual {rec['residual']}")
            return 2 if un else 0
        if un:
            print(f"REJECTED: the lineage has unexplained exits ({', '.join(un)}); a bridge cannot start on a population that does not reconcile")
            return 2
        if "--value" in flags:
            spec = dict(p.split("=") for p in flags[flags.index("--value") + 1].split(","))
            st = dict(bk.opening)
            for k, v in spec.items():
                if k not in bk.factors:
                    raise BridgeError(f"unknown factor {k}")
                st[k] = int(v) if k in ("ASSUMPTIONS", "METHOD") else v
            v = bk.value(st)
            print("state: " + ", ".join(f"{f}={st[f]}" for f in bk.factors))
            print(f"value {money(v)} {bk.cfg['reporting_currency']} (exact {v.numerator} / {v.denominator})")
            return 0
        if "--json" in flags:
            r = bk.sequential(order)
            dv = bk.dividends()
            out = {"opening": str(r["opening"]), "closing": str(r["closing"]), "order": r["order"],
                   "steps": {s["factor"]: str(s["delta"]) for s in r["steps"]}, "residual": str(r["residual"]),
                   "oat": {k: str(v) for k, v in bk.one_at_a_time()["effects"].items()},
                   "classes": {k: str(v) for k, v in bk.positions_by_class(res).items()},
                   "dividends": {"+".join(k): str(v) for k, v in dv["dividends"].items()},
                   "shapley": {k: str(v) for k, v in bk.shapley().items()}}
            print(json.dumps(out, indent=1, sort_keys=True))
            return 0
        if "--verify" in flags:
            r = bk.sequential(order)
            cl = bk.positions_by_class(res)
            checks = [("steps telescope to closing - opening at raw precision", r["residual"] == 0),
                      ("positions step equals the sum of its lineage classes", cl and sum(cl.values(), F(0)) == r["steps"][0]["delta"] if r["order"][0] == "POSITIONS" else True),
                      ("ledger columns add up to the steps", all(sum(c.values(), F(0)) == st["delta"] for c, st in zip((bk.ledger(order)["cols"][f] for f in r["order"]), r["steps"]))),
                      ("population balances tie to the Chapter 11 reconciliation", bk.tie(res) == (0, 0)),
                      ("curve and FX versions carry the dates of the positions", not bk.dates_consistent()),
                      ("opening and closing are recomputed from the states, not carried over", r["opening"] == bk.value(bk.opening) and r["closing"] == bk.value(bk.closing))]
            for name, ok in checks:
                print(f"  {'PASS' if ok else 'FAIL'}  {name}")
            for msg in bk.dates_consistent():
                print("        " + msg)
            return 0 if all(ok for _, ok in checks) else 2
        if "--rounded-state" in flags:
            pl = int(flags[flags.index("--rounded-state") + 1])
            rr = rounded_state_bridge(bk, pl, order)
            print(f"Bridge whose intermediate values are rounded to {pl} decimals before each next step:")
            for f_, d in rr["steps"]:
                print(f"  {f_:<34}{('+' if d > 0 else '') + money(d, pl):>15}")
            print(f"  raw residual {float(rr['residual']):.6f} (exact zero is required)")
            return 0 if rr["residual"] == 0 else 2
        if "--csv" in flags:
            lg = bk.ledger(order)
            print("key," + ",".join(lg["order"]) + ",total")
            for k in lg["keys"]:
                row = [lg["cols"][f].get(k, F(0)) for f in lg["order"]]
                print(k + "," + ",".join(money(x, 2).replace(",", "") for x in row) + "," + money(sum(row, F(0)), 2).replace(",", ""))
            return 0
        if "--classes" in flags:
            cl = bk.positions_by_class(res)
            print("Positions step split by lineage class (other four factors frozen at the opening):")
            for k in ("INCEPTION", "RUNOFF", "REMOVED", "SUCCESSION", "CONTINUING"):
                print(_line(k, cl.get(k, F(0))))
            tot = sum(cl.values(), F(0))
            print(_line("positions step", tot))
            return 0
        if "--ledger" in flags:
            lg = bk.ledger(order)
            print("Driver ledger (change in value, XTR, by position key and step; order " + ",".join(lg["order"]) + ")")
            print(f"  {'key':<9}" + "".join(f"{f[:11]:>14}" for f in lg["order"]) + f"{'row total':>14}")
            tots = {f: F(0) for f in lg["order"]}
            for k in lg["keys"]:
                row = [lg["cols"][f].get(k, F(0)) for f in lg["order"]]
                for f, x in zip(lg["order"], row):
                    tots[f] += x
                print(f"  {k:<9}" + "".join(f"{money(x):>14}" for x in row) + f"{money(sum(row, F(0))):>14}")
            print(f"  {'step total':<9}" + "".join(f"{money(tots[f]):>14}" for f in lg["order"]) + f"{money(sum(tots.values(), F(0))):>14}")
            return 0
        if "--interactions" in flags:
            dv = bk.dividends()
            print("Codes: POS positions, CRV curves, FX fx, ASM assumptions, MTH method")
            print(f"Dividends over the 32 states (exact; base value {money(dv['base'])}):")
            for names, d in sorted(dv["dividends"].items(), key=lambda kv: (len(kv[0]), kv[0])):
                if len(names) <= 2 or abs(d) >= F(1, 100):
                    print(f"  {'+'.join(CODE[n] for n in names):<34}{signed(d)}")
            tot = sum(dv["dividends"].values(), F(0))
            print(f"  sum of all dividends {money(tot)} = closing - opening {money(bk.value(bk.closing) - bk.value(bk.opening))}")
            return 0
        if "--oat" in flags:
            o = bk.one_at_a_time()
            s = bk.sequential(order)
            print("One at a time (each factor moved alone from the opening) against the sequential bridge:")
            print(f"  {'factor':<14}{'one at a time':>16}{'sequential':>16}{'difference':>14}")
            by = {x["factor"]: x["delta"] for x in s["steps"]}
            for f in bk.factors:
                print(f"  {f:<14}{money(o['effects'][f]):>16}{money(by[f]):>16}{money(by[f] - o['effects'][f]):>14}")
            print(f"  one-at-a-time residual (closing - opening - sum) {money(o['residual'])}; sequential residual {money(s['residual'])}")
            return 0 if s["residual"] == 0 else 2
        if "--rounded" in flags:
            r = bk.sequential(order)
            pl = int(flags[flags.index("--places") + 1]) if "--places" in flags else 2
            disp = [money_r(s["delta"], pl) for s in r["steps"]]
            tot_disp = sum(disp, F(0))
            d_close = money_r(r["closing"], pl) - money_r(r["opening"], pl)
            print(f"Displayed steps (each rounded to {pl} decimals) against the displayed closing minus opening:")
            for s, d in zip(r["steps"], disp):
                print(f"  {s['factor']:<34}{('+' if d > 0 else '') + money(d, pl):>15}")
            print(f"  {'sum of displayed steps':<34}{money(tot_disp, pl):>15}")
            print(f"  {'displayed closing - opening':<34}{money(d_close, pl):>15}")
            print(f"  {'rounding difference shown':<34}{money(d_close - tot_disp, pl):>15}")
            print(f"  raw residual (unrounded): {r['residual']}")
            lg = bk.ledger(order)
            print("Ledger grain: every cell rounded, then each column added up, against the rounded column total:")
            grand = F(0)
            for f in lg["order"]:
                cells = sum((money_r(x, pl) for x in lg["cols"][f].values()), F(0))
                tot = money_r(sum(lg["cols"][f].values(), F(0)), pl)
                grand += cells - tot
                print(f"  {f:<14} cells {money(cells, pl):>14} column total {money(tot, pl):>14} difference {money(cells - tot, pl):>7}")
            print(f"  largest single-column gap {money(max((abs(sum((money_r(x, pl) for x in lg['cols'][f].values()), F(0)) - money_r(sum(lg['cols'][f].values(), F(0)), pl)) for f in lg['order']), default=F(0)), pl)}; net of columns {money(grand, pl)}")
            return 0
        if "--telescope" in flags:
            n, worst = bk.all_orders_close()
            print(f"{n} sequential orders of the five factors; largest absolute raw residual: {worst}")
            return 0 if worst == 0 else 2
        if "--shapley" in flags:
            sh = bk.shapley()
            print("Average of the 120 sequential orders (preview; Chapter 14 develops it):")
            for f in bk.factors:
                print(_line(f, sh[f]))
            print(_line("sum", sum(sh.values(), F(0))))
            return 0
        if "--display" in flags and "--pure" in flags:
            o = bk.one_at_a_time()["effects"]
            cl = bk.positions_by_class(res)
            dv = bk.dividends()["dividends"]
            inter = sum((d for k, d in dv.items() if len(k) > 1), F(0))
            cat = {"additions": cl.get("INCEPTION", F(0)), "runoff": cl.get("RUNOFF", F(0)), "removals": cl.get("REMOVED", F(0)),
                   "mapping": cl.get("SUCCESSION", F(0)), "continuing balances": cl.get("CONTINUING", F(0)),
                   "market (pure)": o["CURVES"] + o["FX"], "assumptions (pure)": o["ASSUMPTIONS"], "method (pure)": o["METHOD"],
                   "interactions, all orders": inter}
            print("Display categories from the one-at-a-time effects, with every interaction on its own line:")
            for k, v in cat.items():
                print(_line(k, v))
            tot = sum(cat.values(), F(0))
            print(_line("sum of categories", tot))
            print(_line("closing - opening", bk.value(bk.closing) - bk.value(bk.opening)))
            print(f"  raw difference {tot - (bk.value(bk.closing) - bk.value(bk.opening))}")
            return 0 if tot == bk.value(bk.closing) - bk.value(bk.opening) else 2
        if "--display" in flags:
            cat, r = bk.display_categories(order)
            print(f"Display categories from the exact lines (order {','.join(r['order'])}):")
            tot = F(0)
            for k, v in cat.items():
                print(_line(k, v))
                tot += v
            print(_line("sum of categories", tot))
            print(_line("closing - opening", r["closing"] - r["opening"]))
            return 0 if cat["residual"] == 0 else 2
        r = bk.sequential(order)
        print(f"Bridge {bk.cfg['pair'][0]} -> {bk.cfg['pair'][1]}, {bk.cfg['local_currency']} asset book valued in {bk.cfg['reporting_currency']}; order {','.join(r['order'])}")
        print(_line("opening value", r["opening"]))
        for s in r["steps"]:
            print(_line(f"{s['factor']}: {s['from']} -> {s['to']}", s["delta"], 52))
        print(_line("sum of steps", r["sum"]))
        print(_line("closing value", r["closing"]))
        print(_line("closing - opening - steps (raw)", r["residual"]))
        print(f"  raw residual exactly zero: {r['residual'] == 0}")
        return 0 if r["residual"] == 0 else 2
    except (BridgeError, ln.LineageError, KeyError, FileNotFoundError, ValueError) as e:
        print(f"REJECTED: {e}")
        return 2
