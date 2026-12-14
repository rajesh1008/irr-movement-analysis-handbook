#!/usr/bin/env python3
"""Derive the Chapter 17 oracle independently of src/irr_walk/triage.py.

Re-reads the feeds, hashes the payloads with hashlib, applies the three hard conditions with its own loop, classifies the
items of the two acceptance days with the Chapter 16 oracle's scores (tools/derive_ch16_oracle.py, which never imports
the engines), and re-runs the capacity replay of the triage ranking at the policy capacity and at 60 minutes.
Usage: python3 tools/derive_ch17_oracle.py [--check]
"""
import csv
import hashlib
import importlib.util
import json
import sys
from datetime import date
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch17"
POL = json.loads((D / "policy.json").read_text())
spec = importlib.util.spec_from_file_location("o16", ROOT / "tools" / "derive_ch16_oracle.py")
O16 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O16)
FEEDS = {(date.fromisoformat(r["business_date"]), r["source"]): r for r in csv.DictReader(open(D / "sources.csv"))}
REF = {date.fromisoformat(r["business_date"]): F(r["fixing_1y"]) for r in csv.DictReader(open(D / "reference.csv"))}
EV = {}
for r in csv.DictReader(open(D / "events.csv")):
    EV.setdefault((date.fromisoformat(r["business_date"]), r["segment"]), []).append(F(r["expected"]))
DAYS = sorted({dd for dd, _, _, _ in O16.H})
KIND = {(date.fromisoformat(r["business_date"]), r["segment"]): r["kind"] for r in csv.DictReader(open(ROOT / "data" / "ch16" / "incidents.csv"))}


def checks(day, src):
    r = FEEDS.get((day, src))
    if r is None:
        return ["MISSING-SOURCE"]
    bad = []
    if r["as_of"][:10] < day.isoformat():
        bad.append("STALE-SOURCE")
    if int(r["rows"]) < int(r["expected_rows"]):
        bad.append("INCOMPLETE-FEED")
    prev = [x for x in DAYS if x < day]
    if src in POL["reference_sources"] and prev and (prev[-1], src) in FEEDS:
        h0 = hashlib.sha256(FEEDS[(prev[-1], src)]["payload"].encode()).hexdigest()
        h1 = hashlib.sha256(r["payload"].encode()).hexdigest()
        if h0 == h1 and abs(REF[day] - REF[prev[-1]]) >= F(POL["reference_move_pct"]):
            bad.append("UNCHANGED-WHILE-REFERENCE-MOVED")
    return bad


def classify(seg, day):
    x, n, med, dev, z = O16.z_of(seg, day)
    ev = EV.get((day, seg), [])
    resid = x - sum(ev, F(0))
    tol = max(F(POL["explained_tolerance_abs"]), F(POL["explained_tolerance_rel"]) * abs(x))
    if ev:
        cls = "EXPLAINED" if abs(resid) <= tol else "PARTIAL"
    elif z is not None and not isinstance(z, str) and abs(z) < F(O16.POL["z_alert"]):
        cls = "EXPECTED"
    else:
        cls = "UNEXPLAINED"
    amt = abs(resid if cls == "PARTIAL" else x)
    band = "LARGE" if amt >= F(POL["bands"][2][1]) else ("MEDIUM" if amt >= F(POL["bands"][1][1]) else "SMALL")
    pri = POL["matrix"][cls][band]
    srcs = O16.SEG[seg]["sources"].split("|")
    if seg == "SME-LOAN" and day.weekday() != 4:
        srcs = [s for s in srcs if s != "POS-SME"]
    fails = {s: checks(day, s) for s in srcs if checks(day, s)}
    return {"x": str(x), "class": cls, "band": band, "matrix": pri, "final": "P1" if fails else pri,
            "route": "BLOCKED" if fails else POL["routes"][pri], "failures": fails}


def replay(capacity):
    a = date.fromisoformat(O16.POL["calibration_from"])
    b = date.fromisoformat(POL["business_date"])
    caught = missed = 0
    cost = F(0)
    minutes = 0
    for day in [x for x in DAYS if a <= x <= b]:
        segs = [s for dd, s, _, _ in O16.H if dd == day]
        items = {s: classify(s, day) for s in segs}
        tasks = []
        for src in sorted({f for it in items.values() for f in it["failures"]}):
            covers = [s for s, it in items.items() if src in it["failures"] and (day, s) in KIND]
            tasks.append((-1, F(0), POL["minutes"]["P1"], covers, "ESC " + src))
        for s, it in items.items():
            if it["route"] != "BLOCKED" and it["final"] != "P4":
                cov = [s] if KIND.get((day, s)) == "MOVEMENT" else []
                tasks.append((int(it["final"][1]) - 1, -abs(F(it["x"])), POL["minutes"][it["final"]], cov, it["final"] + " " + s))
        tasks.sort(key=lambda t: (t[0], t[1], t[4]))
        left, got = capacity, set()
        for t in tasks:
            if t[2] <= left:
                left -= t[2]
                got.update(t[3])
        minutes += capacity - left
        for s in segs:
            if (day, s) in KIND:
                if s in got:
                    caught += 1
                else:
                    missed += 1
                    cost += F(POL["miss_fixed"]) + F(POL["miss_rate"]) * abs(F(items[s]["x"]))
    return {"caught": caught, "missed": missed, "minutes": minutes, "miss_cost": str(cost)}


def derive():
    out = {}
    for day in ("2027-02-01", "2026-12-15"):
        dd = date.fromisoformat(day)
        out[day] = {s: classify(s, dd) for x, s, _, _ in O16.H if x == dd}
    out["feeds_2027-02-01"] = {s: checks(date(2027, 2, 1), s) for (x, s) in FEEDS if x == date(2027, 2, 1)}
    out["replay"] = {str(c): replay(c) for c in (POL["capacity_minutes"], 60, 30)}
    return out


def main():
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
        print("wrote data/ch17/oracle.json")
        return 0
    stored = json.loads((D / "oracle.json").read_text())
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import triage as tr
    t = tr.Triage(D)
    eng = True
    for day in ("2027-02-01", "2026-12-15"):
        for it in t.day(date.fromisoformat(day))["items"]:
            o = fresh[day][it["segment"]]
            same = (o["class"], o["band"], o["matrix"], o["final"], o["route"]) == (it["class"], it["band"], it["matrix_priority"], it["priority"], it["route"]) \
                and o["failures"] == it["failures"]
            eng &= same
            print(f"  {day} {it['segment']:<10} {o['class']:<11} {o['band']:<6} {o['matrix']} -> {o['final']} {o['route']:<9} {'OK' if same else 'DIFF'}")
    for c, o in fresh["replay"].items():
        r = t.replay(int(c))
        same = (len(r["caught"]), len(r["missed"]), r["minutes"], str(r["miss_cost"])) == (o["caught"], o["missed"], o["minutes"], o["miss_cost"])
        eng &= same
        print(f"  replay {c:>3} min/day: caught {o['caught']} missed {o['missed']} minutes {o['minutes']} {'OK' if same else 'DIFF'}")
    ok = ok and eng
    print(f"CH17 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
