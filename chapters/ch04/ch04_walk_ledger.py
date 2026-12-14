#!/usr/bin/env python3
"""Chapter 4 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch04_walk_ledger.py {float,evidence-ladder,cohort,restatement,owners,conference,
       plug,sign-flip,tolerance,key-answers}
Every probe reads data/ch04 (and data/ch03 for the conference cells). Money in millions of XTS.
"""
import csv
import sys
from decimal import Decimal as D
from pathlib import Path

from irr_walk import walk_ledger as wl

ROOT = Path(__file__).resolve().parents[1]
D4 = ROOT / "data" / "ch04"
OPEN = wl.load_ledger(D4 / "opening_ledger.json")


def float_probe():
    f = 8.6 - 12.0 - (-5.0) - 2.0
    d = D("8.6") - D("12.0") - D("-5.0") - D("2.0")
    print(f"binary floating point: 8.6 - 12.0 - (-5.0) - 2.0 = {f!r}")
    print(f"decimal arithmetic:    8.6 - 12.0 - (-5.0) - 2.0 = {d}")
    print(f"float equals -0.4: {f == -0.4}; decimal equals -0.4: {d == D('-0.4')}")
    print(f"float error: {D(f) - D('-0.4'):.3E} (exact binary value of the float minus -0.4)")


def evidence_ladder():
    """The unallocated amount depends on how much of the chain is evidenced."""
    mv = wl.total(OPEN, "CLOSE") - wl.total(OPEN, "OPEN")
    print(f"movement +12.0 -> +8.6 = {mv:+}")
    steps = wl.bridge(OPEN)["steps"]
    acc = D(0)
    print(f"  drivers evidenced: none                 unallocated {mv:+}")
    names = []
    for s in steps:
        acc += s["delta"]
        names.append(s["driver_id"])
        print(f"  drivers evidenced: {', '.join(names):<22} unallocated {mv - acc:+}")
    print("  the -0.4 is what remains after the last recorded counterfactual; it is not a measured quantity of any driver")


def cohort():
    rows = wl.line_matrix(OPEN)
    for c in ("continuing", "matured", "new"):
        sub = [r for r in rows if r["cohort"] == c]
        o, cl = sum((r["open"] for r in sub), D(0)), sum((r["close"] for r in sub), D(0))
        print(f"  {c:<11} lines {', '.join(r['line_id'] for r in sub):<28} open {o:+.2f} close {cl:+.2f} change {cl - o:+.2f}")
    cont = [r for r in rows if r["cohort"] == "continuing"]
    print("comparable-cohort walk (continuing lines only): POSITION", f"{sum((r['POSITION'] for r in cont), D(0)):+}",
          "CURVE", f"{sum((r['CURVE'] for r in cont), D(0)):+}", "unallocated", f"{sum((r['residual'] for r in cont), D(0)):+}")
    print("cohort arithmetic: continuing + matured + new =", f"{sum((r['close'] - r['open'] for r in rows), D(0)):+}", "= movement")


def restatement():
    for close in ("CLOSE_ORIG", "CLOSE"):
        b = wl.bridge(OPEN, close)
        s = OPEN["_state"][close]
        print(f"  walk to {s['run_id']:<20} ({s['kind']}, known {s['known_at']}): movement {b['movement']:+} explained {b['explained']:+} unallocated {b['residual']:+}")
    r = wl.restatement_walk(OPEN)
    print(f"  restatement walk {r['from']} -> {r['to']}: {r['delta']:+} on lines " + ", ".join(f"{l} {v:+}" for l, v in r["lines"]))
    print("  identity: unallocated(reissue) - unallocated(original) = restatement delta:",
          wl.bridge(OPEN, "CLOSE")["residual"] - wl.bridge(OPEN, "CLOSE_ORIG")["residual"] == r["delta"])


def owners():
    for path in ("opening_ledger.json", "cross_border_ledger.json"):
        led = wl.load_ledger(D4 / path)
        per = {}
        for drv, owner, v in wl.partition_by_owner(led):
            per[owner] = per.get(owner, D(0)) + v
        print(led["ledger_id"])
        for k, v in per.items():
            print(f"  {k:<40} {v:+.2f}")
        print(f"  {'sum of owners':<40} {sum(per.values(), D(0)):+.2f}  movement {wl.bridge(led)['movement']:+.2f}")


def conference():
    with open(ROOT / "data" / "ch03" / "conference_case.csv", newline="") as fh:
        c = {r["cell_id"]: r for r in csv.DictReader(fh)}
    v = {k: D(r["value"]) for k, r in c.items()}
    m_mon, m_tue = v["C2"] - v["C1"], v["C4"] - v["C3"]
    print("cells: C1 Monday base", v["C1"], "| C2 Monday shocked", v["C2"], "| C3 Tuesday base", v["C3"], "| C4 Tuesday shocked", v["C4"])
    print(f"walk object: m = shocked - base; opening m(Monday) = {m_mon}, close m(Tuesday) = {m_tue}")
    print(f"movement of m = {m_tue - m_mon:+}; drivers evidenced: none; unallocated = {m_tue - m_mon:+}")
    print(f"not a walk of m: shocked-level change {v['C4'] - v['C2']:+}, base-level change {v['C3'] - v['C1']:+}")
    print(f"identity: (C4 - C2) - (C3 - C1) = {(v['C4'] - v['C2']) - (v['C3'] - v['C1']):+} = movement of m")


