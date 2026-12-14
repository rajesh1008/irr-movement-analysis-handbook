#!/usr/bin/env python3
"""Chapter 19 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch19_restatement.py PROBE
Probes: morning immutable graph heads validate consumers matrix opening propagate anchors effects telescope both ledger notify
        clock repair oracle research practicum key-answers
Reads data/ch19. Synthetic; the research record is the only file that describes an outside document.
"""
import csv
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from datetime import date
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import restatement as rs

ROOT = Path(__file__).resolve().parents[1]
D19 = ROOT / "data" / "ch19"
L = rs.Ledger(D19)
LATE = rs.Ledger(D19, "packs_late.csv", "values_late.csv", "decisions_late.csv")
fmt = bl.fmt
SEG = rs.SEG


def sg(x, p=2):
    return fmt(x, p, True)


def _variant(edit_rows=None, edit_values=None, base="packs.csv", values="values.csv", decisions="decisions.csv"):
    t = Path(tempfile.mkdtemp())
    for f in ("consumers.csv", "policy.json"):
        shutil.copy(D19 / f, t / f)
    shutil.copy(D19 / decisions, t / "decisions.csv")
    rows = list(csv.DictReader(open(D19 / base)))
    if edit_rows:
        edit_rows(rows)
    with open(t / "packs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    vals = list(csv.DictReader(open(D19 / values)))
    if edit_values:
        edit_values(vals)
    with open(t / "values.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(vals[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(vals)
    return t


def morning():
    print("the ledger as it stands on 10 February 2027 (policy time 'now'), prompt scenario")
    for rs_ in L.restatements():
        r = rs_["root"]
        print(f"  {rs_['id']}: {r['supersedes']} -> {r['version_id']}; detected {r['detected_at']}; available {r['available_from']}; {r['reason']}")
    print("committee decisions recorded")
    for d in L.decisions:
        print(f"  {d['consumer']:<19} {d['pack_id']}  at {d['decision_time']}  used {d['version_used']}")
    s1, s2 = L.total("F-0202v1"), L.total("F-0202v2")
    print(f"closing total of the 2 February pack: {fmt(s1, 2)} as published, {fmt(s2, 2)} as restated; difference {sg(s2 - s1)}")


def immutable():
    print("every stored version against its recorded hash")
    for v in L.order:
        print(f"  {v:<9} {L.rows[v]['content_hash'][:16]} recomputed {L.content_hash(v)[:16]} {'OK' if L.content_hash(v) == L.rows[v]['content_hash'] else 'MISMATCH'}")
    t = _variant(edit_values=lambda vals: [r.update(closing=str(F(r["closing"]) + F("148300.00"))) for r in vals if r["version_id"] == "F-0202v1" and r["segment"] == "DEP-SIGHT"])
    e = rs.Ledger(t)
    print("the same ledger after someone 'fixes' DEP-SIGHT in the original F-0202v1 by hand (+148,300.00):")
    for code, msg in e.validate():
        print(f"  {code:<14} {msg}")
    shutil.rmtree(t)
    hs = [L.content_hash(v) for v in L.order]
    print(f"{len(L.order)} versions and {len(set(hs))} distinct hashes in the committed ledger")
    same = [(x, y) for x in LATE.order for y in LATE.order if x < y and LATE.content_hash(x) == LATE.content_hash(y)]
    print(f"pairs of versions with identical content in the late ledger: {same or 'none'}")


def graph():
    print("supersedes edges (new -> old)")
    for v in L.order:
        r = L.rows[v]
        if r["supersedes"]:
            print(f"  {v} -> {r['supersedes']}   (version {r['version']}, available {r['available_from']})")
    print("opens_from edges (pack -> opening version), with the anchoring flag")
    for v in L.order:
        r = L.rows[v]
        print(f"  {v:<9} opens from {r['opens_from'] or '-':<9} anchored {r['anchored']}")
    print(f"versions {len(L.order)}; packs {len(L.packs())}; supersedes edges {sum(1 for r in L.rows.values() if r['supersedes'])}; "
          f"opens_from edges {sum(1 for r in L.rows.values() if r['opens_from'])}")


def heads():
    for at in ("2027-02-03T10:00:00", "2027-02-03T15:00:00", "2027-02-03T18:31:00", "2027-02-03T18:36:00", L.pol["now"]):
        h = L.heads("PACK-2027-02-02", at=at) + L.heads("PACK-2027-02-03", at=at)
        print(f"  heads at {at}: " + ", ".join(x["version_id"] for x in h))
    print("pack with no version yet:")
    try:
        L.head("PACK-2027-02-02", at="2027-02-01T00:00:00")
    except rs.RestatementError as e:
        print(f"  {e}")
    for pack, per in L.packs():
        n = len(L.versions_of(pack, per))
        if n > 1:
            print(f"  {pack}: {n} versions, one head {L.head(pack)['version_id']}")


def validate():
    def codes(e):
        return ", ".join(sorted({c for c, _ in e.validate()})) or "clean"
    print(f"committed ledger: {codes(L)}")
    print(f"late-discovery ledger: {codes(LATE)}")
    print(f"missing edge: {codes(rs.Ledger(D19, 'packs_missing_edge.csv'))}")
    print(f"parallel perimeters: {codes(rs.Ledger(D19, 'packs_parallel.csv', 'values_parallel.csv'))}")
    cases = [("available before produced", lambda rows: [r.update(available_from="2027-02-03T18:00:00") for r in rows if r["version_id"] == "F-0202v2"]),
             ("supersedes the wrong pack", lambda rows: [r.update(supersedes="F-0203v1") for r in rows if r["version_id"] == "F-0202v2"]),
             ("opened from a version not yet available", lambda rows: [r.update(opens_from="F-0203v2") for r in rows if r["version_id"] == "F-0203v1"]),
             ("version number skipped", lambda rows: [r.update(version="3") for r in rows if r["version_id"] == "F-0202v2"]),
             ("edge to a version that does not exist", lambda rows: [r.update(supersedes="F-0299v1") for r in rows if r["version_id"] == "F-0202v2"])]
    for name, fn in cases:
        t = _variant(edit_rows=fn)
        try:
            print(f"{name}: {codes(rs.Ledger(t))}")
        except rs.RestatementError as e:
            print(f"{name}: {e}")
        shutil.rmtree(t)
    t = _variant(edit_rows=lambda rows: rows.append(dict(rows[0])))
    try:
        rs.Ledger(t)
    except rs.RestatementError as e:
        print(f"a version listed twice: {e}")
    shutil.rmtree(t)


def consumers():
    print("the five consumers and their rules")
    for c, r in sorted(L.consumers.items()):
        print(f"  {c:<19} {r['rule']:<10} cutoff {r['cutoff'] or '-':<19} {r['purpose']}")
    for c in sorted(L.consumers):
        try:
            ents = L.entitled(c, "PACK-2027-02-03")
            print(f"  {c:<19} PACK-2027-02-03 -> " + ", ".join(e["version_id"] for e in ents))
        except rs.RestatementError as e:
            print(f"  {c:<19} PACK-2027-02-03 -> {e}")


def matrix():
    packs = ["PACK-2027-02-02", "PACK-2027-02-03", "PACK-2027-02-04", "PACK-2027-02-09"]
    print("RETROSPECTIVE (HINDSIGHT) VIEW: answered from the full committed ledger, including later decision rows")
    for at in ("2027-02-03T16:00:00", L.pol["now"]):
        print(f"entitled version of each pack (retrospective), answered at {at}")
        print("  " + f"{'consumer':<19}" + "".join(f"{p[-5:]:<18}" for p in packs))
        for c in sorted(L.consumers):
            cells = []
            for p in packs:
                try:
                    cells.append("+".join(e["version_id"] for e in L.entitled(c, p, at, historical=False)) or "none yet")
                except rs.RestatementError:
                    cells.append("n/a")
            print("  " + f"{c:<19}" + "".join(f"{x:<18}" for x in cells))
    print("")
    print("STRICTLY HISTORICAL (TIME-FILTERED) VIEW: packs, versions and decisions filtered to available_from / recorded_at <= query time")
    for at in ("2027-02-03T16:00:00", "2027-02-03T18:30:00", L.pol["now"]):
        print(f"entitled version of each pack (historical), answered at {at}")
        print("  " + f"{'consumer':<19}" + "".join(f"{p[-5:]:<18}" for p in packs))
        for c in sorted(L.consumers):
            cells = []
            for p in packs:
                try:
                    cells.append("+".join(e["version_id"] for e in L.entitled(c, p, at, historical=True)) or "none yet")
                except rs.RestatementError:
                    cells.append("unknown/not-yet")
            print("  " + f"{c:<19}" + "".join(f"{x:<18}" for x in cells))


def opening():
    print("walk identity: opening level + movement = closing level, by version")
    for v in ("F-0202v1", "F-0202v2", "F-0203v1", "F-0203v2", "F-0204v1"):
        r = L.rows[v]
        op = L.total(r["opens_from"], 0)
        print(f"  {v:<9} opens from {r['opens_from']:<9} opening {fmt(op, 2):>14} movement {sg(L.total(v, 1)):>11} closing {fmt(L.total(v, 0), 2):>14}  identity {op + L.total(v, 1) == L.total(v, 0)}")
    print("the 3 February pack published on the morning of the 3rd and the one re-issued that evening, by segment (opening, movement, closing)")
    for v in ("F-0203v1", "F-0203v2"):
        r = L.rows[v]
        print(f"  {v}: " + "; ".join(f"{s} {fmt(L.vals[r['opens_from']][s][0], 0)}/{sg(L.vals[v][s][1], 0)}/{fmt(L.vals[v][s][0], 0)}" for s in ("DEP-SIGHT", "DEP-TERM")))


def propagate():
    print("forward from the superseded 2 February pack F-0202v1 in the committed (prompt) ledger")
    for p in L.propagate("F-0202v1"):
        print(f"  {p['business_date']} {p['version']:<9} {p['kind']:<9} opening changed {p['opening_changed']!s:<5} closing changed {p['closing_changed']}")
    print("the same question in the late-discovery ledger, where three more packs were built on the superseded close")
    for p in LATE.propagate("F-0202v1"):
        print(f"  {p['business_date']} {p['version']:<9} {p['kind']:<9} opening changed {p['opening_changed']!s:<5} closing changed {p['closing_changed']}")


def anchors():
    print("walks touched by the error of 2 February in the late ledger as the anchoring pattern changes")
    for name, anchored in (("as committed (3 February rolled, 5 February anchored)", {"F-0203v1": "N", "F-0204v1": "N", "F-0205v1": "Y"}),
                           ("every pack anchored", {"F-0203v1": "Y", "F-0204v1": "Y", "F-0205v1": "Y"}),
                           ("3 February anchored", {"F-0203v1": "Y", "F-0204v1": "N", "F-0205v1": "Y"}),
                           ("nothing anchored before 8 February", {"F-0203v1": "N", "F-0204v1": "N", "F-0205v1": "N"})):
        t = _variant(edit_rows=lambda rows: [r.update(anchored=anchored[r["version_id"]]) for r in rows if r["version_id"] in anchored],
                     base="packs_late.csv", values="values_late.csv", decisions="decisions_late.csv")
        e = rs.Ledger(t)
        p = e.propagate("F-0202v1")
        print(f"  {name:<56} walks {len(p)}: " + ", ".join(f"{x['business_date'][5:]} {x['kind']}" for x in p))
        shutil.rmtree(t)


def effects():
    for tag, led in (("prompt", L), ("late", LATE)):
        print(f"effect on each walk of RST-001, {tag} ledger (published minus restated)")
        for e in led.restatements()[0]["effects"]:
            print(f"  {e['business_date']} {e['old']} -> {e['new']}  opening {sg(e['d_opening']):>12} closing {sg(e['d_closing']):>12} movement {sg(e['d_movement']):>12}")
    print("by segment, 2 February, published minus restated")
    for s in SEG:
        print(f"  {s:<10} closing {sg(L.vals['F-0202v1'][s][0] - L.vals['F-0202v2'][s][0]):>12} movement {sg(L.vals['F-0202v1'][s][1] - L.vals['F-0202v2'][s][1]):>12}")


def telescope():
    print("sum of the movements over the affected range, published against restated")
    for tag, led, ids in (("prompt", L, ("F-0202", "F-0203")), ("late", LATE, ("F-0202", "F-0203", "F-0204", "F-0205"))):
        old = [f"{i}v1" for i in ids]
        new = [f"{i}v2" for i in ids]
        print(f"  {tag} ledger, walks {ids[0][2:]} to {ids[-1][2:]}")
        for s in SEG:
            a = sum((led.vals[v][s][1] for v in old), F(0))
            b = sum((led.vals[v][s][1] for v in new), F(0))
            print(f"    {s:<10} published {sg(a):>13} restated {sg(b):>13} difference {sg(a - b):>11}")
        a = sum((led.total(v, 1) for v in old), F(0))
        b = sum((led.total(v, 1) for v in new), F(0))
        print(f"    total      published {sg(a):>13} restated {sg(b):>13} difference {sg(a - b):>11}")
    print("the range only telescopes when it runs to the first anchored pack; a range that stops early leaves the whole correction in its last walk")
    print(f"  prompt ledger, 2 February alone: published {sg(L.total('F-0202v1', 1))} restated {sg(L.total('F-0202v2', 1))}")


def both():
    for pack in ("PACK-2027-02-03",):
        print(f"{pack}: both versions with the date each was available")
        for r in L.print_both(pack):
            print(f"  {r['version']:<9} produced {r['produced']} available {r['available']} closing {fmt(r['closing'], 2):>14} movement {sg(r['movement']):>11} hash {r['hash'][:16]}")
            print(f"            supersedes {r['supersedes'] or '-'}; used by {', '.join(f'{c} at {t}' for c, t in r['used_by']) or 'nobody recorded'}; reason: {r['reason'] or 'original publication'}")
    print("by segment, closing level")
    a, b = L.vals["F-0203v1"], L.vals["F-0203v2"]
    for s in SEG:
        print(f"  {s:<10} {fmt(a[s][0], 2):>14} {fmt(b[s][0], 2):>14} {sg(b[s][0] - a[s][0]):>12}")
    print("the same for the 2 February pack")
    for r in L.print_both("PACK-2027-02-02"):
        print(f"  {r['version']:<9} available {r['available']} closing {fmt(r['closing'], 2):>14} movement {sg(r['movement']):>11}")
    rows = L.print_both("PACK-2027-02-03")
    print(f"challenge test: both versions printed {len(rows) == 2}; each carries an availability date {all(r['available'] for r in rows)}; the original is unchanged {L.content_hash('F-0203v1') == L.rows['F-0203v1']['content_hash']}")


def ledger():
    for tag, led in (("prompt", L), ("late", LATE)):
        print(f"restatement ledger, {tag} ledger")
        for r in led.restatements():
            root = r["root"]
            print(f"  {r['id']} root {root['version_id']} replaces {root['supersedes']}; error found {root['detected_at']}; replacement available {root['available_from']}")
            print(f"    reason: {root['reason']}")
            print(f"    closing change by segment: " + "; ".join(f"{s} {sg(d)}" for s, d in r["by_segment"].items() if d) + f"; total {sg(sum(r['by_segment'].values(), F(0)))}")
            print(f"    versions issued: {', '.join(v['version_id'] + ' (' + v['cause'] + ')' for v in r['versions'])}")
            print(f"    walks affected: {r['range'][0]} to {r['range'][1]}, {len(r['effects'])} walk(s)")
            lag = (r["versions"][0]["available_from"] > root["detected_at"])
            print(f"    detection to availability: {root['detected_at']} to {root['available_from']}: replacement after detection {lag}")
        txt = json.dumps([[r["id"], r["root"]["version_id"], [v["version_id"] for v in r["versions"]]] for r in led.restatements()], sort_keys=True)
        print(f"  ledger digest {hashlib.sha256(txt.encode()).hexdigest()[:16]}")


def notify():
    for tag, led in (("prompt", L), ("late", LATE)):
        print(f"consumers who used a superseded version, {tag} ledger")
        for n in led.notify():
            act = "RESUBMIT: entitled to the newer version" if n["must_be_told"] else "no action: entitled to what it used"
            print(f"  {n['consumer']:<19} {n['pack_id']} used {n['used']} at {n['decided']}; head {n['head']}; {act}")


def clock():
    print("business time against observation time for the 3 February pack, prompt ledger")
    for at, why in L.clock_points("2027-02-03"):
        v = L.known_at("2027-02-03", at)
        print(f"  known at {at} ({why:<26}) head {v['version_id']:<9} closing {fmt(L.total(v['version_id'], 0), 2):>14} movement {sg(L.total(v['version_id'], 1)):>10}")
    e1, e2 = L.explanation("F-0203v1"), L.explanation("F-0203v2")
    print("contemporaneous explanation of the 3 February walk (what the committee saw at 15:00)")
    print(f"  opening {fmt(e1['opening'], 2)} from {e1['opening_version']}; movement {sg(e1['movement'])}; closing {fmt(e1['closing'], 2)}")
    print("restated explanation of the same walk")
    print(f"  opening {fmt(e2['opening'], 2)} from {e2['opening_version']}; movement {sg(e2['movement'])}; closing {fmt(e2['closing'], 2)}")
    print(f"did today's risk change again? level {sg(e2['closing'] - e1['closing'])}; movement {sg(e2['movement'] - e1['movement'])}; movement by segment unchanged: {e1['by_segment'] == e2['by_segment']}")
    print("the movement of 3 February computed with a clock for each pack: closing of the 3rd as known at the first time less closing of the 2nd as known at the second time")
    for t3, t2, tag in (("2027-02-03T15:00:00", "2027-02-03T15:00:00", "one clock, 15:00 on 3 February"),
                        (L.pol["now"], L.pol["now"], "one clock, now"),
                        ("2027-02-03T15:00:00", L.pol["now"], "two clocks: the 3rd as seen at 15:00, the 2nd as known now"),
                        (L.pol["now"], "2027-02-03T15:00:00", "two clocks: the 3rd as known now, the 2nd as seen at 15:00")):
        v3, v2 = L.known_at("2027-02-03", t3), L.known_at("2027-02-02", t2)
        print(f"  {tag:<64} {v3['version_id']} {fmt(L.total(v3['version_id'], 0), 2)} less {v2['version_id']} {fmt(L.total(v2['version_id'], 0), 2)} = {sg(L.total(v3['version_id'], 0) - L.total(v2['version_id'], 0))}")
    print("the same experiment in two other settings")
    for name, edit in (("mutual society, every pack rebuilt from source", lambda rows: [r.update(anchored="Y") for r in rows]),
                       ("late discovery, three packs built on the error", None)):
        if edit:
            t = _variant(edit_rows=edit)
            led = rs.Ledger(t)
        else:
            t, led = None, LATE
        p = led.propagate("F-0202v1")
        print(f"  {name}: walks touched {len(p)} ({', '.join(x['business_date'][5:] + ' ' + x['kind'] for x in p)})")
        if t:
            shutil.rmtree(t)


def repair():
    t = rs.Ledger(D19, "packs_missing_edge.csv")
    print("symptom: the repaired ledger of 3 February has no supersedes edge on the reissued pack")
    for code, msg in t.validate():
        print(f"  {code}: {msg}")
    for c in ("SUPERVISORY-RETURN", "FINANCE-LEDGER"):
        try:
            print(f"  {c} -> {[e['version_id'] for e in t.entitled(c, 'PACK-2027-02-03')]}")
        except rs.AmbiguousHead as e:
            print(f"  {c} -> AMBIGUOUS: {e}")
    print(f"suggested repair: {t.suggest_edges()}")
    sug = t.suggest_edges()
    tmp = _variant(base="packs_missing_edge.csv", edit_rows=lambda rows: [r.update(supersedes=o) for r in rows for n, o in sug if r["version_id"] == n])
    fixed = rs.Ledger(tmp)
    print(f"after adding the edge: validation {', '.join(c for c, _ in fixed.validate()) or 'clean'}; head {fixed.head('PACK-2027-02-03')['version_id']}")
    print(f"content hashes unchanged by the repair: {all(fixed.content_hash(v) == L.content_hash(v) for v in L.order)}")
    shutil.rmtree(tmp)
    p = rs.Ledger(D19, "packs_parallel.csv", "values_parallel.csv")
    print(f"same symptom, different cause: two versions of one pack id and no edge, but perimeters {sorted({r['perimeter'] for r in p.rows.values()})}")
    print(f"  validation {', '.join(c for c, _ in p.validate()) or 'clean'}; suggested edges {p.suggest_edges() or 'none'}; heads {[(per, [h['version_id'] for h in p.heads('PACK-2027-01-28', per)]) for per in ('GROUP', 'ENTITY-SOUTH')]}")
    print("the wrong repair: choosing the head by production time without an edge hides the fault")
    hs = sorted(t.heads("PACK-2027-02-03"), key=lambda r: r["produced_at"])
    print(f"  newest by production time {hs[-1]['version_id']}; the ledger would still list {len(hs)} heads and the original would look current to any reader of the edges")


def oracle():
    import subprocess
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch19_oracle.py"), "--check"], capture_output=True, text=True)
    print(p.stdout.rstrip())
    print(f"exit code {p.returncode}")


def research():
    r = json.loads((D19 / "research_lead.json").read_text())
    print(f"research lead record, opened {r['opened_on']}")
    print(f"  web page: {r['page']['url']}")
    print(f"    published {r['page']['published']}; status wording: '{r['page']['status_wording']}'")
    print(f"  document: {r['document']['url']}")
    print(f"    {r['document']['type']}, {r['document']['pages']} pages, issued {r['document']['issued']}, comments due {r['document']['comments_due']}; sha256 {r['document']['sha256'][:16]}")
    opened = date.fromisoformat(r["opened_on"])
    due = date.fromisoformat(r["document"]["comments_due"])
    pub = date.fromisoformat(r["page"]["published"])
    print(f"  days from publication to the comment deadline {(due - pub).days}; days left when opened {(due - opened).days}; status on the day opened: proposal, not in force")
    print("  search of the extracted text: " + "; ".join(f"'{k}' {v}" for k, v in sorted(r["search_terms_in_extracted_text"].items())))
    print("  what the text touches, and the ledger field that answers it")
    for x in r["touches"]:
        print(f"    paragraph {x['proposed_paragraph']}: {x['topic']} -> {x['ledger_field']}")
    print("  not found: " + "; ".join(r["not_found"]))
    print("  not established: " + "; ".join(r["not_established"]))
    fields = set(rs.Ledger(D19).rows["F-0202v2"])
    need = {"version", "supersedes", "available_from", "content_hash", "opens_from"}
    print(f"  ledger fields named above that the committed ledger already carries: {sorted(need & fields)}; missing: {sorted(need - fields) or 'none'}")


def _chain(n, anchors, k, delay):
    """A generic chain of k+1+delay packs; pack k is corrected after the delay later packs were built on its error."""
    n = k + 1 + delay
    t = Path(tempfile.mkdtemp())
    for f in ("consumers.csv", "policy.json", "decisions.csv"):
        shutil.copy(D19 / f, t / f)
    rows, vals = [], []
    cols = list(csv.DictReader(open(D19 / "packs.csv")).fieldnames)
    for i in range(n):
        d = f"2027-03-{i + 1:02d}"
        opens = f"G-{i - 1:02d}v1" if i else ""
        rows.append({c: "" for c in cols} | {"version_id": f"G-{i:02d}v1", "pack_id": f"PACK-{d}", "perimeter": "GROUP", "business_date": d, "version": "1",
                                              "produced_at": f"{d}T10:00:00", "available_from": f"{d}T10:00:00", "opens_from": opens, "anchored": "Y" if anchors(i) else "N", "content_hash": "x"})
        vals.append({"version_id": f"G-{i:02d}v1", "segment": "DEP-SIGHT", "closing": "0", "movement": "0"})
    rows.append({c: "" for c in cols} | {"version_id": f"G-{k:02d}v2", "pack_id": f"PACK-2027-03-{k + 1:02d}", "perimeter": "GROUP", "business_date": f"2027-03-{k + 1:02d}", "version": "2",
                                          "supersedes": f"G-{k:02d}v1", "produced_at": f"2027-03-{k + delay + 1:02d}T18:00:00", "available_from": f"2027-03-{k + delay + 1:02d}T18:00:00",
                                          "opens_from": rows[k]["opens_from"], "anchored": rows[k]["anchored"], "restatement_id": "RST-X", "cause": "ROOT", "content_hash": "x"})
    vals.append({"version_id": f"G-{k:02d}v2", "segment": "DEP-SIGHT", "closing": "1", "movement": "1"})
    with open(t / "packs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with open(t / "values.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["version_id", "segment", "closing", "movement"], lineterminator="\n")
        w.writeheader()
        w.writerows(vals)
    return t, rows


def practicum():
    print("research practicum: how far does a one-day correction travel? generic chains of consecutive packs away from the committed history")
    spec = importlib.util.spec_from_file_location("o19", ROOT / "tools" / "derive_ch19_oracle.py")
    O = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(O)
    patterns = {"every pack anchored": lambda i: True, "anchored every third pack": lambda i: i % 3 == 2, "anchored every fifth pack": lambda i: i % 5 == 4,
                "never anchored": lambda i: False}
    print("  walks touched when the third pack is corrected after d later packs were built on it (engine; oracle agrees)")
    print("  " + f"{'pattern':<28}" + "".join(f"d={d:<6}" for d in range(0, 6)))
    agree = total = 0
    for name, fn in patterns.items():
        cells = []
        for d in range(0, 6):
            t, rows = _chain(0, fn, 2, d)
            e = rs.Ledger(t)
            eng = [(x["business_date"], x["version"]) for x in e.propagate("G-02v1")]
            orc = [(a, b) for a, b, _ in O.affected([dict(r) for r in rows], "G-02v1")]
            cells.append(f"{len(eng)}{'' if eng == orc else '!'}")
            agree += eng == orc
            total += 1
            shutil.rmtree(t)
        print("  " + f"{name:<28}" + "".join(f"{c:<8}" for c in cells))
    print(f"  cells where the engine and the oracle give the same walks: {agree} of {total}")
    print("  a corrected pack that is itself anchored still sends its error to the next walk's opening:")
    t, rows = _chain(0, lambda i: i == 2, 2, 3)
    e = rs.Ledger(t)
    print("   " + ", ".join(f"{x['business_date'][5:]} {x['kind']}" for x in e.propagate("G-02v1")))
    shutil.rmtree(t)
    print("  the same corrected pack at different positions in a chain anchored every third pack, d = 4")
    for k in range(0, 6):
        t, rows = _chain(0, patterns["anchored every third pack"], k, 4)
        e = rs.Ledger(t)
        p = e.propagate(f"G-{k:02d}v1")
        print(f"    corrected pack {k + 1}: walks {len(p)}: " + ", ".join(f"{x['business_date'][5:]} {x['kind']}" for x in p))
        shutil.rmtree(t)


def _rewrite(folder, name, rows):
    with open(folder / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _try(fn):
    try:
        return fn()
    except rs.RestatementError as e:
        return f"refused: {e}"


def key_answers():
    print("key-answers: the items of the exercises, with inputs that differ from the committed history")
    print("G1 heads of the 2 and 9 February packs at four further moments")
    for at in ("2027-02-02T15:00:00", "2027-02-03T18:30:00", "2027-02-10T08:00:00", "2027-02-10T08:30:00"):
        cells = []
        for pid in ("PACK-2027-02-02", "PACK-2027-02-09"):
            h = L.heads(pid, at=at)
            cells.append(f"{pid[-5:]} " + (", ".join(x["version_id"] for x in h) or "no version yet"))
        print(f"  at {at}: " + "; ".join(cells))
    print("G2 entitlements for the 9 February pack, at 08:00 on 10 February and at policy time 'now'")
    for at in ("2027-02-10T08:00:00", L.pol["now"]):
        for c in sorted(L.consumers):
            r = _try(lambda: ", ".join(e["version_id"] for e in L.entitled(c, "PACK-2027-02-09", at)))
            print(f"  {at[5:16]} {c:<19} {r}")
    print("G3 three further faults and the codes they raise")
    cases = [("F-0203v2 opens from the superseded F-0202v1", lambda rows: [r.update(opens_from="F-0202v1") for r in rows if r["version_id"] == "F-0203v2"]),
             ("F-0209v2 dated available at 09:00 on 9 February", lambda rows: [r.update(produced_at="2027-02-09T09:00:00", available_from="2027-02-09T09:00:00") for r in rows if r["version_id"] == "F-0209v2"]),
             ("the recorded hash of F-0210v1 retyped with one character changed", lambda rows: [r.update(content_hash=("1" if r["content_hash"][0] == "0" else "0") + r["content_hash"][1:]) for r in rows if r["version_id"] == "F-0210v1"])]
    for name, fn in cases:
        t = _variant(edit_rows=fn)
        print(f"  {name}: " + (", ".join(sorted({c for c, _ in rs.Ledger(t).validate()})) or "clean"))
        shutil.rmtree(t)
    print("G4 the walk identity for six further versions (totals)")
    for v in ("F-0204v1", "F-0205v1", "F-0208v1", "F-0209v1", "F-0209v2", "F-0210v1"):
        r = L.rows[v]
        op = L.total(r["opens_from"], 0)
        print(f"  {v} opens from {r['opens_from']} opening {fmt(op, 2)} movement {sg(L.total(v, 1))} closing {fmt(L.total(v, 0), 2)} identity {op + L.total(v, 1) == L.total(v, 0)}")
    print("G5 a three-day chain: day 1 corrected by +50, day 2 rolled, day 3 anchored; published movements 10, -20, 30")
    pub = [F(10), F(-20), F(30)]
    res = [F(10) + 50, F(-20), F(30) - 50]
    print(f"  restated movements {', '.join(sg(x, 0) for x in res)}; differences {', '.join(sg(b - a, 0) for a, b in zip(pub, res))}; sum published {sg(sum(pub), 0)} restated {sg(sum(res), 0)}")
    print(f"  the same chain with day 3 rolled as well: restated movements {sg(F(60), 0)}, {sg(F(-20), 0)}, {sg(F(30), 0)}; sum {sg(F(70), 0)} against {sg(sum(pub), 0)}")
    print("A1 forward from F-0209v1, as committed and with F-0209v2 released at 11:00 after F-0210v1 had opened from F-0209v1")
    print("  as committed: " + ", ".join(f"{x['business_date'][5:]} {x['version']} {x['kind']}" for x in L.propagate("F-0209v1")))
    t = _variant(edit_rows=lambda rows: [r.update(produced_at="2027-02-10T11:00:00", available_from="2027-02-10T11:00:00") if r["version_id"] == "F-0209v2" else
                                         (r.update(opens_from="F-0209v1") if r["version_id"] == "F-0210v1" else None) for r in rows])
    e = rs.Ledger(t)
    print("  changed: " + ", ".join(f"{x['business_date'][5:]} {x['version']} {x['kind']}" for x in e.propagate("F-0209v1")))
    print("  validation of the changed ledger: " + (", ".join(sorted({c for c, _ in e.validate()})) or "clean"))
    shutil.rmtree(t)
    print("A2 RST-002: effect on each walk (published minus restated) and the closing change by segment")
    r2 = L.restatements()[1]
    for x in r2["effects"]:
        print(f"  {x['business_date']} {x['old']} -> {x['new']} opening {sg(x['d_opening'])} closing {sg(x['d_closing'])} movement {sg(x['d_movement'])}")
    print("  " + "; ".join(f"{s} {sg(d)}" for s, d in r2["by_segment"].items()))
    print("A3 notices when three further decisions are recorded")
    t = _variant()
    dec = list(csv.DictReader(open(D19 / "decisions.csv")))
    dec += [{"consumer": "FINANCE-LEDGER", "pack_id": "PACK-2027-02-02", "decision_time": "2027-02-03T11:00:00", "version_used": "F-0202v1"},
            {"consumer": "MODEL-BACKTEST", "pack_id": "PACK-2027-02-03", "decision_time": "2027-02-04T09:00:00", "version_used": "F-0203v1"},
            {"consumer": "INTERNAL-AUDIT", "pack_id": "PACK-2027-02-02", "decision_time": "2027-02-03T14:00:00", "version_used": "F-0202v1"}]
    _rewrite(t, "decisions.csv", dec)
    for n in rs.Ledger(t).notify():
        act = "MUST BE TOLD" if n["must_be_told"] else "no action"
        print(f"  {n['consumer']:<19} {n['pack_id']} used {n['used']}; entitled {'+'.join(n['entitled'])}; {act}")
    shutil.rmtree(t)
    print("A4 the clock for the 9 February pack, and the movement of 10 February with a clock for each pack")
    for at, why in L.clock_points("2027-02-09"):
        v = L.known_at("2027-02-09", at)
        print(f"  known at {at} ({why}): head {v['version_id']} closing {fmt(L.total(v['version_id'], 0), 2)}")
    v10 = L.rows["F-0210v1"]
    for at, tag in (("2027-02-10T08:00:00", "the 9th as known at 08:00"), (L.pol["now"], "the 9th as known now")):
        v9 = L.known_at("2027-02-09", at)
        print(f"  F-0210v1 {fmt(L.total('F-0210v1', 0), 2)} less {v9['version_id']} {fmt(L.total(v9['version_id'], 0), 2)} = {sg(L.total('F-0210v1', 0) - L.total(v9['version_id'], 0))} ({tag}); recorded movement {sg(L.total('F-0210v1', 1))}; opens from {v10['opens_from']}")
    print("A5 the 9 February reissue without its supersedes edge, and with its version number also mistyped as 3")
    for name, fn in (("edge missing", lambda rows: [r.update(supersedes="") for r in rows if r["version_id"] == "F-0209v2"]),
                     ("edge missing and version 3", lambda rows: [r.update(supersedes="", version="3") for r in rows if r["version_id"] == "F-0209v2"])):
        t = _variant(edit_rows=fn)
        e = rs.Ledger(t)
        print(f"  {name}: codes {', '.join(sorted({c for c, _ in e.validate()}))}; suggested edges {e.suggest_edges() or 'none'}; "
              f"supervisory return -> {_try(lambda: e.entitled('SUPERVISORY-RETURN', 'PACK-2027-02-09')[0]['version_id'])}")
        shutil.rmtree(t)
    print("A6 the practicum extended: anchored every second pack and every fifth pack, both starting with the first; third pack corrected")
    spec = importlib.util.spec_from_file_location("o19", ROOT / "tools" / "derive_ch19_oracle.py")
    O = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(O)
    for name, fn in (("anchored packs 1, 3, 5, ...", lambda i: i % 2 == 0), ("anchored packs 1, 6, 11, ...", lambda i: i % 5 == 0)):
        cells, agree = [], 0
        for d in range(0, 6):
            t, rows = _chain(0, fn, 2, d)
            eng = [(x["business_date"], x["version"]) for x in rs.Ledger(t).propagate("G-02v1")]
            orc = [(a, b) for a, b, _ in O.affected([dict(r) for r in rows], "G-02v1")]
            cells.append(str(len(eng)))
            agree += eng == orc
            shutil.rmtree(t)
        print(f"  {name:<28} d=0..5: {' '.join(cells)}; oracle agrees in {agree} of 6")
    print("A7 both versions of the 9 February pack with the dates each was available")
    for r in L.print_both("PACK-2027-02-09"):
        print(f"  {r['version']} available {r['available']} closing {fmt(r['closing'], 2)} movement {sg(r['movement'])} hash {r['hash'][:16]}; used by "
              f"{', '.join(f'{c} at {t_}' for c, t_ in r['used_by']) or 'nobody recorded'}")
    print("blind retest: the late-discovery ledger with 4 February anchored instead of 5 February, and the supervisory return filed on the head at 08:00 on 10 February")
    t = _variant(edit_rows=lambda rows: [r.update(anchored={"F-0204v1": "Y", "F-0204v2": "Y", "F-0205v1": "N", "F-0205v2": "N"}.get(r["version_id"], r["anchored"])) for r in rows],
                 base="packs_late.csv", values="values_late.csv", decisions="decisions_late.csv")
    cons = list(csv.DictReader(open(D19 / "consumers.csv")))
    for c in cons:
        if c["consumer"] == "SUPERVISORY-RETURN":
            c.update(rule="LATEST_AT", cutoff="2027-02-10T08:00:00")
    _rewrite(t, "consumers.csv", cons)
    e = rs.Ledger(t)
    p = e.propagate("F-0202v1")
    print(f"  walks touched {len(p)}: " + ", ".join(f"{x['business_date'][5:]} {x['kind']}" for x in p))
    for n in e.notify():
        print(f"  {n['consumer']:<19} {n['pack_id']} used {n['used']}; entitled {'+'.join(n['entitled'])}; {'MUST BE TOLD' if n['must_be_told'] else 'no action'}")
    shutil.rmtree(t)


PROBES = {k: v for k, v in globals().items() if k in "morning immutable graph heads validate consumers matrix opening propagate anchors effects telescope both ledger notify clock repair oracle research practicum".split()}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in list(PROBES) + ["key-answers"]:
        print(__doc__)
        sys.exit(2)
    (key_answers if sys.argv[1] == "key-answers" else PROBES[sys.argv[1]])()
