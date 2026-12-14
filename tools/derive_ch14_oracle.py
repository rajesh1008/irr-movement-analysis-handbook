#!/usr/bin/env python3
"""Derive the Chapter 14 oracle independently of src/irr_walk/interactions.py.

The oracle never imports the engine. It reads data/ch14/games.json, evaluates the kernels with its own small functions,
walks every permutation by hand, applies the Shapley weights from first principles, re-implements the seeded sampler, and
for the five-factor book it reuses the Chapter 12 oracle's own valuation routine (itself independent of bridge.py).
Usage: python3 tools/derive_ch14_oracle.py [--check]
"""
import itertools
import json
import math
import sys
from decimal import Decimal as D, getcontext
from fractions import Fraction as F
from pathlib import Path

getcontext().prec = 40
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
D14 = ROOT / "data" / "ch14"
CFG = json.loads((D14 / "games.json").read_text())


def kern(spec, s):
    k, p = spec["kernel"], spec.get("params", {})
    if k == "product":
        r = F(1)
        for v in s.values():
            r *= v
        return r
    if k == "product_except":
        r = F(1)
        for f, v in s.items():
            if f not in p["ignore"]:
                r *= v
        return r
    if k == "floored_product":
        r = F(1)
        for f, v in s.items():
            r *= max(v, F(p["floor"])) if f == p["rate"] else v
        return r
    if k == "hedged_equity":
        return s[p["x"]] * s[p["y"]] + F(p["y0"]) * (F(p["x0"]) - s[p["x"]])
    raise ValueError(k)


def val(spec, moved, old, new):
    return kern(spec, {f: (F(new[f]) if f in moved else F(old[f])) for f in spec["factors"]})


def lcg_orders(factors, m, seed):
    x = seed % 2 ** 31
    out = []
    for _ in range(m):
        p = list(factors)
        for i in range(len(p) - 1, 0, -1):
            x = (1103515245 * x + 12345) % 2 ** 31
            j = (x >> 16) % (i + 1)
            p[i], p[j] = p[j], p[i]
        out.append(p)
    return out


def derive_game(gid, spec):
    fs = spec["factors"]
    old, new = spec["old"], spec["new"]
    v0, v1 = val(spec, set(), old, new), val(spec, set(fs), old, new)
    n = len(fs)
    # every permutation, walked by hand
    sums = {f: F(0) for f in fs}
    lo = {f: None for f in fs}
    hi = {f: None for f in fs}
    for perm in itertools.permutations(fs):
        moved = set()
        for f in perm:
            before = val(spec, moved, old, new)
            moved.add(f)
            m = val(spec, moved, old, new) - before
            sums[f] += m
            lo[f] = m if lo[f] is None else min(lo[f], m)
            hi[f] = m if hi[f] is None else max(hi[f], m)
    shap = {f: sums[f] / math.factorial(n) for f in fs}
    # the weights of the subset form, from first principles
    sub = {}
    for f in fs:
        t = F(0)
        rest = [x for x in fs if x != f]
        for mask in range(1 << len(rest)):
            S = {rest[i] for i in range(len(rest)) if mask >> i & 1}
            w = F(math.factorial(len(S)) * math.factorial(n - len(S) - 1), math.factorial(n))
            t += w * (val(spec, S | {f}, old, new) - val(spec, S, old, new))
        sub[f] = t
    oat = {f: val(spec, {f}, old, new) - v0 for f in fs}
    return {"opening": str(v0), "closing": str(v1), "shapley": {f: str(x) for f, x in shap.items()},
            "subset_shapley_equals": all(sub[f] == shap[f] for f in fs), "oat": {f: str(x) for f, x in oat.items()},
            "oat_unexplained": str((v1 - v0) - sum(oat.values(), F(0))),
            "min": {f: str(x) for f, x in lo.items()}, "max": {f: str(x) for f, x in hi.items()}}


def sample(spec, m, seed):
    fs = spec["factors"]
    old, new = spec["old"], spec["new"]
    ords = lcg_orders(fs, m, seed)
    rows = []
    for perm in ords:
        moved, mv = set(), {}
        for f in perm:
            b = val(spec, moved, old, new)
            moved.add(f)
            mv[f] = val(spec, moved, old, new) - b
        rows.append(mv)
    out = {}
    for f in fs:
        xs = [r[f] for r in rows]
        mean = sum(xs, F(0)) / m
        var = sum(((x - mean) ** 2 for x in xs), F(0)) / (m - 1)
        out[f] = [str(mean), "%.10f" % (D(var.numerator) / D(var.denominator) / m).sqrt()]
    return out


