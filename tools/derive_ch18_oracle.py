#!/usr/bin/env python3
"""Derive the Chapter 18 oracle independently of src/irr_walk/rootcause.py.

Reads the fixture files directly, evaluates the deposit-book model with closed-form arithmetic on exact fractions, attributes
the movement with the subset-weight (Shapley) formula instead of enumerating orders, hashes the slots with its own canonical
text, and recomputes the conference interaction and the rank correlations with a sign function. The check also sweeps every
combination of the stored slot identifiers through the engine, so that a shared defect on the committed states cannot hide.
Usage: python3 tools/derive_ch18_oracle.py [--check]
"""
import csv
import hashlib
import itertools
import json
import sys
from fractions import Fraction as F
from math import factorial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch18"
POL, STATES, POS, CRV, BET = {}, {}, {}, {}, {}


def load(folder):
    global D
    D = Path(folder)
    POL.clear(); STATES.clear(); POS.clear(); CRV.clear(); BET.clear()
    POL.update(json.loads((D / "policy.json").read_text()))
    STATES.update(json.loads((D / "states.json").read_text()))
    for r in csv.DictReader(open(D / "positions.csv")):
        POS.setdefault(r["pos_id"], []).append(r)
    for r in csv.DictReader(open(D / "curves.csv")):
        CRV.setdefault(r["curve_id"], {})[r["tenor"]] = r["rate"]
    for r in csv.DictReader(open(D / "betas.csv")):
        BET.setdefault(r["beta_id"], {})[r["product"]] = r["beta"]


load(D)
SL = ["POSITIONS", "CURVES", "BETA", "CODE"]


