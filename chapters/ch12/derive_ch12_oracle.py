#!/usr/bin/env python3
"""Derive the Chapter 12 oracle independently of src/irr_walk/bridge.py.

The oracle never substitutes factors one after another. It values all 32 corner states of the five-factor cube with
its own valuation routine (a survival vector and a vector of discount factors, instead of a running balance), takes
Moebius inversion of the 32 values to get the exact interaction dividends, and builds the sequential-bridge steps from
the dividends: the step of a factor is the sum of the dividends of the subsets that contain it and lie within the factors
updated so far. Balances come from data/ch12/balances.csv, not from the lineage code. The engine must agree exactly.
Usage: python3 tools/derive_ch12_oracle.py [--check]
"""
import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D12 = ROOT / "data" / "ch12"
CFG = json.loads((D12 / "states.json").read_text())
FACTORS = CFG["factors"]
TERMS = {r["key"]: r for r in csv.DictReader(open(D12 / "terms.csv"))}
FX = {r["rate_id"]: F(r["rate"]) for r in csv.DictReader(open(D12 / "fx.csv"))}
CPR = {(int(r["version"]), r["cls"]): F(r["cpr"]) for r in csv.DictReader(open(D12 / "assumptions.csv"))}
METH = [(int(r["version"]), r["cls"], F(int(r["accrual_num"]), int(r["accrual_den"]))) for r in csv.DictReader(open(D12 / "methods.csv"))]
QUOTES = list(csv.DictReader(open(ROOT / "data" / "ch07" / "curve_quotes.csv")))
BAL = {}
for r in csv.DictReader(open(D12 / "balances.csv")):
    BAL.setdefault(r["date"], {})[r["key"]] = F(r["balance"])


def zeros(curve):
    q = {r["tenor"]: F(r["quote"]) / 100 for r in QUOTES if r["curve_id"] == curve}
    z = {1: q["12M"], 2: q["2Y"], 3: q["3Y"], 5: q["5Y"]}
    z[4] = (z[3] + z[5]) / 2
    return z


def accrual(version, cls):
    best = None
    for v, c, a in METH:
        if v == version and c == cls:
            best = a
    if best is None:
        for v, c, a in METH:
            if v == 1 and c == "*":
                best = a
    return best


def cpr(version, cls):
    return CPR.get((version, cls), CPR[(1, cls)])


def value_key(key, bal, curve, assump, method):
    t = TERMS[key]
    n = int(t["years"])
    p, a, c = cpr(assump, t["cls"]), accrual(method, t["cls"]), F(t["coupon"])
    surv = [(1 - p) ** (k - 1) for k in range(1, n + 1)]      # share of the original balance alive at the start of year k
    df = [(1 + curve[k]) ** (-k) for k in range(1, n + 1)]
    total = F(0)
    for i in range(n):
        interest = bal * surv[i] * c * a
        principal = bal * surv[i] * p if i < n - 1 else bal * surv[i]
        total += (interest + principal) * df[i]
    return total


def corner_value(mask):
    st = {f: (CFG["closing"][f] if mask >> i & 1 else CFG["opening"][f]) for i, f in enumerate(FACTORS)}
    curve = zeros(st["CURVES"])
    return FX[st["FX"]] * sum(value_key(k, b, curve, st["ASSUMPTIONS"], st["METHOD"]) for k, b in BAL[st["POSITIONS"]].items())


def derive():
    n = len(FACTORS)
    vals = [corner_value(m) for m in range(1 << n)]
    div = {}
    for m in range(1, 1 << n):
        d = F(0)
        s = m
        while True:
            d += (-1) ** (bin(m).count("1") - bin(s).count("1")) * vals[s]
            if s == 0:
                break
            s = (s - 1) & m
        div[m] = d
    order = FACTORS
    steps, done = {}, 0
    for i, f in enumerate(order):
        done |= 1 << FACTORS.index(f)
        bit = 1 << FACTORS.index(f)
        steps[f] = sum((d for m, d in div.items() if m & bit and m & ~done == 0), F(0))
    oat = {f: div[1 << i] for i, f in enumerate(FACTORS)}
    shap = {f: F(0) for f in FACTORS}
    for m, d in div.items():
        k = bin(m).count("1")
        for i, f in enumerate(FACTORS):
            if m >> i & 1:
                shap[f] += d / k
    names = lambda m: "+".join(f for i, f in enumerate(FACTORS) if m >> i & 1)
    return {"opening": str(vals[0]), "closing": str(vals[-1]), "steps": {k: str(v) for k, v in steps.items()},
            "residual": str((vals[-1] - vals[0]) - sum(steps.values(), F(0))),
            "oat": {k: str(v) for k, v in oat.items()}, "dividends": {names(m): str(d) for m, d in div.items()},
            "shapley": {k: str(v) for k, v in shap.items()}}


def main():
    o = derive()
    if "--check" not in sys.argv:
        (D12 / "oracle.json").write_text(json.dumps(o, indent=1, sort_keys=True))
        print("wrote data/ch12/oracle.json")
        print(json.dumps({k: o[k] for k in ("opening", "closing", "steps", "residual")}, indent=1))
        return 0
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import bridge as br
    from irr_walk import lineage as ln
    ok = True
    saved = json.loads((D12 / "oracle.json").read_text())
    ok &= saved == o
    bk = br.Book(D12)
    r = bk.sequential()
    ok &= str(r["opening"]) == o["opening"] and str(r["closing"]) == o["closing"] and str(r["residual"]) == o["residual"] == "0"
    ok &= {s["factor"]: str(s["delta"]) for s in r["steps"]} == o["steps"]
    ok &= {k: str(v) for k, v in bk.one_at_a_time()["effects"].items()} == o["oat"]
    ok &= {"+".join(k): str(v) for k, v in bk.dividends()["dividends"].items()} == o["dividends"]
    ok &= {k: str(v) for k, v in bk.shapley().items()} == o["shapley"]
    # the balances file agrees with the Chapter 11 lineage snapshots
    lb = ln.Book(ROOT / "data" / "ch11")
    for d in CFG["pair"]:
        ok &= {x["key"]: F(str(x["balance"])) for x in ln.snapshot(lb, d) if x["side"] == "asset"} == BAL[d]
    # order independence: every one of the 120 sequential bridges closes with residual zero and the steps are dividends
    ok &= bk.all_orders_close()[1] == 0
    print(f"opening {float(F(o['opening'])):,.2f} closing {float(F(o['closing'])):,.2f}; steps " +
          ", ".join(f"{k} {float(F(v)):,.2f}" for k, v in o["steps"].items()))
    print("CH12 ORACLE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
