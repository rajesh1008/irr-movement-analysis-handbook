#!/usr/bin/env python3
"""Derive the Chapter 13 oracle independently of src/irr_walk/counterfactual.py.

The oracle re-values the two observed runs and the counterfactual reruns directly from the files (reusing only the
Chapter 12 oracle's valuation routine, itself independent of the engine), builds the compatible bridge by hand, and
re-computes the CURVES and FX slot hashes from the raw CSV text without calling the engine's hashing code.
Usage: python3 tools/derive_ch13_oracle.py [--check]
"""
import csv
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import derive_ch12_oracle as o12  # noqa: E402

D13 = ROOT / "data" / "ch13"
Q = list(csv.DictReader(open(D13 / "curve_quotes.csv")))
OPEN, CLOSE = o12.CFG["opening"], o12.CFG["closing"]
FACT = o12.FACTORS


def zeros(curve, schema_cap):
    rows = {r["tenor"]: r for r in Q if r["curve_id"] == curve}
    z = {}
    for y, t in {1: "12M", 2: "2Y", 3: "3Y", 5: "5Y"}.items():
        r = rows[t]
        b = F(r["basis_bp"]) / 10000 if (r["basis_bp"] and schema_cap >= 2) else F(0)
        z[y] = F(r["quote"]) / 100 + b
    z[4] = (z[3] + z[5]) / 2
    return z


def val(st, cap):
    curve = zeros(st["CURVES"], cap)
    return o12.FX[st["FX"]] * sum(o12.value_key(k, b, curve, st["ASSUMPTIONS"], st["METHOD"]) for k, b in o12.BAL[st["POSITIONS"]].items())


def canon(rows):
    out = []
    for r in rows:
        cells = []
        for c in r:
            try:
                f = F(c)
                cells.append(str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}")
            except (ValueError, ZeroDivisionError):
                cells.append(c)
        out.append("|".join(cells))
    return "\n".join(sorted(out)) + "\n"


def h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def derive():
    cur = dict(OPEN)
    v0 = val(cur, 1)       # the opening run was valued by reader 1
    prev = v0
    lines = {}
    for f in FACT:
        cur[f] = CLOSE[f] + "#S1" if f == "CURVES" else CLOSE[f]
        cur2 = dict(cur, CURVES=cur["CURVES"].split("#")[0])
        v = val(cur2, 1)     # reader 1 (or the projection): basis never seen
        lines[f] = v - prev
        prev = v
    full = val(CLOSE, 2)
    lines["UNIDENTIFIED-001"] = full - prev
    swap_closing_to_open_curve = val(dict(CLOSE, CURVES=OPEN["CURVES"]), 2)
    swap_open_to_new_curve_projected = val(dict(OPEN, CURVES=CLOSE["CURVES"]), 1)
    cq = [[r["curve_id"], r["tenor"], r["quote"], r["schema"], r["basis_bp"]] for r in Q if r["curve_id"] == CLOSE["CURVES"]]
    fx = [r for r in csv.DictReader(open(o12.D12 / "fx.csv")) if r["rate_id"] == CLOSE["FX"]]
    return {"opening": str(v0), "closing_full": str(full), "lines": {k: str(v) for k, v in lines.items()},
            "residual": str((full - v0) - sum(lines.values(), F(0))),
            "swap_closing_to_open_curve": str(swap_closing_to_open_curve),
            "swap_open_to_new_curve_projected": str(swap_open_to_new_curve_projected),
            "curves_slot_sha": h(canon(cq)),
            "fx_slot_sha": h(canon([[r["rate_id"], r["rate"], r["as_of"]] for r in fx]))}


def main():
    o = derive()
    if "--check" not in sys.argv:
        (D13 / "oracle.json").write_text(json.dumps(o, indent=1, sort_keys=True))
        print("wrote data/ch13/oracle.json")
        return 0
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import counterfactual as cf
    ok = json.loads((D13 / "oracle.json").read_text()) == o
    cb = cf.CfBook(D13)
    r = cf.compatible_bridge(cb)
    ok &= str(r["opening"]) == o["opening"] and str(r["closing"]) == o["closing_full"] and r["residual"] == 0
    ok &= {k.split(" ")[0]: str(v) for k, v in r["lines"]} == o["lines"]
    ok &= str(cb.value(dict(cb.closing, CURVES=cb.opening["CURVES"]))) == o["swap_closing_to_open_curve"]
    ok &= str(cb.value(dict(cb.opening, CURVES=cb.closing["CURVES"] + "#S1"))) == o["swap_open_to_new_curve_projected"]
    m = cb.manifest("C", "x", cb.closing)
    ok &= m["slots"]["CURVES"]["sha256"] == o["curves_slot_sha"] and m["slots"]["FX"]["sha256"] == o["fx_slot_sha"]
    print("opening {:,.2f}; closing {:,.2f}; ".format(float(F(o["opening"])), float(F(o["closing_full"]))) +
          ", ".join(f"{k} {float(F(v)):,.2f}" for k, v in o["lines"].items()))
    print("CH13 ORACLE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