def val(slots):
    s = F(POL["shock_pct"])
    tot = F(0)
    for r in POS[slots["POSITIONS"]]:
        p, b, d, days = r["product"], F(r["balance"]), F(r["rate_pct"]), int(r["days"])
        cap = F(CRV[slots["CURVES"]]["TD1Y"]) - F(POL["cap_margin"][p])
        room = cap - d
        pt = F(BET[slots["BETA"]][p]) * s
        inc = pt if pt < room else room
        inc = inc if inc > 0 else F(0)
        h = F(1)
        if p == "TERM":
            if slots["CODE"] == "R2.4":
                h = F(12 - days // 30, 12)
            else:
                h = F(365 - days, 365)
            h = max(F(0), min(F(1), h))
        tot += b * s / 100 - b * h * inc / 100
    return tot


def canon(rows):
    out = []
    for r in rows:
        cells = []
        for c in r:
            try:
                f = F(str(c).strip())
                cells.append(str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}")
            except (ValueError, ZeroDivisionError):
                cells.append(str(c).strip())
        out.append("|".join(cells))
    return "\n".join(sorted(out)) + "\n"


def sha(slot, ident):
    if slot == "POSITIONS":
        rows = [[r["cohort"], r["product"], r["balance"], r["rate_pct"], r["days"]] for r in POS[ident]]
    elif slot == "CURVES":
        rows = [[t, CRV[ident][t]] for t in sorted(CRV[ident], key=lambda t: ["TD3M", "TD1Y", "TD2Y"].index(t))]
    elif slot == "BETA":
        rows = [[p, str(F(v))] for p, v in BET[ident].items()]
    else:
        rows = [[ident, POL["releases"][ident]["term_rule"]]]
    return hashlib.sha256(canon(rows).encode()).hexdigest()


def shapley(base, target, slot):
    others = [s for s in SL if s != slot]
    tot = F(0)
    for k in range(len(others) + 1):
        for sub in itertools.combinations(others, k):
            a = dict(base)
            for s in sub:
                a[s] = target[s]
            b = dict(a)
            b[slot] = target[slot]
            w = F(factorial(k) * factorial(len(SL) - k - 1), factorial(len(SL)))
            tot += w * (val(b) - val(a))
    return tot


def sgn(x):
    return (x > 0) - (x < 0)


def tau(xs, ys):
    n = len(xs)
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    s = sum(sgn(xs[j] - xs[i]) * sgn(ys[j] - ys[i]) for i, j in pairs)
    return F(s, len(pairs))


def derive():
    out = {"values": {k: str(val(v)) for k, v in sorted(STATES.items())}}
    b, t = STATES["S-0129"], STATES["S-0201"]
    out["movement"] = str(val(t) - val(b))
    out["shapley"] = {s: str(shapley(b, t, s)) for s in SL}
    out["manifest_differs"] = [s for s in SL if sha(s, b[s]) != sha(s, t[s])]
    out["sha_prefix"] = {s: sha(s, b[s])[:16] for s in SL}
    alone = {}
    for s in SL:
        x = dict(b)
        x[s] = t[s]
        alone[s] = str(val(x) - val(b))
    out["alone"] = alone
    cb, ct = STATES["C-0831"], STATES["C-0930"]
    xb = dict(cb); xb["BETA"] = ct["BETA"]
    xm = dict(cb); xm["POSITIONS"] = ct["POSITIONS"]
    both = dict(xb); both["POSITIONS"] = ct["POSITIONS"]
    out["conference"] = {"total": str(val(ct) - val(cb)), "beta_alone": str(val(xb) - val(cb)), "mix_alone": str(val(xm) - val(cb)),
                         "interaction": str(val(both) - val(xb) - val(xm) + val(cb))}
    rows = list(csv.DictReader(open(D / "migration.csv")))
    mig = [F(r["migrated_in"]) for r in rows]
    sp = [F(r["notice_rate"]) - F(r["sight_rate"]) for r in rows]
    mk = [F(r["market_1y"]) for r in rows]
    dm = [F(0)] + [mk[i] - mk[i - 1] for i in range(1, len(rows))]
    out["tau"] = {"spread_lag1": str(tau(sp[:-1], mig[1:])), "market_change_lag1": str(tau(dm[:-1], mig[1:])),
                  "market_level_lag1": str(tau(mk[:-1], mig[1:])), "spread_same": str(tau(sp, mig))}
    out["null_rerun"] = str(val({**b, "CODE": t["CODE"]}) - val(b))
    runs = {r["run_id"]: r for r in csv.DictReader(open(D / "runs.csv"))}
    out["residuals"] = {k: str(F(r["recorded"]) - val(STATES[r["state"]])) for k, r in sorted(runs.items())}
    out["grid"] = {"|".join(c): str(val(dict(zip(SL, c)))) for c in itertools.product(sorted(POS), sorted(CRV), sorted(BET), sorted(POL["releases"]))}
    return out


def main():
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
        print("wrote data/ch18/oracle.json")
        return 0
    stored = json.loads((D / "oracle.json").read_text())
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import rootcause as rc
    c = rc.Case(D)
    eng = True
    n = 0
    for key, v in fresh["grid"].items():
        slots = dict(zip(SL, key.split("|")))
        same = str(c.value(slots)) == v
        eng &= same
        n += 1
    print(f"  grid of {n} slot combinations: engine equals oracle: {eng}")
    b, t = c.state("S-0129"), c.state("S-0201")
    at = c.attribution(b, t)
    for s in SL:
        same = str(at[s]["average"]) == fresh["shapley"][s]
        eng &= same
        print(f"  {s:<10} order-average {float(at[s]['average']):,.2f} equals subset-weight {float(F(fresh['shapley'][s])):,.2f}: {same}")
    ev = c.evaluate(b, t)
    same = ev["differs"] == fresh["manifest_differs"] and str(ev["movement"]) == fresh["movement"]
    eng &= same
    print(f"  manifest differs {ev['differs']} movement {float(ev['movement']):,.2f}: {same}")
    x = c.two_factor(c.state("C-0831"), c.state("C-0930"))
    same = str(x["interaction"]) == fresh["conference"]["interaction"]
    eng &= same
    print(f"  conference interaction {x['interaction']}: {same}")
    k = c.causality()
    same = str(k["tau_spread_lag1"][0]) == fresh["tau"]["spread_lag1"] and str(k["tau_market_change_lag1"][0]) == fresh["tau"]["market_change_lag1"] \
        and str(k["tau_market_level_lag1"][0]) == fresh["tau"]["market_level_lag1"]
    eng &= same
    print(f"  rank correlations: {same}")
    same = all(str(rc.run_report(c, r)["residual"]) == v for r, v in fresh["residuals"].items())
    eng &= same
    print(f"  recorded-run residuals: {same}")
    ok = ok and eng
    print(f"CH18 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
