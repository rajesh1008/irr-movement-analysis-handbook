#!/usr/bin/env python3
"""Chapter 17 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch17_triage.py PROBE
Probes: morning bands classes matrix explained wrong-event feeds flat acceptance no-integrity escalations queue sweep
        rankings surge log tamper closure mutual key-answers practicum
Reads data/ch17 and data/ch16. Synthetic; every cost is an explicitly hypothetical teaching input.
"""
import json
import sys
import tempfile
from datetime import date
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import triage as tr

ROOT = Path(__file__).resolve().parents[1]
D17 = ROOT / "data" / "ch17"
T = tr.Triage(D17)
fmt, D = bl.fmt, date.fromisoformat
DAY = D(T.pol["business_date"])


def show(it):
    print("  " + tr.item_line(it))
    for r in it["reasons"]:
        print("      " + r)


def morning():
    dy = T.day(DAY)
    big = [i for i in dy["items"] if i["segment"] == "MTG-FIXED"][0]
    small = [i for i in dy["items"] if i["segment"] == "DEP-TERM"][0]
    print(f"business date {DAY}: the two items that matter")
    show(big)
    print(f"      events {big['events']}; explained {fmt(big['explained'], 2, True)}; residual {fmt(big['residual'], 2, True)}")
    show(small)
    print(f"      baseline score {bl.zs(small['z'])} (threshold {T.base.pol['z_alert']}); feeds read: {T.sources_of('DEP-TERM', DAY)}")


def bands():
    print("materiality bands (lower bounds, inclusive):", ", ".join(f"{n} {fmt(F(lo), 0)}" for n, lo in T.pol["bands"]))
    for x in ("0", "24999.99", "25000", "99999.99", "100000", "-1250000"):
        print(f"  {fmt(F(x), 2, True):>15} -> {T.band(F(x))}")
    it = [i for i in T.day(DAY)["items"] if i["segment"] == "MTG-FIXED"][0]
    print(f"  the securitisation day: movement band {T.band(it['x'])}, residual {fmt(it['residual'], 2, True)} band {T.band(it['residual'])}")


def classes():
    print("event classes on four dates (class, the evidence for it)")
    for dd, s in (("2027-02-01", "MTG-FIXED"), ("2027-02-01", "DEP-SIGHT"), ("2027-01-20", "MTG-FIXED"), ("2027-02-01", "MTG-GREEN"),
                  ("2026-10-14", "DEP-SIGHT"), ("2026-07-31", "DEP-SIGHT")):
        it = T.item(s, D(dd))
        why = (f"event {it['events']} residual {fmt(it['residual'], 2, True)}" if it["events"] else
               f"no event; baseline {it['status']} z {bl.zs(it['z'])}")
        print(f"  {dd} {s:<10} {fmt(it['x'], 2, True):>15}  {it['class']:<11} {it['band']:<6} {it['priority']}  ({why})")


def matrix():
    cells = T.matrix()
    print("event versus materiality matrix (2026-07-01 to 2027-02-01): priority, items, incidents, blocked")
    for cls in T.pol["matrix"]:
        cols = []
        for band in ("SMALL", "MEDIUM", "LARGE"):
            c = cells.get((cls, band), {"n": 0, "incidents": 0, "blocked": 0})
            cols.append(f"{T.pol['matrix'][cls][band]} n={c['n']:<3} inc={c['incidents']} blk={c['blocked']}")
        print(f"  {cls:<12}" + "   ".join(cols))
    tot = sum(c["n"] for c in cells.values())
    print(f"  items {tot}; P4 LOG share {sum(c['n'] for k, c in cells.items() if T.pol['matrix'][k[0]][k[1]] == 'P4') / tot:.3f}")


def explained():
    for exp in ("-1246800.00", "-1240000.00", "-1200000.00", "-900000.00"):
        t = tr.Triage(D17)
        t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected=exp)
        it = t.item("MTG-FIXED", DAY)
        tol = max(F(t.pol["explained_tolerance_abs"]), F(t.pol["explained_tolerance_rel"]) * abs(it["x"]))
        print(f"  event expected {fmt(F(exp), 2, True):>15}: residual {fmt(it['residual'], 2, True):>13}, tolerance {fmt(tol, 2)}"
              f" -> {it['class']:<9} {it['band']:<6} {it['priority']} {it['route']}")


def wrong_event():
    t = tr.Triage(D17)
    ev = dict(t.events[(DAY, "MTG-FIXED")][0])
    t.events = {(DAY, "MTG-GREEN"): [ev]}
    for s in ("MTG-FIXED", "MTG-GREEN"):
        it = t.item(s, DAY)
        print(f"  event booked against {ev['segment']} but attached to MTG-GREEN: {s:<10} {it['class']:<11} {it['band']:<6}"
              f" residual {fmt(it['residual'], 2, True):>15} -> {it['priority']} {it['route']}")


