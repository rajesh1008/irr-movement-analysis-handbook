#!/usr/bin/env python3
"""Derive the Chapter 16 oracle independently of src/irr_walk/baselines.py.

Reads the raw CSV files with the csv module, selects prior comparable closes with its own loop, takes medians with the
standard library's statistics.median on exact Fractions, and re-derives the scores of the labelled incidents, the two
acceptance items, the zero-dispersion case, the new product and the calibration table. With --check it compares a fresh
derivation with data/ch16/oracle.json and then asks the engine for the same figures.
Usage: python3 tools/derive_ch16_oracle.py [--check]
"""
import csv
import json
import statistics
import sys
from datetime import date
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch16"
POL = json.loads((D / "policy.json").read_text())
H = [(date.fromisoformat(r["business_date"]), r["segment"], F(r["movement"]), r["month_end"] == "Y")
     for r in csv.DictReader(open(D / "history.csv"))]
SEG = {r["segment"]: r for r in csv.DictReader(open(D / "segments.csv"))}
BRK = {}
for r in csv.DictReader(open(D / "breaks.csv")):
    BRK.setdefault(r["segment"], []).append(date.fromisoformat(r["break_date"]))
INC = {(date.fromisoformat(r["business_date"]), r["segment"]): r["id"] for r in csv.DictReader(open(D / "incidents.csv"))}
K = F(POL["mad_scale"])


def z_of(seg, day, floors=True):
    x = me = None
    for dd, s, v, m in H:
        if s == seg and dd == day:
            x, me = v, m
    seasonal = SEG[seg]["seasonal"] == "month_end"
    brk = max([b for b in BRK.get(seg, []) if b <= day], default=None)
    prior = [v for dd, s, v, m in sorted(H) if s == seg and dd < day and (not seasonal or m == me)
             and (brk is None or dd >= brk) and (day - dd).days <= POL["lookback_days"]][-POL["window"]:]
    need = POL["min_obs_month_end"] if (seasonal and me) else POL["min_obs"]
    if len(prior) < need:
        return x, len(prior), None, None, None
    med = statistics.median(prior)
    dev = statistics.median([abs(v - med) for v in prior])
    sc = K * dev
    if floors:
        sc = max(sc, F(SEG[seg]["floor_abs"]), F(POL["floor_rel"]) * abs(med))
    if sc == 0:
        return x, len(prior), med, dev, "inf"
    return x, len(prior), med, dev, (x - med) / sc


def r6(z):
    return z if isinstance(z, str) or z is None else f"{float(z):.6f}"


def derive():
    out = {"incidents": {}, "acceptance": {}, "calibration": {}}
    for (dd, s), iid in sorted(INC.items()):
        x, n, med, dev, z = z_of(s, dd)
        out["incidents"][iid] = {"segment": s, "date": str(dd), "x": str(x), "n": n, "median": str(med), "mad": str(dev), "z": r6(z)}
    for key, (s, dd) in {"rare_correct": ("MTG-FIXED", date(2027, 1, 20)), "seasonal": ("DEP-SIGHT", date(2027, 1, 29))}.items():
        x, n, med, dev, z = z_of(s, dd)
        out["acceptance"][key] = {"segment": s, "date": str(dd), "x": str(x), "n": n, "z": r6(z),
                                  "robust_alert": z is not None and abs(z) >= F(POL["z_alert"]),
                                  "fixed_alert": abs(x) >= F(POL["materiality"])}
    x, n, med, dev, z = z_of("BOND-HTM", date(2027, 1, 13), floors=False)
    out["zero_dispersion"] = {"x": str(x), "mad": str(dev), "z_without_floor": r6(z), "z_with_floor": r6(z_of("BOND-HTM", date(2027, 1, 13))[4])}
    out["new_product"] = {"n": z_of("MTG-GREEN", date(2027, 2, 1))[1], "z": r6(z_of("MTG-GREEN", date(2027, 2, 1))[4])}
    a, b = date.fromisoformat(POL["calibration_from"]), date.fromisoformat(POL["calibration_to"])
    period = [(dd, s) for dd, s, v, m in H if a <= dd <= b]
    zs = {k: z_of(k[1], k[0]) for k in period}
    for zt in POL["z_grid"]:
        flag = {k for k, v in zs.items() if v[4] is not None and not isinstance(v[4], str) and abs(v[4]) >= F(zt)}
        inc = {k for k in period if k in INC}
        out["calibration"]["z" + zt] = [len(flag & inc), len(flag - inc), len(inc - flag)]
    for mt in POL["materiality_grid"]:
        flag = {k for k, v in zs.items() if abs(v[0]) >= F(mt)}
        inc = {k for k in period if k in INC}
        out["calibration"]["x" + mt] = [len(flag & inc), len(flag - inc), len(inc - flag)]
    out["calibration"]["segment_days"] = len(period)
    return out


def main():
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
        print("wrote data/ch16/oracle.json")
        return 0
    stored = json.loads((D / "oracle.json").read_text())
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import baselines as bl
    b = bl.Baseline(D)
    eng = True
    for iid, v in fresh["incidents"].items():
        s = b.score(v["segment"], date.fromisoformat(v["date"]))
        same = r6(s["z"]) == v["z"] and s["n"] == v["n"]
        eng &= same
        print(f"  {iid} {v['segment']:<10} z oracle {v['z']:>12} engine {r6(s['z']):>12} n {s['n']:>2} {'OK' if same else 'DIFF'}")
    cal = b.calibrate()
    for z, t in cal["z"]:
        same = [t["tp"], t["fp"], t["fn"]] == fresh["calibration"]["z" + z]
        eng &= same
    for m, t in cal["materiality"]:
        same = [t["tp"], t["fp"], t["fn"]] == fresh["calibration"]["x" + m]
        eng &= same
    zd = b.score("BOND-HTM", date(2027, 1, 13), floors=False)
    eng &= zd["z"] == fresh["zero_dispersion"]["z_without_floor"]
    print(f"  calibration table (caught, false, missed) agrees for {len(cal['z'])} score and {len(cal['materiality'])} materiality thresholds: {eng}")
    ok = ok and eng
    print(f"CH16 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
