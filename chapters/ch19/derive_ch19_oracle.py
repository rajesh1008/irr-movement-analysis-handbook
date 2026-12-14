#!/usr/bin/env python3
"""Derive the Chapter 19 oracle independently of src/irr_walk/restatement.py.

Reads the pack, value, decision and consumer files directly. Heads come from a set difference over supersedes edges, the
affected walks from a breadth-first search over opens_from edges that stops at anchored packs, the walk effects from the
direct formula (closing of the version used as opening minus closing of the head of that pack), and the content hashes from
hashlib. The check also drops each supersedes edge of the committed ledger in turn and requires the engine to report a
multiple-heads problem exactly when the oracle sees two heads.
Usage: python3 tools/derive_ch19_oracle.py [--check]
"""
import csv
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch19"
SEG = ["BOND-HTM", "DEP-SIGHT", "DEP-TERM", "MTG-FIXED", "SME-LOAN"]


def load(packs, values, decisions="decisions.csv"):
    rows = list(csv.DictReader(open(D / packs)))
    vals = {}
    for r in csv.DictReader(open(D / values)):
        vals.setdefault(r["version_id"], {})[r["segment"]] = (F(r["closing"]), F(r["movement"]))
    dec = list(csv.DictReader(open(D / decisions)))
    return rows, vals, dec


def canon_hash(v):
    lines = []
    for s, (c, m) in v.items():
        cells = []
        for x in (s, str(c), str(m)):
            try:
                f = F(x)
                cells.append(str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}")
            except (ValueError, ZeroDivisionError):
                cells.append(x)
        lines.append("|".join(cells))
    return hashlib.sha256(("\n".join(sorted(lines)) + "\n").encode()).hexdigest()


def heads_of(rows, pack, per="GROUP", at=None):
    mine = [r for r in rows if r["pack_id"] == pack and r["perimeter"] == per and (at is None or r["available_from"] <= at)]
    dead = {r["supersedes"] for r in rows if r["supersedes"] and (at is None or r["available_from"] <= at)}
    return sorted(r["version_id"] for r in mine if r["version_id"] not in dead)


def tot(vals, vid, i):
    return sum(v[i] for v in vals[vid].values())


def affected(rows, root):
    by = {r["version_id"]: r for r in rows}
    out = [(by[root]["business_date"], root, "ROOT")]
    queue = [root]
    while queue:
        cur = queue.pop(0)
        for r in sorted(rows, key=lambda r: r["version_id"]):
            if r["opens_from"] == cur and not r["supersedes"]:
                kind = "ANCHORED" if r["anchored"] == "Y" else "ROLLED"
                out.append((r["business_date"], r["version_id"], kind))
                if kind == "ROLLED":
                    queue.append(r["version_id"])
    return sorted(out)


def effects(rows, vals, rid):
    out = []
    by = {r["version_id"]: r for r in rows}
    for r in rows:
        if r["supersedes"] or r["restatement_id"]:
            continue
        hs = heads_of(rows, r["pack_id"], r["perimeter"])
        if len(hs) != 1 or hs[0] == r["version_id"] or by[hs[0]]["restatement_id"] != rid:
            continue
        h = by[hs[0]]
        used = tot(vals, r["opens_from"], 0) if r["opens_from"] else F(0)
        corr = tot(vals, h["opens_from"], 0) if h["opens_from"] else F(0)
        out.append([r["business_date"], r["version_id"], h["version_id"], str(used - corr), str(tot(vals, r["version_id"], 0) - tot(vals, h["version_id"], 0)),
                    str(tot(vals, r["version_id"], 1) - tot(vals, h["version_id"], 1))])
    return sorted(out)


