#!/usr/bin/env python3
"""Derive the Chapter 4 oracle independently of src/irr_walk/walk_ledger.py.

Different route, same definitions: exact rationals (fractions.Fraction), its own JSON reading, and the bridge taken as
column sums of a per-line difference table rather than as differences of run totals. Derives: the opening bridge and its
-0.4, the lines that carry the residual, owner partitions, cohort split, the cancelling pair (cutoff ledger against the
opening ledger), the mutual reported-bridge errors and the restatement delta.
Usage: python3 tools/derive_ch04_oracle.py [--check]   (--check compares with data/ch04/oracle.json and with the engine)
"""
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D4 = ROOT / "data" / "ch04"


def s(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def read(name):
    raw = json.loads((D4 / name).read_text())
    vals = {ln["line_id"]: {k: F(v) for k, v in ln["values"].items()} for ln in raw["lines"]}
    return raw, vals


def table(raw, vals, close):
    chain = [raw["opening_state"]] + [d["to"] for d in raw["drivers"]]
    out = {}
    for lid, v in vals.items():
        row = {}
        for a, b, d in zip(chain, chain[1:], raw["drivers"]):
            row[d["driver_id"]] = v[b] - v[a]
        row["RESIDUAL"] = v[close] - v[chain[-1]]
        out[lid] = row
    return out


def col(tab, key):
    return sum((r[key] for r in tab.values()), F(0))


def derive():
    o = {}
    raw, vals = read("opening_ledger.json")
    for close in ("CLOSE", "CLOSE_ORIG"):
        t = table(raw, vals, close)
        o[f"opening_bridge_{close}"] = {k: s(col(t, k)) for k in ("POSITION", "CURVE", "RESIDUAL")}
    t = table(raw, vals, "CLOSE")
    o["residual_lines"] = {lid: s(r["RESIDUAL"]) for lid, r in t.items() if r["RESIDUAL"] != 0}
    own = {}
    owners = {ln["line_id"]: ln["owner"] for ln in raw["lines"]}
    for lid, r in t.items():
        own[owners[lid]] = own.get(owners[lid], F(0)) + r["POSITION"]
    o["position_by_owner"] = {k: s(v) for k, v in sorted(own.items())}
    coh = {}
    for ln in raw["lines"]:
        coh[ln["cohort"]] = coh.get(ln["cohort"], F(0)) + t[ln["line_id"]]["POSITION"]
    o["position_by_cohort"] = {k: s(v) for k, v in sorted(coh.items())}
    o["restatement_delta"] = s(sum((v["CLOSE"] - v["CLOSE_ORIG"] for v in vals.values()), F(0)))
    craw, cvals = read("cancelling_ledger.json")
    ct = table(craw, cvals, "CLOSE_ORIG")
    rt = table(raw, vals, "CLOSE_ORIG")
    o["cancelling_errors"] = {k: s(col(ct, k) - col(rt, k)) for k in ("POSITION", "CURVE")}
    o["cancelling_residual"] = s(col(ct, "RESIDUAL"))
    mraw, mvals = read("mutual_ledger.json")
    mt = table(mraw, mvals, "CLOSE")
    o["mutual_errors"] = {d["driver_id"]: s(F(mraw["reported_bridge"][d["driver_id"]]) - col(mt, d["driver_id"])) for d in mraw["drivers"]}
    xraw, xvals = read("cross_border_ledger.json")
    xt = table(xraw, xvals, "CLOSE")
    xown = {}
    xo = {ln["line_id"]: ln["owner"] for ln in xraw["lines"]}
    for lid, r in xt.items():
        xown[xo[lid]] = xown.get(xo[lid], F(0)) + r["POSITION"]
    o["cross_border_position_by_owner"] = {k: s(v) for k, v in sorted(xown.items())}
    o["cross_border_curve_net"] = s(col(xt, "CURVE"))
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from fractions import Fraction
    from irr_walk import walk_ledger as wl
    led = wl.load_ledger(D4 / "opening_ledger.json")
    b = wl.bridge(led)
    ok = Fraction(str(b["residual"])) == Fraction(o["opening_bridge_CLOSE"]["RESIDUAL"])
    c = wl.compare_drivers(wl.load_ledger(D4 / "cancelling_ledger.json"), led)
    ok &= all(Fraction(str(e)) == Fraction(o["cancelling_errors"][d]) for d, _, _, e in c["drivers"])
    m = wl.reported_check(wl.load_ledger(D4 / "mutual_ledger.json"))
    ok &= all(Fraction(str(e)) == Fraction(o["mutual_errors"][d]) for d, _, _, e in m["drivers"])
    return bool(ok)


def main():
    o = derive()
    path = D4 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        ok = stored == json.loads(json.dumps(o)) and engine_agrees(o)
        print("CH04 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; engine agrees)" if ok else "FAIL")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=2) + "\n")
    print(json.dumps(o, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