def feeds():
    for dd in ("2027-02-01", "2026-12-15"):
        dd = D(dd)
        p = T.prev_date(dd)
        print(f"feeds on {dd} (previous {p}); 1Y fixing {fmt(T.ref[dd], 4)} against {fmt(T.ref[p], 4)}")
        for (x, src), r in sorted(T.src.items()):
            if x == dd:
                f = T.feed_checks(dd, src)
                print(f"  {src:<13} as_of {r['as_of']} rows {r['rows']:>3}/{r['expected_rows']:<3} hash {T.hash(r['payload'])}"
                      f" prev {T.hash(T.src[(p, src)]['payload']) if (p, src) in T.src else '-':<16} {'CLEAN' if not f else 'HARD ' + ','.join(f)}")


def flat():
    n = 0
    for dd in T.dates[1:]:
        p = T.prev_date(dd)
        r, q = T.src.get((dd, "CRV-XTS")), T.src.get((p, "CRV-XTS"))
        if r and q and r["payload"] == q["payload"]:
            n += 1
            if n <= 3:
                print(f"  {dd} CRV-XTS payload identical to {p}; fixing {fmt(T.ref[dd], 4)} vs {fmt(T.ref[p], 4)};"
                      f" checks: {T.feed_checks(dd, 'CRV-XTS') or 'CLEAN'}")
    print(f"days on which CRV-XTS repeated the previous payload: {n}; of which flagged: "
          f"{sum(1 for dd in T.dates[1:] if 'UNCHANGED-WHILE-REFERENCE-MOVED' in T.feed_checks(dd, 'CRV-XTS'))}")
    k = sum(1 for dd in T.dates[1:] if T.src.get((dd, 'CRV-DEP')) and T.src.get((T.prev_date(dd), 'CRV-DEP'))
            and T.src[(dd, 'CRV-DEP')]['payload'] == T.src[(T.prev_date(dd), 'CRV-DEP')]['payload'])
    print(f"days on which CRV-DEP repeated the previous payload: {k}; flagged: "
          f"{[str(dd) for dd in T.dates[1:] if T.feed_checks(dd, 'CRV-DEP')]}")


def acceptance():
    it = T.item("DEP-TERM", DAY)
    print("acceptance: route an untrustworthy small movement despite a low statistical score")
    show(it)
    print(f"  statistical score {bl.zs(it['z'])} against {T.base.pol['z_alert']}; materiality band {it['band']}; matrix {it['matrix_priority']}")
    print(f"  final priority {it['priority']}, route {it['route']}; escalation to {T.pol['data_owners']['CRV-DEP']}")
    off = T.item("DEP-TERM", DAY, use_integrity=False)
    print(f"  the same item with integrity checks switched off: {off['priority']} {off['route']}")


def no_integrity():
    for dd in ("2027-02-01", "2026-12-15"):
        a = {i["segment"]: i for i in T.day(D(dd))["items"]}
        b = {i["segment"]: i for i in T.day(D(dd), use_integrity=False)["items"]}
        for s in a:
            if a[s]["priority"] != b[s]["priority"]:
                print(f"  {dd} {s:<10} with checks {a[s]['priority']} {a[s]['route']:<8} without {b[s]['priority']} {b[s]['route']}")


def escalations():
    for dd in ("2026-12-15", "2027-02-01"):
        dy = T.day(D(dd))
        for e in dy["escalations"]:
            print(f"  {dd} ESCALATION {e['source']} {e['conditions']} owner {e['owner']} blocks {e['items']}")
    t = tr.Triage(D17)
    t.src[(DAY, "POS-DEP")] = dict(t.src[(DAY, "POS-DEP")], rows="370")
    dy = t.day(DAY)
    print("  if POS-DEP had also delivered 370 of 388 rows on 2027-02-01:")
    for e in dy["escalations"]:
        print(f"    ESCALATION {e['source']} {e['conditions']} owner {e['owner']} blocks {e['items']}")
    print(f"    blocked items {[i['segment'] for i in dy['items'] if i['route'] == 'BLOCKED']}")


def queue():
    for cap in (120, 90, 60):
        t = tr.Triage(D17, {"capacity_minutes": cap})
        q, _ = t.queue(DAY)
        used, out = 0, []
        for _, _, m, inc, lab in q:
            ok = used + m <= cap
            used += m if ok else 0
            out.append(f"{lab} {m}m {'yes' if ok else 'no'}")
        print(f"  capacity {cap:>3}: " + "; ".join(out) + f"; minutes used {used}")


