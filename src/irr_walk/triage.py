"""Chapter 17: desk triage (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

An item is one segment's movement on one business date. Triage assigns it a materiality band, an event class
(EXPLAINED by an approved event, EXPECTED by the Chapter 16 baseline, PARTIAL, or UNEXPLAINED), a priority from the event
versus materiality matrix, and a route. Source integrity is checked first, feed by feed: a stale timestamp, a payload
unchanged while the reference fixing moved, or a short feed is a hard condition. A hard condition raises one escalation
per failing feed to its data owner, and every item that reads the feed is BLOCKED: its movement is untrusted, whatever its
statistical score. The triage log is an append-only list of entries chained by hashes. The replay applies a ranking policy
under a daily capacity in minutes and prices misses and reviews with explicitly hypothetical costs.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl


class TriageError(ValueError):
    """The request or the data is not valid."""


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


fmt = bl.fmt
PRI = ["P1", "P2", "P3", "P4"]


class Triage:
    def __init__(self, folder, overrides=None):
        self.folder = Path(folder)
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        for k, v in (overrides or {}).items():
            if k not in self.pol:
                raise TriageError(f"unknown policy key {k}")
            self.pol[k] = v
        self.base = bl.Baseline((self.folder / self.pol["baseline_folder"]).resolve())
        self.src = {}
        for r in _csv(self.folder / "sources.csv"):
            k = (bl.d(r["business_date"]), r["source"])
            if k in self.src:
                raise TriageError(f"feed {k[1]} delivered twice for {k[0]}")
            self.src[k] = r
        self.ref = {bl.d(r["business_date"]): F(r["fixing_1y"]) for r in _csv(self.folder / "reference.csv")}
        self.events = {}
        for e in _csv(self.folder / "events.csv"):
            self.events.setdefault((bl.d(e["business_date"]), e["segment"]), []).append(e)
        self.dates = self.base.dates

    # ------------------------------------------------------------------ source integrity
    @staticmethod
    def hash(payload: str) -> str:
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def prev_date(self, date):
        ds = [x for x in self.dates if x < date]
        return ds[-1] if ds else None

    def feed_checks(self, date, source):
        """List the hard conditions of one feed on one business date (empty list = clean)."""
        r = self.src.get((date, source))
        if r is None:
            return ["MISSING-SOURCE"]
        out = []
        if bl.d(r["as_of"][:10]) < date:
            out.append("STALE-SOURCE")
        if int(r["rows"]) < int(r["expected_rows"]):
            out.append("INCOMPLETE-FEED")
        p = self.prev_date(date)
        if source in self.pol["reference_sources"] and p and (p, source) in self.src:
            same = self.hash(r["payload"]) == self.hash(self.src[(p, source)]["payload"])
            moved = abs(self.ref[date] - self.ref[p]) >= F(self.pol["reference_move_pct"])
            if same and moved:
                out.append("UNCHANGED-WHILE-REFERENCE-MOVED")
        return out

    def sources_of(self, segment, date):
        need = self.base.seg[segment]["sources"].split("|")
        if segment == "SME-LOAN":
            need = [s for s in need if s != "POS-SME" or date.weekday() == 4]
        return need

    # ------------------------------------------------------------------ one item
    def band(self, x):
        b = "SMALL"
        for name, lo in self.pol["bands"]:
            if abs(x) >= F(lo):
                b = name
        return b

    def item(self, segment, date, use_integrity=True):
        s = self.base.score(segment, date)
        x = s["x"]
        evs = self.events.get((date, segment), [])
        expl = sum((F(e["expected"]) for e in evs), F(0))
        resid = x - expl
        tol = max(F(self.pol["explained_tolerance_abs"]), F(self.pol["explained_tolerance_rel"]) * abs(x))
        za = F(self.base.pol["z_alert"])
        scoreable = isinstance(s["z"], F)
        if evs and abs(resid) <= tol:
            cls = "EXPLAINED"
        elif evs:
            cls = "PARTIAL"
        elif scoreable and abs(s["z"]) < za:
            cls = "EXPECTED"
        else:
            cls = "UNEXPLAINED"
        band = self.band(resid if cls == "PARTIAL" else x)
        pri = self.pol["matrix"][cls][band]
        failures = {}
        if use_integrity:
            for src in self.sources_of(segment, date):
                f = self.feed_checks(date, src)
                if f:
                    failures[src] = f
        hard = bool(failures)
        it = {"date": date, "segment": segment, "x": x, "z": s["z"], "status": s["status"], "events": [e["event_id"] for e in evs],
              "explained": expl, "residual": resid, "class": cls, "band": band, "matrix_priority": pri,
              "priority": "P1" if hard else pri, "route": "BLOCKED" if hard else self.pol["routes"][pri],
              "failures": failures, "owner": self.base.seg[segment]["owner"], "incident": s["incident"],
              "reasons": []}
        if hard:
            for src, f in failures.items():
                it["reasons"].append(f"HARD {src}: {', '.join(f)} -> escalate to {self.pol['data_owners'].get(src, 'DATA-OWNER')}")
            it["reasons"].append(f"matrix would give {pri} {self.pol['routes'][pri]} ({cls} x {band}); overridden")
        else:
            it["reasons"].append(f"{cls} x {band} -> {pri} {self.pol['routes'][pri]}")
        return it

    def day(self, date, use_integrity=True):
        items = [self.item(r["segment"], date, use_integrity) for r in self.base.rows if r["date"] == date]
        esc = {}
        for it in items:
            for src, f in it["failures"].items():
                e = esc.setdefault(src, {"source": src, "conditions": f, "owner": self.pol["data_owners"].get(src, "DATA-OWNER"),
                                         "items": [], "priority": "P1", "route": "ESCALATE"})
                e["items"].append(it["segment"])
        return {"date": date, "items": items, "escalations": list(esc.values())}

    # ------------------------------------------------------------------ matrix over a period
    def matrix(self, start=None, end=None, use_integrity=True):
        a = bl.d(start or self.base.pol["calibration_from"])
        b = bl.d(end or self.pol["business_date"])
        cells = {}
        for dd in [x for x in self.dates if a <= x <= b]:
            for it in self.day(dd, use_integrity)["items"]:
                k = (it["class"], it["band"])
                c = cells.setdefault(k, {"n": 0, "incidents": 0, "blocked": 0})
                c["n"] += 1
                c["incidents"] += it["incident"]
                c["blocked"] += it["route"] == "BLOCKED"
        return cells

    # ------------------------------------------------------------------ capacity replay
    def queue(self, date, policy="triage"):
        """Ordered review queue of one day: (rank, tiebreak, minutes, incidents covered, label).

        A movement incident is found by reviewing its item; a source incident only by the escalation of the failing feed,
        because a plausible small movement computed from a stale or short feed looks normal to the person reviewing it.
        """
        dy = self.day(date, use_integrity=(policy == "triage"))
        mins = self.pol["minutes"]
        kind = {k: r.get("kind", "MOVEMENT") for k, r in self.base.incidents.items()}

        def mov(it):
            return [it["segment"]] if it["incident"] and kind[(date, it["segment"])] == "MOVEMENT" else []
        q = []
        if policy == "triage":
            for e in dy["escalations"]:
                inc = [it["segment"] for it in dy["items"] if it["segment"] in e["items"] and it["incident"]]
                q.append((-1, F(0), mins["P1"], inc, f"ESC {e['source']}"))
            for it in dy["items"]:
                if it["route"] == "BLOCKED" or it["priority"] == "P4":
                    continue
                q.append((PRI.index(it["priority"]), -abs(it["x"]), mins[it["priority"]], mov(it), f"{it['priority']} {it['segment']}"))
        elif policy == "score":
            za = F(self.base.pol["z_alert"])
            for it in dy["items"]:
                z = it["z"]
                if isinstance(z, F) and abs(z) >= za:
                    q.append((0, -abs(z), mins["P2"], mov(it), f"z {it['segment']}"))
        elif policy == "materiality":
            m = F(self.base.pol["materiality"])
            for it in dy["items"]:
                if abs(it["x"]) >= m:
                    q.append((0, -abs(it["x"]), mins["P2"], mov(it), f"x {it['segment']}"))
        else:
            raise TriageError(f"unknown ranking policy {policy}")
        q.sort(key=lambda t: (t[0], t[1], t[4]))
        return q, dy

    def replay(self, capacity, policy="triage", start=None, end=None):
        a = bl.d(start or self.base.pol["calibration_from"])
        b = bl.d(end or self.pol["business_date"])
        caught, missed, reviewed, used, miss_cost, skipped = [], [], 0, 0, F(0), 0
        for dd in [x for x in self.dates if a <= x <= b]:
            q, dy = self.queue(dd, policy)
            left = capacity
            got = set()
            for _, _, m, inc, _ in q:
                if m > left:
                    skipped += 1
                    continue
                left -= m
                reviewed += 1
                got.update(inc)
            used += capacity - left
            for it in dy["items"]:
                if it["incident"]:
                    if it["segment"] in got:
                        caught.append((dd, it["segment"]))
                    else:
                        missed.append((dd, it["segment"]))
                        miss_cost += F(self.pol["miss_fixed"]) + F(self.pol["miss_rate"]) * abs(it["x"])
        review_cost = used * F(self.pol["cost_per_minute"])
        return {"capacity": capacity, "policy": policy, "reviewed": reviewed, "skipped": skipped, "minutes": used,
                "caught": caught, "missed": missed, "miss_cost": miss_cost, "review_cost": review_cost,
                "total": miss_cost + review_cost}

    # ------------------------------------------------------------------ triage log with a hash chain
    def log_entries(self, date, prev="0" * 16):
        dy = self.day(date)
        out = []
        for e in dy["escalations"]:
            out.append({"kind": "ESCALATION", "business_date": str(date), "source": e["source"], "conditions": e["conditions"],
                        "owner": e["owner"], "items": e["items"], "priority": "P1", "route": "ESCALATE", "status": "OPEN",
                        "decided_by": None})
        for it in dy["items"]:
            out.append({"kind": "ITEM", "business_date": str(date), "segment": it["segment"], "movement": fmt(it["x"], 2),
                        "z": bl.zs(it["z"]), "baseline_status": it["status"], "events": it["events"],
                        "explained": fmt(it["explained"], 2), "residual": fmt(it["residual"], 2), "class": it["class"],
                        "band": it["band"], "matrix_priority": it["matrix_priority"], "priority": it["priority"],
                        "route": it["route"], "owner": it["owner"], "reasons": it["reasons"], "status": "OPEN",
                        "decided_by": None})
        for e in out:
            e["prev"] = prev
            e["hash"] = chain_hash(prev, e)
            prev = e["hash"]
        return out


def chain_hash(prev, entry):
    body = {k: v for k, v in entry.items() if k not in ("hash", "prev")}
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode("utf-8")).hexdigest()[:16]


def verify_log(lines):
    """Return (ok, index of the first broken entry or None, message)."""
    prev = "0" * 16
    for i, e in enumerate(lines):
        if e.get("prev") != prev:
            return False, i, f"entry {i}: prev {e.get('prev')} does not match {prev}"
        h = chain_hash(prev, e)
        if h != e.get("hash"):
            return False, i, f"entry {i}: content hash {h} does not match recorded {e.get('hash')}"
        prev = h
    return True, None, f"{len(lines)} entries, chain intact, head {prev}"


# ---------------------------------------------------------------------- printing
def item_line(it):
    return (f"{it['segment']:<10} x {fmt(it['x'], 2, True):>14}  z {bl.zs(it['z']):>8}  {it['status']:<12} {it['class']:<11}"
            f" {it['band']:<6} matrix {it['matrix_priority']}  -> {it['priority']} {it['route']}")


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk triage")
    ap.add_argument("folder")
    ap.add_argument("--day")
    ap.add_argument("--no-integrity", action="store_true")
    ap.add_argument("--feeds")
    ap.add_argument("--matrix", action="store_true")
    ap.add_argument("--queue")
    ap.add_argument("--rank", default="triage")
    ap.add_argument("--replay", type=int)
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--log")
    ap.add_argument("--write")
    ap.add_argument("--verify")
    ap.add_argument("--set", action="append", default=[], help="policy override KEY=JSON")
    a = ap.parse_args(argv)
    try:
        ov = {}
        for kv in a.set:
            k, v = kv.split("=", 1)
            ov[k] = json.loads(v)
        t = Triage(a.folder, ov)
        if a.feeds:
            dd = bl.d(a.feeds)
            p = t.prev_date(dd)
            print(f"feeds on {dd} (previous business date {p}); reference 1Y fixing {fmt(t.ref[dd], 4)} (previous {fmt(t.ref[p], 4)})")
            for (x, src), r in sorted(t.src.items()):
                if x == dd:
                    f = t.feed_checks(dd, src)
                    print(f"  {src:<13} as_of {r['as_of']}  rows {r['rows']}/{r['expected_rows']}  hash {t.hash(r['payload'])}"
                          f"  {'CLEAN' if not f else 'HARD: ' + ', '.join(f)}")
            return 0
        if a.day:
            dy = t.day(bl.d(a.day), use_integrity=not a.no_integrity)
            print(f"triage {a.day}{' (integrity checks OFF)' if a.no_integrity else ''}")
            for it in dy["items"]:
                print("  " + item_line(it))
                for r in it["reasons"]:
                    print("      " + r)
            for e in dy["escalations"]:
                print(f"  ESCALATION {e['source']} {', '.join(e['conditions'])} -> {e['owner']} (P1); blocks {', '.join(e['items'])}")
            return 0
        if a.matrix:
            cells = t.matrix(use_integrity=not a.no_integrity)
            print("event versus materiality matrix, calibration period to business date (items; incidents; blocked)")
            print("  class          SMALL                 MEDIUM                LARGE")
            for cls in t.pol["matrix"]:
                row = ""
                for band in ("SMALL", "MEDIUM", "LARGE"):
                    c = cells.get((cls, band), {"n": 0, "incidents": 0, "blocked": 0})
                    row += f"  {t.pol['matrix'][cls][band]} {c['n']:>4}; {c['incidents']}; {c['blocked']}".ljust(22)
                print(f"  {cls:<12}{row}")
            return 0
        if a.queue:
            q, _ = t.queue(bl.d(a.queue), a.rank)
            cap = t.pol["capacity_minutes"]
            print(f"review queue {a.queue}, ranking '{a.rank}', capacity {cap} minutes")
            used = 0
            for _, _, m, inc, lab in q:
                fits = used + m <= cap
                used += m if fits else 0
                print(f"  {lab:<22} {m:>3} min  {'reviewed' if fits else 'not reached':<12}{'  covers incident ' + ','.join(inc) if inc else ''}")
            return 0
        if a.replay is not None:
            r = t.replay(a.replay, a.rank)
            print(f"replay capacity {a.replay} min/day, ranking '{a.rank}': reviewed {r['reviewed']}, not reached {r['skipped']}, minutes {r['minutes']}, "
                  f"caught {len(r['caught'])}, missed {len(r['missed'])}")
            print(f"  missed: {[f'{x} {s}' for x, s in r['missed']]}")
            print(f"  hypothetical cost: misses {fmt(r['miss_cost'])} + reviews {fmt(r['review_cost'])} = {fmt(r['total'])}")
            return 0
        if a.sweep:
            print("capacity sweep (hypothetical costs: 3.00 per analyst minute; a miss costs 5,000 plus 5% of the movement)")
            print("  min/day  ranking       reviewed unreached caught missed      miss cost    review cost          total")
            for c in t.pol["capacity_grid"]:
                for pol in ("triage", "score", "materiality"):
                    r = t.replay(c, pol)
                    print(f"  {c:>7}  {pol:<12} {r['reviewed']:>8} {r['skipped']:>9} {len(r['caught']):>6} {len(r['missed']):>6} {fmt(r['miss_cost']):>14} "
                          f"{fmt(r['review_cost']):>14} {fmt(r['total']):>14}")
            return 0
        if a.log:
            es = t.log_entries(bl.d(a.log))
            if a.write:
                Path(a.write).write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in es), encoding="utf-8")
                print(f"wrote {len(es)} entries to {a.write}; head {es[-1]['hash']}")
            else:
                for e in es:
                    lab = e.get("source") or e.get("segment")
                    print(f"  {e['hash']} <- {e['prev']}  {e['kind']:<10} {lab:<10} {e['priority']} {e['route']:<11} {e['status']}")
            return 0
        if a.verify:
            lines = [json.loads(x) for x in Path(a.verify).read_text(encoding="utf-8").splitlines() if x.strip()]
            ok, i, msg = verify_log(lines)
            print(("LOG VERIFIED: " if ok else "LOG BROKEN: ") + msg)
            return 0 if ok else 2
        ap.error("choose an action")
    except (TriageError, bl.BaselineError) as e:
        print(f"REJECTED: {e}")
        return 2
    return 0