def derive():
    out = {"games": {g: derive_game(g, s) for g, s in CFG["games"].items()}}
    out["sample"] = {"interest3_12_seed7": sample(CFG["games"]["interest3"], 12, 7),
                     "interest3_30_seed2026": sample(CFG["games"]["interest3"], 30, 2026)}
    # n-factor scaling game: exact order average by the subset weights, and the growth of work
    sc = {}
    for n in (2, 3, 4, 5, 6):
        spec = {"kernel": "product", "factors": [f"f{i}" for i in range(1, n + 1)],
                "old": {f"f{i}": "1" for i in range(1, n + 1)}, "new": {f"f{i}": str(F(10 + i, 10)) for i in range(1, n + 1)}}
        sc[str(n)] = derive_game(f"scaling{n}", spec)["shapley"]["f1"]
    out["scaling_f1"] = sc
    # two sub-intervals against one interval for the three-factor case
    spec = CFG["games"]["interest3"]
    fs = spec["factors"]
    mid = spec["mid"]

    def avg(old, new):
        s = dict(spec, old=old, new=new)
        return {f: F(x) for f, x in derive_game("x", s)["shapley"].items()}
    a, b, w = avg(spec["old"], mid), avg(mid, spec["new"]), avg(spec["old"], spec["new"])
    out["chain_difference"] = {f: str(a[f] + b[f] - w[f]) for f in fs}
    return out


def main():
    o = derive()
    if "--check" not in sys.argv:
        (D14 / "oracle.json").write_text(json.dumps(o, indent=1, sort_keys=True))
        print("wrote data/ch14/oracle.json")
        return 0
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import bridge as br
    from irr_walk import interactions as ix
    ok = json.loads((D14 / "oracle.json").read_text()) == o
    for gid in CFG["games"]:
        g = ix.load(D14, gid)
        sv = ix.average_orders(g)
        e = o["games"][gid]
        ok &= {f: str(x) for f, x in sv.items()} == e["shapley"] and e["subset_shapley_equals"]
        ok &= {f: str(x) for f, x in ix.oat(g).items()} == e["oat"]
        ok &= str(g.opening) == e["opening"] and str(g.closing) == e["closing"]
        ok &= ix.acceptance(g)["every_order_closes"] and ix.acceptance(g)["average_closes"]
    g = ix.load(D14, "interest3")
    for key, (m, seed) in {"interest3_12_seed7": (12, 7), "interest3_30_seed2026": (30, 2026)}.items():
        est, _ = ix.sampled(g, m, seed)
        for f, (mean, se) in o["sample"][key].items():
            ok &= str(est[f]["mean"]) == mean and abs(float(est[f]["se"]) - float(se)) < 1e-9
    for n, val_ in o["scaling_f1"].items():
        ok &= str(ix.average_orders(ix.scaling_game(int(n)))["f1"]) == val_ if int(n) <= 6 else str(ix.shapley_subsets(ix.scaling_game(int(n)))["f1"]) == val_
    ch = ix.chain(g, CFG["games"]["interest3"]["mid"])
    ok &= {f: str(ch["chained"][f] - ch["single"][f]) for f in g.factors} == o["chain_difference"]
    bk = br.Book(ROOT / "data" / "ch12")
    bg = ix.book_game(bk)
    sv = ix.average_orders(bg)
    ok &= all(sv[f] == bk.shapley()[f] for f in bk.factors)
    import derive_ch12_oracle as o12
    o12o = json.loads((ROOT / "data" / "ch12" / "oracle.json").read_text())
    ok &= {f: str(sv[f]) for f in bk.factors} == o12o["shapley"]
    print("interest3 order average:", ", ".join(f"{f} {float(F(x)):.4f}" for f, x in o["games"]["interest3"]["shapley"].items()),
          "| book order average:", ", ".join(f"{f} {float(sv[f]):,.2f}" for f in bk.factors))
    print("CH14 ORACLE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