def sweep():
    print("  min/day  triage caught/missed/total cost      score caught/missed/total     materiality caught/missed/total")
    for c in T.pol["capacity_grid"]:
        cells = []
        for pol in ("triage", "score", "materiality"):
            r = T.replay(c, pol)
            cells.append(f"{len(r['caught'])}/{len(r['missed'])}/{fmt(r['total'], 0):>7}")
        print(f"  {c:>7}  {cells[0]:>26}  {cells[1]:>26}  {cells[2]:>26}")


def rankings():
    for pol in ("triage", "score", "materiality"):
        r = T.replay(120, pol)
        print(f"  {pol:<12} reviewed {r['reviewed']:>3} minutes {r['minutes']:>5} caught {len(r['caught'])} missed "
              f"{[f'{d} {s}' for d, s in r['missed']]}")


def surge():
    print("surge: every review takes twice as long (a busy close), capacity 120 and 180 minutes")
    m2 = {k: v * 2 for k, v in T.pol["minutes"].items()}
    for cap in (120, 180, 240):
        t = tr.Triage(D17, {"minutes": m2})
        r = t.replay(cap)
        print(f"  capacity {cap}: reviewed {r['reviewed']}, not reached {r['skipped']}, caught {len(r['caught'])}, missed "
              f"{[f'{d} {s}' for d, s in r['missed']]}, total {fmt(r['total'])}")
    t = tr.Triage(D17, {"minutes": m2})
    q, _ = t.queue(D("2026-12-15"))
    print("  2026-12-15 queue with doubled minutes: " + "; ".join(f"{lab} {m}m" for _, _, m, _, lab in q))


def log():
    for e in T.log_entries(DAY):
        lab = e.get("source") or e.get("segment")
        print(f"  {e['hash']} <- {e['prev']}  {e['kind']:<10} {lab:<10} {e['priority']} {e['route']:<9} {e['status']}")
    e = [x for x in T.log_entries(DAY) if x.get("segment") == "DEP-TERM"][0]
    print(json.dumps({k: e[k] for k in sorted(e) if k not in ("prev", "hash")}, sort_keys=True, indent=1))


def tamper():
    es = T.log_entries(DAY)
    with tempfile.TemporaryDirectory() as tdir:
        p = Path(tdir) / "log.jsonl"
        p.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in es))
        ok, i, msg = tr.verify_log([json.loads(x) for x in p.read_text().splitlines()])
        print("as written:", msg)
        lines = [json.loads(x) for x in p.read_text().splitlines()]
        lines[3]["priority"] = "P4"
        lines[3]["route"] = "LOG"
        ok, i, msg = tr.verify_log(lines)
        print("after editing entry 3 (DEP-TERM) to P4 LOG:", msg)
        lines[3]["hash"] = tr.chain_hash(lines[3]["prev"], lines[3])
        ok, i, msg = tr.verify_log(lines)
        print("after also recomputing entry 3's hash:", msg)
        print(f"  recorded head {es[-1]['hash']}; a reviewer who kept the head detects any rewrite of the chain")


def closure():
    es = T.log_entries(DAY)
    print("decision rights: who may close which entry (the engine opens entries and never closes them)")
    rights = {"ESCALATE": "data owner fixes the feed; desk lead confirms the rerun", "BLOCKED": "desk lead, only after the escalation is closed",
              "REVIEW": "desk lead signs off", "LOG": "no action; sampled weekly by the desk lead", "INVESTIGATE": "analyst, then desk lead"}
    for e in es:
        lab = e.get("source") or e.get("segment")
        print(f"  {lab:<10} {e['route']:<9} status {e['status']:<5} decided_by {e['decided_by']}  -> {rights[e['route']]}")


def mutual():
    """Transfer: a building society with a concentrated mortgage book and a smaller balance sheet (bands scaled by a tenth)."""
    t = tr.Triage(D17, {"bands": [["SMALL", "0"], ["MEDIUM", "2500"], ["LARGE", "10000"]]})
    print("mutual setting, bands SMALL 0, MEDIUM 2,500, LARGE 10,000 (same items, for illustration):")
    for it in t.day(DAY)["items"]:
        print("  " + tr.item_line(it))
    c = t.matrix()
    print(f"  items routed P3 or higher over the period: {sum(v['n'] for k, v in c.items() if t.pol['matrix'][k[0]][k[1]] != 'P4')}"
          f" against {sum(v['n'] for k, v in T.matrix().items() if T.pol['matrix'][k[0]][k[1]] != 'P4')} with the retail bands")


