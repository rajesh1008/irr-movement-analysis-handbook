"""Chapter 19: data revision and restatement (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A daily pack version is immutable. A correction never edits it: it adds a new version of the same pack whose supersedes edge
points at the version it replaces. A second kind of edge, opens_from, links each pack to the version whose closing level it used
as its opening. Together the edges form a directed graph. The head of a pack is its version that nothing supersedes; the
consumer rules decide which version each consumer is entitled to (the version in front of it when it decided, the original, the
latest, the latest at a cutoff, or both). A restatement ledger records the root correction, the consequential versions that
follow from the opens_from edges, the walks whose opening or closing level changed, and the consumers who used a version that
has since been superseded. Times are ISO strings in one zone, compared as text. Synthetic throughout.
"""
from __future__ import annotations

import csv
import json
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl
from . import counterfactual as cf

fmt = bl.fmt
SEG = ["BOND-HTM", "DEP-SIGHT", "DEP-TERM", "MTG-FIXED", "SME-LOAN"]


class RestatementError(ValueError):
    """The request or the data is not valid."""


class AmbiguousHead(RestatementError):
    """A pack has more than one head, so 'the latest version' has no single answer."""


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Ledger:
    def __init__(self, folder, packs="packs.csv", values="values.csv", decisions=None):
        self.folder = Path(folder)
        if decisions is None:
            decisions = "decisions_parallel.csv" if (packs == "packs_parallel.csv" and (self.folder / "decisions_parallel.csv").exists()) else "decisions.csv"
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.rows = {}
        self.order = []
        self._load_issues = []
        for r in _csv(self.folder / packs):
            if r["version_id"] in self.rows:
                raise RestatementError(f"duplicate version {r['version_id']}")
            self.rows[r["version_id"]] = r
            self.order.append(r["version_id"])

        # Validate composite keys (version_id, segment) before building values dict; never let a later row silently overwrite.
        self.raw_values = _csv(self.folder / values)
        self.vals = {}
        seen_val_keys = {}
        for idx, r in enumerate(self.raw_values, start=1):
            key = (r["version_id"], r["segment"])
            pair = (F(r["closing"]), F(r["movement"]))
            if key in seen_val_keys:
                self._load_issues.append(
                    ("DUPLICATE-VALUE", f"{key[0]} {key[1]}: conflicting duplicate value row {idx} (kept first-seen record)")
                )
                continue
            seen_val_keys[key] = pair
            self.vals.setdefault(key[0], {})[key[1]] = pair

        # Validate consumer uniqueness before building consumers dict.
        self.raw_consumers = _csv(self.folder / "consumers.csv")
        self.consumers = {}
        for idx, r in enumerate(self.raw_consumers, start=1):
            cid = r["consumer"]
            if cid in self.consumers:
                self._load_issues.append(
                    ("DUPLICATE-CONSUMER", f"{cid}: duplicate consumer definition on row {idx} (kept first-seen record)")
                )
                continue
            self.consumers[cid] = r

        # Normalise decision records with stable ID, perimeter, source_version, observed use, event time and recorded_at.
        self.decisions = []
        for idx, r in enumerate(_csv(self.folder / decisions), start=1):
            d = dict(r)
            d.setdefault("decision_id", f"DEC-AUTO-{idx:03d}")
            if not d["decision_id"]:
                d["decision_id"] = f"DEC-AUTO-{idx:03d}"
            d.setdefault("perimeter", "GROUP")
            if not d["perimeter"]:
                d["perimeter"] = "GROUP"
            d.setdefault("source_version", d["version_used"])
            if not d["source_version"]:
                d["source_version"] = d["version_used"]
            d.setdefault("recorded_at", d["decision_time"])
            if not d["recorded_at"]:
                d["recorded_at"] = d["decision_time"]
            self.decisions.append(d)

    # ------------------------------------------------------------------ basics
    def content_hash(self, vid):
        rows = [[s, str(c), str(m)] for s, (c, m) in self.vals[vid].items()]
        return cf.sha(cf.canon_rows(rows))

    def total(self, vid, which=0):
        return sum((v[which] for v in self.vals[vid].values()), F(0))

    def superseded(self):
        return {r["supersedes"] for r in self.rows.values() if r["supersedes"]}

    def packs(self):
        return sorted({(r["pack_id"], r["perimeter"]) for r in self.rows.values()})

    def versions_of(self, pack_id, perimeter="GROUP"):
        return sorted((r for r in self.rows.values() if r["pack_id"] == pack_id and r["perimeter"] == perimeter), key=lambda r: int(r["version"]))

    def heads(self, pack_id, perimeter="GROUP", at=None):
        sup = {r["supersedes"] for r in self.rows.values() if r["supersedes"] and (at is None or r["available_from"] <= at)}
        return [r for r in self.versions_of(pack_id, perimeter) if r["version_id"] not in sup and (at is None or r["available_from"] <= at)]

    def head(self, pack_id, perimeter="GROUP", at=None):
        h = self.heads(pack_id, perimeter, at)
        if not h:
            raise RestatementError(f"no version of {pack_id} is available at {at}")
        if len(h) > 1:
            raise AmbiguousHead(f"{pack_id} has {len(h)} heads: {', '.join(x['version_id'] for x in h)}")
        return h[0]

    # ------------------------------------------------------------------ validation
    def validate(self):
        out = list(self._load_issues)
        expected_segs = set(SEG)

        # Check both directions of version-to-values relationship.
        for vid in sorted(self.vals):
            if vid not in self.rows:
                out.append(("ORPHAN-VALUE", f"{vid} appears in values but not in packs"))

        incomplete = set()
        for vid in self.order:
            if vid not in self.vals:
                out.append(("NO-VALUES", f"{vid} has no values"))
                incomplete.add(vid)
                continue
            segs = set(self.vals[vid])
            missing = sorted(expected_segs - segs)
            extra = sorted(segs - expected_segs)
            if missing:
                out.append(("MISSING-SEGMENT", f"{vid} is missing segment(s): {', '.join(missing)}"))
                incomplete.add(vid)
            if extra:
                out.append(("EXTRA-SEGMENT", f"{vid} carries unexpected segment(s): {', '.join(extra)}"))
                incomplete.add(vid)

        for vid in self.order:
            r = self.rows[vid]
            if vid in incomplete:
                continue
            if self.content_hash(vid) != r["content_hash"]:
                out.append(("HASH-MISMATCH", f"{vid} content differs from its recorded hash"))
            if r["available_from"] < r["produced_at"]:
                out.append(("TIME-ORDER", f"{vid} was available before it was produced"))
            if r["supersedes"]:
                old = self.rows.get(r["supersedes"])
                if old is None:
                    out.append(("BAD-SUPERSEDES", f"{vid} supersedes unknown {r['supersedes']}"))
                elif (old["pack_id"], old["perimeter"]) != (r["pack_id"], r["perimeter"]) or int(old["version"]) != int(r["version"]) - 1:
                    out.append(("BAD-SUPERSEDES", f"{vid} supersedes {old['version_id']}, which is not the previous version of the same pack"))
                elif r["available_from"] <= old["available_from"]:
                    out.append(("TIME-ORDER", f"{vid} became available no later than {old['version_id']}"))
            if r["opens_from"]:
                op = self.rows.get(r["opens_from"])
                if op is None:
                    out.append(("OPENS-FROM-UNKNOWN", f"{vid} opens from unknown {r['opens_from']}"))
                else:
                    if op["available_from"] > r["produced_at"]:
                        out.append(("OPENS-FROM-FUTURE", f"{vid} opens from {op['version_id']}, which was not yet available"))
                    if op["version_id"] in incomplete:
                        out.append(("INCOMPLETE-PARENT", f"{vid} opens from incomplete parent {op['version_id']}; walk calculation blocked"))
                    else:
                        for s, (c, m) in self.vals[vid].items():
                            if c - self.vals[op["version_id"]][s][0] != m:
                                out.append(("WALK-IDENTITY", f"{vid} {s}: movement is not closing minus the opening version's closing"))
                                break
        for pack, per in self.packs():
            hs = self.heads(pack, per)
            if len(hs) > 1:
                out.append(("MULTIPLE-HEADS", f"{pack} ({per}) has {len(hs)} heads: {', '.join(h['version_id'] for h in hs)}"))
            nums = [int(r["version"]) for r in self.versions_of(pack, per)]
            if nums != list(range(1, len(nums) + 1)):
                out.append(("VERSION-GAP", f"{pack} ({per}) versions are {nums}"))

        # Validate decisions against consumer, version existence, perimeter, availability, clock order, duplicates and entitlement.
        seen_dec_ids = set()
        seen_committee_slots = {}
        for d in self.decisions:
            did = d["decision_id"]
            if did in seen_dec_ids:
                out.append(("DUPLICATE-DECISION", f"{did}: duplicate decision identifier"))
            seen_dec_ids.add(did)

            slot = (d["consumer"], d["pack_id"], d["perimeter"])
            if d["consumer"] in self.consumers and self.consumers[d["consumer"]]["rule"] == "AS_DECIDED":
                if slot in seen_committee_slots:
                    out.append(("REPEATED-DECISION", f"{did}: repeated committee decision for {d['consumer']} on {d['pack_id']} ({d['perimeter']}); prior {seen_committee_slots[slot]}"))
                else:
                    seen_committee_slots[slot] = did

            if d["consumer"] not in self.consumers:
                out.append(("DECISION-UNKNOWN-CONSUMER", f"{did}: unknown consumer {d['consumer']}"))
            if d["recorded_at"] < d["decision_time"]:
                out.append(("DECISION-TIME-ORDER", f"{did}: recorded_at {d['recorded_at']} precedes decision_time {d['decision_time']}"))

            ver = self.rows.get(d["version_used"])
            if ver is None:
                out.append(("DECISION-UNKNOWN-VERSION", f"{did}: used unknown version {d['version_used']}"))
                continue
            if ver["pack_id"] != d["pack_id"] or ver["perimeter"] != d["perimeter"]:
                out.append(("DECISION-OUT-OF-PERIMETER", f"{did}: {d['version_used']} belongs to {ver['pack_id']} ({ver['perimeter']}), not {d['pack_id']} ({d['perimeter']})"))
            if ver["available_from"] > d["decision_time"]:
                out.append(("DECISION-FUTURE-VERSION", f"{did}: {d['consumer']} at {d['decision_time']} used {d['version_used']}, first available at {ver['available_from']}"))
            elif d["consumer"] in self.consumers and ver["pack_id"] == d["pack_id"] and ver["perimeter"] == d["perimeter"]:
                # Compare observed usage against what the consumer was entitled to at decision_time.
                ent_at_decision = self.heads(d["pack_id"], d["perimeter"], at=d["decision_time"])
                ent_ids = {h["version_id"] for h in ent_at_decision}
                rule = self.consumers[d["consumer"]]["rule"]
                if rule in ("AS_DECIDED", "LATEST") and ent_ids and d["version_used"] not in ent_ids:
                    out.append(("DECISION-BREACH", f"{did}: {d['consumer']} used {d['version_used']} at {d['decision_time']} while entitled head was {', '.join(sorted(ent_ids))}"))

        # cycles over both kinds of edge
        seen = {}

        def visit(v, stack):
            if seen.get(v) == 2:
                return
            if v in stack:
                out.append(("CYCLE", f"cycle through {v}"))
                return
            stack = stack + [v]
            r = self.rows.get(v)
            if r:
                for e in (r["supersedes"], r["opens_from"]):
                    if e:
                        visit(e, stack)
            seen[v] = 2
        for v in self.order:
            visit(v, [])
        return sorted(set(out))

    # ------------------------------------------------------------------ entitlement
    def entitled(self, consumer, pack_id, at=None, perimeter="GROUP", historical=False):
        c = self.consumers.get(consumer)
        if c is None:
            raise RestatementError(f"unknown consumer {consumer}")
        at = at or self.pol["now"]
        rule = c["rule"]
        if rule == "LATEST":
            return [self.head(pack_id, perimeter, at)]
        if rule == "LATEST_AT":
            eff = min(c["cutoff"], at) if historical else c["cutoff"]
            return [self.head(pack_id, perimeter, eff)]
        if rule == "ORIGINAL":
            vs = self.versions_of(pack_id, perimeter)
            if historical:
                vs = [r for r in vs if r["available_from"] <= at]
            if not vs:
                raise RestatementError(f"no original version of {pack_id} available at {at}")
            return [vs[0]]
        if rule == "BOTH":
            return [r for r in self.versions_of(pack_id, perimeter) if r["available_from"] <= at]
        if rule == "AS_DECIDED":
            ds = [
                d for d in self.decisions
                if d["consumer"] == consumer
                and d["pack_id"] == pack_id
                and d["perimeter"] == perimeter
                and (not historical or (d["decision_time"] <= at and d["recorded_at"] <= at))
            ]
            if not ds:
                raise RestatementError(f"{consumer} has no recorded decision on {pack_id} ({perimeter})" + (f" as of {at}" if historical else ""))
            # Evaluate the full set of applicable decision records in chronological order.
            out = []
            seen_v = set()
            for d in sorted(ds, key=lambda x: (x["decision_time"], x["decision_id"])):
                h = self.head(pack_id, perimeter, d["decision_time"])
                if h["version_id"] not in seen_v:
                    seen_v.add(h["version_id"])
                    out.append(h)
            return out
        raise RestatementError(f"unknown rule {rule}")

    def notify(self):
        """Consumers who used a version that has since been superseded, or whose observed use breached entitlement."""
        out = []
        sup = self.superseded()
        for d in self.decisions:
            ver = self.rows.get(d["version_used"])
            if ver is None:
                continue
            head = self.head(ver["pack_id"], ver["perimeter"])
            ent = self.entitled(d["consumer"], d["pack_id"], perimeter=d["perimeter"])
            ent_at_dec = self.heads(d["pack_id"], d["perimeter"], at=d["decision_time"])
            breached = bool(ent_at_dec) and d["version_used"] not in {h["version_id"] for h in ent_at_dec}
            if d["version_used"] in sup or breached:
                out.append({"decision_id": d["decision_id"], "consumer": d["consumer"], "pack_id": d["pack_id"],
                            "perimeter": d["perimeter"], "used": d["version_used"], "decided": d["decision_time"],
                            "recorded_at": d["recorded_at"], "head": head["version_id"],
                            "entitled": [e["version_id"] for e in ent],
                            "breached_at_decision": breached,
                            "must_be_told": breached or any(e["version_id"] != d["version_used"] for e in ent)})
        return sorted(out, key=lambda x: (x["pack_id"], x["consumer"], x["decision_id"]))

    # ------------------------------------------------------------------ propagation
    def opened_by(self, vid):
        return sorted((r["version_id"] for r in self.rows.values() if r["opens_from"] == vid), key=lambda v: (self.rows[v]["business_date"], self.rows[v]["version"]))

    def propagate(self, vid):
        """Forward from a corrected version: which later packs opened from a closing level that changed, and do their own closings change?"""
        base = self.rows[vid]
        out = [{"business_date": base["business_date"], "version": vid, "kind": "ROOT", "opening_changed": False, "closing_changed": True}]
        frontier = [vid]
        seen = {vid}
        while frontier:
            nxt = []
            for v in frontier:
                for w in self.opened_by(v):
                    r = self.rows[w]
                    if w in seen or r["supersedes"]:
                        continue
                    seen.add(w)
                    closing = r["anchored"] != "Y"
                    out.append({"business_date": r["business_date"], "version": w, "kind": "ROLLED" if closing else "ANCHORED",
                                "opening_changed": True, "closing_changed": closing})
                    if closing:
                        nxt.append(w)
            frontier = nxt
        return out

    def suggest_edges(self):
        """For each pack and perimeter with several heads, the supersedes edges the rules would allow (newer version over the one before it)."""
        out = []
        for pack, per in self.packs():
            hs = self.heads(pack, per)
            for a, b in zip(hs, hs[1:]):
                if int(b["version"]) == int(a["version"]) + 1 and b["available_from"] > a["available_from"]:
                    out.append((b["version_id"], a["version_id"]))
        return out

    def head_values(self, vid):
        r = self.rows[vid]
        return self.vals[self.head(r["pack_id"], r["perimeter"])["version_id"]]

    def walk_effects(self, root):
        """Compare every published (superseded) version with the head of its pack: opening used, closing and movement."""
        eff = []
        sup = self.superseded()
        for vid in self.order:
            r = self.rows[vid]
            if vid not in sup or r["restatement_id"]:
                continue
            h = self.head(r["pack_id"], r["perimeter"])
            if h["restatement_id"] != root:
                continue
            used = self.vals[r["opens_from"]] if r["opens_from"] else None
            corr = self.vals[h["opens_from"]] if h["opens_from"] else None
            tot = lambda d, i: sum((v[i] for v in d.values()), F(0))
            eff.append({"business_date": r["business_date"], "old": vid, "new": h["version_id"],
                        "d_opening": (tot(used, 0) - tot(corr, 0)) if used else F(0),
                        "d_closing": self.total(vid, 0) - self.total(h["version_id"], 0),
                        "d_movement": self.total(vid, 1) - self.total(h["version_id"], 1)})
        return sorted(eff, key=lambda e: e["business_date"])

    def restatements(self):
        ids = sorted({r["restatement_id"] for r in self.rows.values() if r["restatement_id"]})
        out = []
        for rid in ids:
            vs = [r for r in (self.rows[v] for v in self.order) if r["restatement_id"] == rid]
            root = [r for r in vs if r["cause"] == "ROOT"][0]
            eff = self.walk_effects(rid)
            pred = self.propagate(root["supersedes"])
            out.append({"id": rid, "root": root, "versions": vs, "effects": eff, "predicted": pred,
                        "range": (eff[0]["business_date"], eff[-1]["business_date"]),
                        "by_segment": {s: self.vals[root["version_id"]][s][0] - self.vals[root["supersedes"]][s][0] for s in SEG}})
        return out

    # ------------------------------------------------------------------ both versions and the clock
    def print_both(self, pack_id, perimeter="GROUP"):
        vs = self.versions_of(pack_id, perimeter)
        if not vs:
            raise RestatementError(f"unknown pack {pack_id}")
        rows = []
        for r in vs:
            used = [d for d in self.decisions if d["version_used"] == r["version_id"]]
            rows.append({"version": r["version_id"], "produced": r["produced_at"], "available": r["available_from"], "closing": self.total(r["version_id"], 0),
                         "movement": self.total(r["version_id"], 1), "hash": self.content_hash(r["version_id"]), "used_by": [(d["consumer"], d["decision_time"]) for d in used],
                         "reason": r["reason"], "supersedes": r["supersedes"]})
        return rows

    def known_at(self, business_date, at):
        """The version of a business date's pack that was the head at a knowledge time, or None."""
        pid = f"PACK-{business_date}"
        try:
            return self.head(pid, "GROUP", at)
        except RestatementError:
            return None

    def clock_points(self, business_date):
        """The knowledge times that matter for one business date: each recorded decision on it, the detection of a correction, each release, now."""
        pid = f"PACK-{business_date}"
        pts = {d["decision_time"]: f"{d['consumer']} decides" for d in self.decisions if d["pack_id"] == pid}
        for r in self.versions_of(pid):
            if r["detected_at"]:
                pts[r["detected_at"]] = "the correction is detected"
            pts.setdefault(r["available_from"], f"{r['version_id']} is released")
        pts[self.pol["now"]] = "now"
        return sorted(pts.items())

    def explanation(self, version_id):
        r = self.rows[version_id]
        op = self.rows[r["opens_from"]]
        return {"version": version_id, "opening_version": op["version_id"], "opening": self.total(op["version_id"], 0),
                "closing": self.total(version_id, 0), "movement": self.total(version_id, 1),
                "by_segment": {s: self.vals[version_id][s][1] for s in SEG}}


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk restatement")
    ap.add_argument("folder")
    ap.add_argument("--packs", default="packs.csv")
    ap.add_argument("--values", default="values.csv")
    ap.add_argument("--decisions", default=None)
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--graph", action="store_true")
    ap.add_argument("--heads", nargs="?", const="")
    ap.add_argument("--entitled", nargs=2, metavar=("CONSUMER", "PACK"))
    ap.add_argument("--at")
    ap.add_argument("--both")
    ap.add_argument("--propagate")
    ap.add_argument("--ledger", action="store_true")
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--clock")
    ap.add_argument("--suggest", action="store_true")
    a = ap.parse_args(argv)
    try:
        L = Ledger(a.folder, a.packs, a.values, a.decisions)
        if a.validate:
            errs = L.validate()
            print(f"validation of {a.packs}: {len(L.rows)} versions, {len(L.packs())} packs; {len(errs)} problem(s)")
            for code, msg in errs:
                print(f"  {code:<16} {msg}")
            if errs:
                return 2
        if a.graph:
            print("supersedes edges (new -> old) and opens_from edges (pack -> opening version)")
            for v in L.order:
                r = L.rows[v]
                print(f"  {v:<9} {r['available_from']}  supersedes {r['supersedes'] or '-':<9} opens_from {r['opens_from'] or '-':<9} anchored {r['anchored']}")
        if a.heads is not None:
            print(f"heads at {a.at or 'the latest time'}")
            for pack, per in L.packs():
                hs = L.heads(pack, per, a.at)
                print(f"  {pack} {per:<12} " + (", ".join(h["version_id"] for h in hs) or "none available"))
        if a.entitled:
            ents = L.entitled(a.entitled[0], a.entitled[1], a.at)
            rule = L.consumers[a.entitled[0]]
            print(f"{a.entitled[0]} (rule {rule['rule']}{' cutoff ' + rule['cutoff'] if rule['cutoff'] else ''}) is entitled to {a.entitled[1]}: " + ", ".join(
                f"{e['version_id']} (available {e['available_from']})" for e in ents))
        if a.both:
            for r in L.print_both(a.both):
                print(f"  {r['version']:<9} produced {r['produced']} available {r['available']} closing {fmt(r['closing'], 2):>14} movement {fmt(r['movement'], 2, True):>12} hash {r['hash'][:16]}")
                print(f"            supersedes {r['supersedes'] or '-'}; used by {', '.join(f'{c} at {t}' for c, t in r['used_by']) or 'nobody recorded'}")
        if a.propagate:
            for p in L.propagate(a.propagate):
                print(f"  {p['business_date']} {p['version']:<9} {p['kind']:<9} opening changed {p['opening_changed']!s:<5} closing changed {p['closing_changed']}")
        if a.ledger:
            for rs in L.restatements():
                print(f"{rs['id']}: root {rs['root']['version_id']} supersedes {rs['root']['supersedes']}; detected {rs['root']['detected_at']}; available {rs['root']['available_from']}; {rs['root']['reason']}")
                print("  closing change by segment: " + "; ".join(f"{s} {fmt(d, 2, True)}" for s, d in rs["by_segment"].items() if d))
                print(f"  walk range {rs['range'][0]} to {rs['range'][1]}")
                for e in rs["effects"]:
                    print(f"    {e['business_date']} {e['old']} -> {e['new']}  opening {fmt(e['d_opening'], 2, True):>12} closing {fmt(e['d_closing'], 2, True):>12} movement {fmt(e['d_movement'], 2, True):>12}")
        if a.notify:
            for n in L.notify():
                print(f"  {n['consumer']:<19} {n['pack_id']} used {n['used']} at {n['decided']}; head {n['head']}; entitled {', '.join(n['entitled'])}; must be told {n['must_be_told']}")
        if a.suggest:
            sug = L.suggest_edges()
            print(f"suggested supersedes edges: {', '.join(f'{n} supersedes {o}' for n, o in sug) or 'none'}")
        if a.clock:
            for at, why in L.clock_points(a.clock):
                v = L.known_at(a.clock, at)
                print(f"  {at} {why:<28} head {v['version_id'] if v else 'none yet':<9}" + (f" closing {fmt(L.total(v['version_id'], 0), 2):>14} movement {fmt(L.total(v['version_id'], 1), 2, True):>11}" if v else ""))
        return 0
    except (RestatementError, KeyError, ValueError) as e:
        print(f"error: {e}")
        return 2