def plug():
    """A plug driver always closes the bridge, whatever the other drivers say."""
    led = wl.load_ledger(D4 / "mutual_ledger.json")
    b = wl.bridge(led)
    rep = led["reported_bridge"]
    for guess in (D("-1.10"), D("-0.85"), D("-2.00"), D("0.00")):
        plugged = b["movement"] - guess - rep["PREPAYMENT"]
        print(f"  POSITION typed as {guess:+.2f}, PREPAYMENT {rep['PREPAYMENT']:+.2f} -> PASS_THROUGH as plug {plugged:+.2f}; bridge closes: {guess + rep['PREPAYMENT'] + plugged == b['movement']}")


def sign_flip():
    """Two drivers whose errors cancel by a flipped sign on one line: a second construction."""
    rows = wl.line_matrix(OPEN, "CLOSE_ORIG")
    true = {d: sum((r[d] for r in rows), D(0)) for d in ("POSITION", "CURVE")}
    l06 = next(r for r in rows if r["line_id"] == "L06")
    wrong_pos = true["POSITION"] - 2 * l06["POSITION"]
    wrong_curve = (wl.total(OPEN, "CLOSE_ORIG") - wl.total(OPEN, "OPEN")) - wrong_pos
    print(f"L06 term deposits POSITION {l06['POSITION']:+}; typed with the sign reversed gives POSITION {wrong_pos:+} (true {true['POSITION']:+})")
    print(f"a CURVE line computed as the remainder becomes {wrong_curve:+} (true {true['CURVE']:+})")
    print(f"errors {wrong_pos - true['POSITION']:+} and {wrong_curve - true['CURVE']:+}; sum {(wrong_pos - true['POSITION']) + (wrong_curve - true['CURVE']):+}")


def tolerance():
    """Four ways to size the same residual, and why a daily tolerance needs a running total."""
    b = wl.bridge(OPEN)
    r, mv = b["residual"], b["movement"]
    gross = sum((abs(s["delta"]) for s in b["steps"]), D(0)) + abs(r)
    print(f"residual {r:+}; tolerance 0.05; escalation 0.25 (absolute, XTS mn)")
    print(f"  share of movement   |r|/|movement|        = {abs(r) / abs(mv) * 100:.1f}%")
    print(f"  share of gross      |r|/sum|lines|         = {abs(r) / gross * 100:.1f}%")
    print(f"  share of close      |r|/|close|            = {abs(r) / abs(b['close']) * 100:.2f}%")
    lines = [x for x in wl.line_matrix(OPEN) if x["residual"] != 0]
    print(f"  line-level absolute sum of residual cells = {sum((abs(x['residual']) for x in lines), D(0))}")
    bias = [D("-0.04")] * 20
    noise = [D("0.04") if i % 2 == 0 else D("-0.04") for i in range(20)]
    for name, series in (("biased", bias), ("alternating", noise)):
        cum, worst = D(0), D(0)
        for x in series:
            cum += x
            worst = min(worst, cum) if cum < 0 else worst
        print(f"  20 daily residuals, {name:<11}: each within 0.05: {all(abs(x) <= D('0.05') for x in series)}; running total after 20 days {cum:+}; most negative running total {worst:+.2f}")
    canc = wl.load_ledger(D4 / "cross_border_ledger.json")
    cv = [x["CURVE"] for x in wl.line_matrix(canc)]
    print(f"  cross-border curve column: net {sum(cv, D(0)):+}, absolute sum {sum((abs(x) for x in cv), D(0))}")


def key_answers():
    canc = wl.load_ledger(D4 / "cancelling_ledger.json")
    c = wl.compare_drivers(canc, OPEN)
    print("cancelling pair:", [(d, f"{e:+}") for d, _, _, e in c["drivers"]], "sum", f"{c['error_sum']:+}")
    mut = wl.load_ledger(D4 / "mutual_ledger.json")
    m = wl.reported_check(mut)
    print("mutual reported vs recomputed:", [(d, f"{e:+}") for d, _, _, e in m["drivers"]])
    h = wl.locate_hole(OPEN)
    print("opening hole:", [(l, f"{r:+}") for l, _, _, r in h["lines"]], "total", f"{h['residual']:+}")
    cb = wl.load_ledger(D4 / "cross_border_ledger.json")
    rows = wl.line_matrix(cb)
    print("cross-border CURVE by line:", [(r["line_id"], f"{r['CURVE']:+}") for r in rows], "net", f"{sum((r['CURVE'] for r in rows), D(0)):+}")


PROBES = {"float": float_probe, "evidence-ladder": evidence_ladder, "cohort": cohort, "restatement": restatement, "owners": owners,
          "conference": conference, "plug": plug, "sign-flip": sign_flip, "tolerance": tolerance, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PROBES:
        raise SystemExit(f"usage: {sys.argv[0]} {{{','.join(PROBES)}}}")
    PROBES[sys.argv[1]]()