def key_answers():
    for dd, s in (("2026-11-20", "SME-LOAN"), ("2026-08-31", "DEP-SIGHT"), ("2027-01-25", "MTG-GREEN")):
        show(T.item(s, D(dd)))
    r = T.replay(90, "triage")
    print(f"replay 90: caught {len(r['caught'])} missed {len(r['missed'])} total {fmt(r['total'])}")
    t = tr.Triage(D17, {"reference_move_pct": "0.10"})
    print(f"reference threshold 10 bp: CRV-DEP checks {t.feed_checks(DAY, 'CRV-DEP')}")
    print("applied exercise A5: every review three times as long")
    m3 = {k: v * 3 for k, v in T.pol["minutes"].items()}
    for cap in (120, 180, 240, 300):
        r = tr.Triage(D17, {"minutes": m3}).replay(cap)
        print(f"  capacity {cap}: caught {len(r['caught'])} missed {len(r['missed'])} total {fmt(r['total'])}")
    print("applied exercise A6: band edges scaled, capacity 60 minutes")
    for k in ("0.2", "0.5", "1", "2", "5"):
        t = tr.Triage(D17, {"bands": [["SMALL", "0"], ["MEDIUM", str(int(25000 * F(k)))], ["LARGE", str(int(100000 * F(k)))]]})
        r = t.replay(60)
        print(f"  k {k:>3}: caught {len(r['caught'])} missed {len(r['missed'])} total {fmt(r['total'])}")
    print("blind retest, change one: the securitisation registered at -1,000,000 instead of -1,246,800")
    t = tr.Triage(D17)
    t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected="-1000000.00")
    show(t.item("MTG-FIXED", DAY))
    print("blind retest, change two: CRV-DEP delivered with a renewed timestamp and yesterday's payload")
    t = tr.Triage(D17)
    t.src[(DAY, "CRV-DEP")] = dict(t.src[(DAY, "CRV-DEP")], as_of="2027-02-01T18:20:00")
    print(f"  CRV-DEP checks {t.feed_checks(DAY, 'CRV-DEP')}")
    show(t.item("DEP-TERM", DAY))
    print("blind retest, change three: both changes together; the day's queue at 120 minutes")
    t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected="-1000000.00")
    q, _ = t.queue(DAY)
    print("  " + "; ".join(f"{lab} {m}m" for _, _, m, _, lab in q))


def practicum():
    """Research practicum: how far do the band edges and the reference threshold move the outcome?"""
    print("practicum 1: band edges scaled together (SMALL 0, MEDIUM 25,000 x k, LARGE 100,000 x k); replay at 90 and 120 minutes")
    for k in ("0.2", "0.5", "1", "2", "5"):
        t = tr.Triage(D17, {"bands": [["SMALL", "0"], ["MEDIUM", str(int(25000 * F(k)))], ["LARGE", str(int(100000 * F(k)))]]})
        cells = t.matrix()
        hi = sum(v["n"] for c, v in cells.items() if t.pol["matrix"][c[0]][c[1]] != "P4")
        r90, r120 = t.replay(90), t.replay(120)
        print(f"  k {k:>3}: MEDIUM {int(25000 * F(k)):>7,} LARGE {int(100000 * F(k)):>7,}  items above P4 {hi:>3}"
              f"  | 90 min caught {len(r90['caught'])} missed {[f'{a} {b}' for a, b in r90['missed']]} total {fmt(r90['total'])}"
              f"  | 120 min caught {len(r120['caught'])} missed {len(r120['missed'])} total {fmt(r120['total'])}")
    print("practicum 2: reference threshold (percentage points of the one-year fixing) against hard-condition days, CRV-XTS and CRV-DEP")
    for thr in ("0.001", "0.005", "0.02", "0.05", "0.10"):
        t = tr.Triage(D17, {"reference_move_pct": thr})
        flagged = {s: [dd for dd in t.dates if t.feed_checks(dd, s)] for s in ("CRV-XTS", "CRV-DEP")}
        print(f"  threshold {thr:>5}: CRV-XTS flagged {len(flagged['CRV-XTS']):>3} days, CRV-DEP flagged {len(flagged['CRV-DEP']):>3} days"
              f"; 2027-02-01 CRV-DEP {t.feed_checks(DAY, 'CRV-DEP') or 'CLEAN'}")


PROBES = {"morning": morning, "bands": bands, "classes": classes, "matrix": matrix, "explained": explained,
          "wrong-event": wrong_event, "feeds": feeds, "flat": flat, "acceptance": acceptance, "no-integrity": no_integrity,
          "escalations": escalations, "queue": queue, "sweep": sweep, "rankings": rankings, "surge": surge, "log": log,
          "tamper": tamper, "closure": closure, "mutual": mutual, "key-answers": key_answers, "practicum": practicum}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: labs/ch17_triage.py " + "|".join(PROBES))
        sys.exit(2)
    PROBES[sys.argv[1]]()