def derive():
    out = {}
    for tag, (p, v, d) in {"prompt": ("packs.csv", "values.csv", "decisions.csv"), "late": ("packs_late.csv", "values_late.csv", "decisions_late.csv")}.items():
        rows, vals, dec = load(p, v, d)
        o = {"hash_ok": all(canon_hash(vals[r["version_id"]]) == r["content_hash"] for r in rows)}
        o["heads"] = {pk: heads_of(rows, pk) for pk in sorted({r["pack_id"] for r in rows})}
        o["affected_from_root"] = [list(x) for x in affected(rows, "F-0202v1")]
        o["effects"] = {rid: effects(rows, vals, rid) for rid in ("RST-001", "RST-002")}
        used = {x["version_used"] for x in dec}
        dead = {r["supersedes"] for r in rows if r["supersedes"]}
        o["must_resubmit"] = sorted([x["consumer"], x["pack_id"]] for x in dec if x["version_used"] in dead and x["consumer"] == "SUPERVISORY-RETURN")
        o["used_superseded"] = sorted([x["consumer"], x["pack_id"], x["version_used"]] for x in dec if x["version_used"] in dead)
        out[tag] = o
    rows, vals, dec = load("packs_missing_edge.csv", "values.csv")
    out["missing_edge_heads"] = {pk: h for pk, h in ((pk, heads_of(rows, pk)) for pk in sorted({r["pack_id"] for r in rows})) if len(h) != 1}
    rows, vals, dec = load("packs.csv", "values.csv")
    out["as_of"] = {at: heads_of(rows, "PACK-2027-02-03", at=at) for at in ("2027-02-03T10:00:00", "2027-02-03T12:00:00", "2027-02-03T18:31:00", "2027-02-10T12:00:00")}
    return out


def main():
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n")
        print("wrote data/ch19/oracle.json")
        return 0
    stored = json.loads((D / "oracle.json").read_text())
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import restatement as rs
    eng = True
    for tag, (p, v, d) in {"prompt": ("packs.csv", "values.csv", "decisions.csv"), "late": ("packs_late.csv", "values_late.csv", "decisions_late.csv")}.items():
        L = rs.Ledger(D, p, v, d)
        o = fresh[tag]
        same = not L.validate() and o["hash_ok"]
        same &= {pk: [h["version_id"] for h in L.heads(pk)] for pk in o["heads"]} == o["heads"]
        same &= [[x["business_date"], x["version"], x["kind"]] for x in L.propagate("F-0202v1")] == o["affected_from_root"]
        for rest in L.restatements():
            got = [[e["business_date"], e["old"], e["new"], str(e["d_opening"]), str(e["d_closing"]), str(e["d_movement"])] for e in rest["effects"]]
            same &= got == o["effects"][rest["id"]]
        same &= sorted([n["consumer"], n["pack_id"], n["used"]] for n in L.notify()) == o["used_superseded"]
        same &= sorted([n["consumer"], n["pack_id"]] for n in L.notify() if n["must_be_told"] and n["consumer"] == "SUPERVISORY-RETURN") == o["must_resubmit"]
        eng &= same
        print(f"  scenario {tag}: validation clean, heads, propagation, walk effects and notifications equal the oracle: {same}")
    L = rs.Ledger(D, "packs_missing_edge.csv")
    same = {pk: [h["version_id"] for h in L.heads(pk)] for pk in fresh["missing_edge_heads"]} == fresh["missing_edge_heads"] and any(c == "MULTIPLE-HEADS" for c, _ in L.validate())
    eng &= same
    print(f"  missing edge: multiple heads found by both: {same}")
    n_ok = n = 0
    rows, vals, dec = load("packs.csv", "values.csv")
    import tempfile
    for r in rows:
        if not r["supersedes"]:
            continue
        mod = [dict(x, supersedes="" if x["version_id"] == r["version_id"] else x["supersedes"]) for x in rows]
        t = Path(tempfile.mkdtemp())
        for f in ("values.csv", "consumers.csv", "decisions.csv", "policy.json"):
            (t / f).write_text((D / f).read_text())
        with open(t / "packs.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(mod)
        e = rs.Ledger(t, "packs.csv", "values.csv")
        multi = sorted(x[1] for x in e.validate() if x[0] == "MULTIPLE-HEADS")
        want = sorted(pk for pk in {x["pack_id"] for x in mod} if len(heads_of(mod, pk)) > 1)
        n += 1
        n_ok += all(any(pk in m for m in multi) for pk in want) and len(multi) == len(want)
    eng &= n_ok == n
    print(f"  dropping each of the {n} supersedes edges in turn: engine and oracle agree on the multiple heads in {n_ok} of {n} mutations")
    L = rs.Ledger(D)
    same = all([h["version_id"] for h in L.heads("PACK-2027-02-03", at=at)] == v for at, v in fresh["as_of"].items())
    eng &= same
    print(f"  heads as of four knowledge times: {same}")
    ok = ok and eng
    print(f"CH19 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
