#!/usr/bin/env python3
"""Independent derivation of the Part 3 examination figures (Rajesh Ranjan Mahapatra).

Shares no code with irr_walk. The order averages come from the closed subset formula (weights s!(n-s-1)!/n!), the
first-order effects from the analytic slope at the opening state, and the aggregation case from a plain table.
"""
import itertools
import sys
from fractions import Fraction as F
from math import factorial

OLD = {"balance": F(200000), "rate": F("0.030"), "fx": F(1)}
NEW = {"balance": F(240000), "rate": F("0.036"), "fx": F("0.90")}
FACT = list(OLD)


def value(s, floor=None):
    r = s["rate"] if floor is None else max(s["rate"], floor)
    return s["balance"] * r * s["fx"]


def shapley(floor):
    n = len(FACT)
    out = {}
    for f in FACT:
        others = [x for x in FACT if x != f]
        tot = F(0)
        for k in range(len(others) + 1):
            for sub in itertools.combinations(others, k):
                w = F(factorial(k) * factorial(n - k - 1), factorial(n))
                a = {x: (NEW[x] if x in sub else OLD[x]) for x in FACT}
                b = dict(a)
                b[f] = NEW[f]
                tot += w * (value(b, floor) - value(a, floor))
        out[f] = tot
    return out


def first_order(floor, side):
    """Analytic slope at the opening state; at the floor the side of the step decides the rate's slope."""
    b, r, x = OLD["balance"], OLD["rate"], OLD["fx"]
    eff_r = r if floor is None else max(r, floor)
    d = {k: NEW[k] - OLD[k] for k in FACT}
    if floor is None or r > floor:
        slope_r = b * x
    elif r < floor:
        slope_r = F(0)
    else:
        slope_r = b * x if side > 0 else F(0)
    return {"balance": eff_r * x * d["balance"], "rate": slope_r * d["rate"], "fx": b * eff_r * d["fx"]}


def aggregation():
    t = {"P": [9000, -4000, 2000], "Q": [-6000, 7000, 1000], "R": [-3000, 1000, -8000]}
    grp = [sum(t[e][i] for e in t) for i in range(3)]
    worst = {e: min(v) for e, v in t.items()}
    cases = [(i, e) for i in range(3) for e in t if abs(t[e][i]) >= 6000]
    pairs = [(i, a, b) for i in range(3) for a, b in itertools.combinations(t, 2)
             if t[a][i] * t[b][i] < 0 and abs(t[a][i]) >= 6000 and abs(t[b][i]) >= 6000 and abs(t[a][i] + t[b][i]) < 6000]
    return grp, worst, sum(worst.values()), min(grp), cases, pairs


def main():
    ok = True
    base = shapley(None)
    flo = shapley(F("0.032"))
    exp_base = {"balance": F(1252), "rate": F(1252), "fx": F(-728)}
    exp_flo = {"balance": F(3872, 3), "rate": F(2504, 3), "fx": F(-2248, 3)}
    ok &= base == exp_base and flo == exp_flo
    ok &= sum(base.values()) == F(1776) and sum(flo.values()) == F(1376)
    fo_b = first_order(None, 1)
    fo_f = first_order(F("0.032"), 1)
    ok &= sum(fo_b.values()) == 1800 and sum(fo_f.values()) == 640 and fo_f["rate"] == 0
    OLD["rate"] = F("0.032")
    fo_on_up = first_order(F("0.032"), 1)
    fo_on_dn = first_order(F("0.032"), -1)
    ok &= fo_on_up["rate"] == 800 and fo_on_dn["rate"] == 0
    grp, worst, sw, gw, cases, pairs = aggregation()
    ok &= grp == [0, 4000, -5000] and sw == -18000 and gw == -5000 and len(cases) == 4 and len(pairs) == 1
    print(f"base order averages {', '.join(f'{k} {v}' for k, v in base.items())}; floored {', '.join(f'{k} {v}' for k, v in flo.items())}")
    print(f"first-order base {sum(fo_b.values())}, floored {sum(fo_f.values())}, on-floor up {fo_on_up['rate']} down {fo_on_dn['rate']}")
    print(f"aggregation: group {grp}, sum of worsts {sw}, group worst {gw}, cases {len(cases)}, pairs {pairs}")
    print("PART3 EXAM ORACLE CHECK: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main() if "--check" in sys.argv else main())
