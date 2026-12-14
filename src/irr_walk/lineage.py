"""Chapter 11: snapshot lineage (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Join the positions of a prior business date to those of the current one by comparable keys, classify every key as
continuing, succeeded (refinanced, rolled over, split or merged), removed (an event took it out of the perimeter),
run off (it matured), unexplained, or an inception (an entrant with no prior-day key and no predecessor), and
reconcile the two populations to the cent. Keys are checked for uniqueness before any join; a mapping table with
duplicate or conflicting rows is refused or logged, never silently applied.

Snapshot rows come from three places: the Chapter 6 portfolio (balances at the date through the Chapter 6 events),
the static positions of the Chapter 9 and Chapter 10 book (LN-0005 and NT-0006), and data/ch11/extras.csv. From the
migration date the source delivers a new portfolio key (PK-nnnn); data/ch11/pk_assignment.csv is what the source did,
and a key-map file is what the analyst holds, which is where Investigation 3's defects live.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from decimal import Decimal as D
from pathlib import Path

from . import cash_flows as cf


class LineageError(ValueError):
    """The snapshots, keys or tables cannot be joined on the stated rules."""


def _d(s):
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


def _csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Book:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        d6 = self.folder / ".." / "ch06"
        self.pf = cf.load_portfolio(d6)
        self.events6 = cf.load_events(d6 / "events.csv", self.pf)
        self.extras = _csv(self.folder / "extras.csv")
        self.successors = _csv(self.folder / "successor.csv")
        self.events = _csv(self.folder / "events.csv")
        self.migration = _d(self.policy["migration_date"])
        self.assignment = {r["old_key"]: r["new_key"] for r in _csv(self.folder / "pk_assignment.csv")}
        self.tol = D(self.policy["tolerance"])
        self.adjusted_maturity = True
        self.feed = None  # {position_id: balance} delivered by an alternative source for the feed date
        self.feed_date = _d("2027-01-29")


# ------------------------------------------------------------------ snapshots

def _row(key, product, side, balance, source, maturity=None, old_key=None):
    return {"key": key, "old_key": old_key or key, "product": product, "side": side, "balance": D(str(balance)), "source": source,
            "maturity": maturity}


def snapshot(book: Book, date, delivered=True) -> list[dict]:
    """The population as the source delivers it on `date`. From the migration date every key is a portfolio key."""
    date = _d(date)
    rows = []
    for p in book.pf["positions"]:
        pid = p["position_id"]
        use_feed = book.feed is not None and date == book.feed_date
        if use_feed and pid in book.feed:
            mat = p.get("maturity")
            if mat:
                mat = cf.adjust(book.pf["calendar"], cf._date(mat), "following")
            rows.append(_row(pid, p["product"], p["side"], book.feed[pid], "FEED-B", mat))
            continue
        if use_feed:
            continue
        if cf.in_perimeter(book.pf, pid, date, [e for e in book.events6 if e["effective_date"] <= date]):
            ev = [e for e in book.events6 if e["effective_date"] <= date]
            bal = cf.notional_at(p, date) if p["product"] == "swap" else cf.balance_at(book.pf, pid, date, ev)
            mat = p.get("maturity")
            if not mat and p["product"] == "amortising_loan":
                mat = max(f["pay_date"] for f in cf.schedule(book.pf, pid, ev))
            if mat and book.adjusted_maturity and p.get("bdc"):
                mat = cf.adjust(book.pf["calendar"], cf._date(mat), p["bdc"])
            rows.append(_row(pid, p["product"], p["side"], bal, "CH06", mat))
    for pid, s in book.policy["static_positions"].items():
        if _d(s["start"]) <= date:
            rows.append(_row(pid, s["product"], s["side"], s["balance"], s["source"], s["maturity"]))
    for r in book.extras:
        if _d(r["snapshot_date"]) == date:
            rows.append(_row(r["key"], r["product"], r["side"], r["balance"], "EXTRA", r["maturity"] or None))
    if delivered and date >= book.migration:
        for r in rows:
            r["key"] = book.assignment.get(r["old_key"], "PK-2" + r["old_key"][-3:])
    return sorted(rows, key=lambda r: r["key"])


def check_unique(rows, field="key", label="snapshot"):
    seen, dups = {}, []
    for r in rows:
        seen[r[field]] = seen.get(r[field], 0) + 1
    dups = sorted(k for k, n in seen.items() if n > 1)
    if dups:
        raise LineageError(f"{label}: {field} not unique: {', '.join(dups)}")
    return len(rows)


# ------------------------------------------------------------------ mapping tables

def load_keymap(path) -> dict:
    """Return {'forward': {old: new}, 'log': [...]}; an exact repeated row is logged and ignored; a second, different
    new key for one old key, or one new key for two old keys, is refused."""
    rows = _csv(path)
    fwd, rev, log = {}, {}, []
    for r in rows:
        o, n = r["old_key"], r["new_key"]
        if o in fwd and fwd[o] == n:
            log.append(f"exact duplicate row ignored: {o} -> {n}")
            continue
        if o in fwd:
            raise LineageError(f"key map: {o} maps to both {fwd[o]} and {n}")
        if n in rev:
            raise LineageError(f"key map: {rev[n]} and {o} both map to {n}")
        fwd[o], rev[n] = n, o
    return {"forward": fwd, "reverse": rev, "log": log, "rows": len(rows)}


def fan_out_join(prior, current_rows, keymap_rows):
    """The naive join through a mapping table without a uniqueness check, to show the fan-out."""
    out = 0.0
    n = 0
    by_new = {}
    for r in keymap_rows:
        by_new.setdefault(r["new_key"], []).append(r["old_key"])
    for c in current_rows:
        for _ in by_new.get(c["key"], [None]):
            out += float(c["balance"])
            n += 1
    return n, out


# ------------------------------------------------------------------ joins

def join(prior, current, how="full"):
    p, c = {r["key"]: r for r in prior}, {r["key"]: r for r in current}
    check_unique(prior, label="prior snapshot")
    check_unique(current, label="current snapshot")
    keys = {"inner": sorted(set(p) & set(c)), "left": sorted(p), "right": sorted(c), "full": sorted(set(p) | set(c))}[how]
    return [{"key": k, "prior": p.get(k), "current": c.get(k)} for k in keys]


# ------------------------------------------------------------------ classification and reconciliation

def _succ_for(book, d0, d1):
    out = []
    for r in book.successors:
        eff = _d(r["effective_date"])
        if d0 < eff <= d1 and dt.datetime.fromisoformat(r["known_at"]) <= dt.datetime.combine(d1, dt.time(23, 59)):
            out.append(r)
    return out


def classify(book: Book, d0, d1, keymap=None) -> dict:
    d0, d1 = _d(d0), _d(d1)
    if not d0 < d1:
        raise LineageError("the prior date must precede the current date")
    prior = snapshot(book, d0)
    cur = snapshot(book, d1)
    note = []
    if keymap is not None:
        rev = keymap["reverse"]
        unmapped = []
        for r in cur:
            if d1 >= book.migration:
                if r["key"] in rev:
                    r["key"] = rev[r["key"]]
                else:
                    unmapped.append(r["key"])
        if unmapped:
            note.append(f"portfolio keys born after the migration, not in the map: {', '.join(sorted(unmapped))}")
        note += keymap["log"]
    elif d0 < book.migration <= d1:
        raise LineageError(f"the current snapshot of {d1} uses portfolio keys (PK-nnnn) and no key map was given; the prior keys cannot be compared")
    check_unique(prior, label="prior snapshot")
    check_unique(cur, label="current snapshot")
    succ = _succ_for(book, d0, d1)
    P, C = {r["key"]: r for r in prior}, {r["key"]: r for r in cur}
    ev = {e["key"]: e for e in book.events if d0 < _d(e["effective_date"]) <= d1}
    ev6 = {e["position_id"]: e for e in book.events6 if e["event_type"] == "REMOVAL" and d0 < e["effective_date"] <= d1}
    for k, e in list(ev.items()) + list(ev6.items()):
        if k not in P:
            raise LineageError(f"double exit: a removal event for {k} is effective in ({d0}, {d1}] but {k} was not in the prior population; it had already left")
    children_of, parents_of = {}, {}
    for r in succ:
        children_of.setdefault(r["old_key"], []).append(r["new_key"])
        parents_of.setdefault(r["new_key"], []).append(r["old_key"])
    lines, used_cur = [], set()
    for k, p in P.items():
        if k in C:
            lines.append({"key": k, "class": "CONTINUING", "side": p["side"], "prior": p["balance"], "current": C[k]["balance"], "children": []})
            used_cur.add(k)
        elif k in children_of:
            kids = [x for x in children_of[k] if x in C]
            if len(kids) != len(children_of[k]):
                raise LineageError(f"successor table names {children_of[k]} for {k}, but {[x for x in children_of[k] if x not in C]} is not in the current snapshot")
            rel = {r["relation"] for r in succ if r["old_key"] == k}
            cls = "SPLIT" if len(kids) > 1 else ("MERGED" if len(parents_of[kids[0]]) > 1 else "SUCCEEDED")
            if len(rel) != 1:
                raise LineageError(f"{k}: mixed relations {sorted(rel)}")
            lines.append({"key": k, "class": cls, "side": p["side"], "prior": p["balance"], "current": D(0), "children": kids, "relation": sorted(rel)[0]})
            used_cur.update(kids)
        elif k in ev or k in ev6:
            lines.append({"key": k, "class": "REMOVED", "side": p["side"], "prior": p["balance"], "current": D(0), "children": [],
                          "reason": (ev.get(k) or {}).get("reason") or "removal event"})
        elif p["maturity"] and _d(p["maturity"]) <= d1:
            lines.append({"key": k, "class": "RUNOFF", "side": p["side"], "prior": p["balance"], "current": D(0), "children": []})
        else:
            lines.append({"key": k, "class": "UNEXPLAINED", "side": p["side"], "prior": p["balance"], "current": D(0), "children": []})
    for k, c in C.items():
        if k not in used_cur:
            lines.append({"key": k, "class": "INCEPTION", "side": c["side"], "prior": D(0), "current": c["balance"], "children": []})
    # children carry their balance into the parent's succession line
    for ln in lines:
        if ln["class"] in ("SPLIT", "SUCCEEDED"):
            ln["current"] = sum(C[x]["balance"] for x in ln["children"])
    merged = {}
    for ln in lines:
        if ln["class"] == "MERGED":
            merged.setdefault(ln["children"][0], []).append(ln)
    for child, lns in merged.items():
        for ln in lns:
            ln["current"] = C[child]["balance"] * ln["prior"] / sum(x["prior"] for x in lns)
    return {"d0": d0, "d1": d1, "prior": prior, "current": cur, "lines": lines, "log": note, "successors": succ}


def reconcile(res: dict, tol=D("0.005")) -> dict:
    out = {}
    for side in ("asset", "liability", "hedge"):
        ls = [x for x in res["lines"] if x["side"] == side]
        opening = sum(r["balance"] for r in res["prior"] if r["side"] == side)
        closing = sum(r["balance"] for r in res["current"] if r["side"] == side)
        get = lambda *cl: sum(x["current"] - x["prior"] for x in ls if x["class"] in cl)
        parts = {"continuing movement": get("CONTINUING"), "succession movement": get("SUCCEEDED", "SPLIT", "MERGED"),
                 "inceptions": sum(x["current"] for x in ls if x["class"] == "INCEPTION"),
                 "runoff": -sum(x["prior"] for x in ls if x["class"] == "RUNOFF"),
                 "removals": -sum(x["prior"] for x in ls if x["class"] == "REMOVED"),
                 "unexplained exits": -sum(x["prior"] for x in ls if x["class"] == "UNEXPLAINED")}
        resid = closing - (opening + sum(parts.values()))
        out[side] = {"opening": opening, "closing": closing, "parts": parts, "residual": resid, "ok": abs(resid) <= tol}
    return out


def inner_join_view(res: dict, side="asset") -> dict:
    """What an inner join sees on one side of the balance sheet: only keys present on both dates."""
    both = [x for x in res["lines"] if x["class"] == "CONTINUING" and x["side"] == side]
    return {"keys": len(both), "movement": sum(x["current"] - x["prior"] for x in both),
            "opening": sum(r["balance"] for r in res["prior"] if r["side"] == side),
            "closing": sum(r["balance"] for r in res["current"] if r["side"] == side)}


# ------------------------------------------------------------------ CLI

def _f(x, w=14):
    return f"{float(x):>{w},.2f}"


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk lineage", description="Chapter 11: snapshot lineage and comparable-population reconciliation")
    ap.add_argument("folder")
    ap.add_argument("--pair", help="D0,D1 (default: the policy's main pair) or a named pair")
    ap.add_argument("--snapshot", help="date: print the population delivered on that date")
    ap.add_argument("--join", choices=["inner", "left", "right", "full"], help="join the pair's snapshots by delivered key")
    ap.add_argument("--classify", action="store_true")
    ap.add_argument("--reconcile", action="store_true")
    ap.add_argument("--successors", action="store_true")
    ap.add_argument("--entrants", action="store_true")
    ap.add_argument("--audit", action="store_true", help="added and removed positions with their classification")
    ap.add_argument("--keymap", help="key-map file for a pair that crosses the migration date")
    ap.add_argument("--uniqueness", action="store_true", help="check key uniqueness of both snapshots and the key map")
    ap.add_argument("--naive-map-join", action="store_true", help="join through the key map without uniqueness checks (shows the fan-out)")
    ap.add_argument("--unadjusted-maturity", action="store_true", help="test contractual maturity without the calendar roll")
    ap.add_argument("--events6", help="alternative Chapter 6 event file (for example the double-exit file)")
    ap.add_argument("--feed-b", action="store_true", help="take the 29 January Chapter 6 population from the second source feed")
    ap.add_argument("--inner-view", action="store_true", help="what an inner join reports against the reconciled population")
    a = ap.parse_args(argv)
    try:
        book = Book(a.folder)
        book.adjusted_maturity = not a.unadjusted_maturity
        if a.events6:
            book.events6 = cf.load_events(a.events6, book.pf)
        if a.feed_b:
            book.feed = {r["position_id"]: D(r["balance"]) for r in _csv(Path(a.folder) / ".." / "ch06" / "closing_balances_feed_b.csv")}
        if a.snapshot:
            rows = snapshot(book, a.snapshot)
            print(f"snapshot {a.snapshot}: {len(rows)} positions")
            for r in rows:
                print(f"  {r['key']:<9} {r['product']:<18} {r['side']:<9} {_f(r['balance'])} {r['source']}")
            for s in ("asset", "liability"):
                print(f"  total {s}: {_f(sum(r['balance'] for r in rows if r['side'] == s))}")
            check_unique(rows)
            return 0
        names = book.policy["pairs"]
        d0, d1 = (names.get(a.pair) or a.pair.split(",")) if a.pair else book.policy["main_pair"]
        km = load_keymap(a.keymap) if a.keymap and not a.naive_map_join else None
        if a.uniqueness:
            p, c = snapshot(book, d0), snapshot(book, d1)
            print(f"prior {d0}: {check_unique(p, label='prior snapshot')} keys unique; current {d1}: {check_unique(c, label='current snapshot')} keys unique")
            if a.keymap:
                print(f"key map {a.keymap}: {km['rows']} rows, {len(km['forward'])} distinct old keys, {len(km['reverse'])} distinct new keys; log: {km['log'] or 'none'}")
            return 0
        if a.naive_map_join:
            rows = _csv(a.keymap)
            cur = snapshot(book, d1)
            n, tot = fan_out_join(None, cur, rows)
            true = sum(float(r["balance"]) for r in cur)
            print(f"join of {len(cur)} current rows through {len(rows)} map rows without a uniqueness check: {n} joined rows, balance {tot:,.2f} against {true:,.2f}; excess {tot - true:,.2f}")
            return 0
        if a.join:
            p, c = snapshot(book, d0), snapshot(book, d1)
            if d0 < book.policy["migration_date"] <= d1:
                raise LineageError("the pair crosses the migration date; join on the translated keys with --classify --keymap")
            js = join(p, c, a.join)
            both = sum(1 for j in js if j["prior"] and j["current"])
            print(f"{a.join} join {d0} -> {d1}: {len(js)} rows ({both} matched, {sum(1 for j in js if j['prior'] and not j['current'])} prior only, {sum(1 for j in js if j['current'] and not j['prior'])} current only)")
            op = sum(j["prior"]["balance"] for j in js if j["prior"] and j["prior"]["side"] == "asset")
            cl = sum(j["current"]["balance"] for j in js if j["current"] and j["current"]["side"] == "asset")
            print(f"  asset balance in the join: prior {_f(op)} (snapshot {_f(sum(r['balance'] for r in p if r['side'] == 'asset'))}); current {_f(cl)} (snapshot {_f(sum(r['balance'] for r in c if r['side'] == 'asset'))})")
            return 0
        res = classify(book, d0, d1, km)
        print(f"Lineage {d0} -> {d1}: {len(res['prior'])} prior keys, {len(res['current'])} current keys; successor rows applied {len(res['successors'])}; table events {len(book.events)}")
        for m in res["log"]:
            print(f"  note: {m}")
        if a.successors:
            for r in res["successors"]:
                print(f"  {r['old_key']:<8} -> {r['new_key']:<9} {r['relation']:<10} effective {r['effective_date']} known {r['known_at']}  {r['reason']}")
        if a.classify or a.audit or a.entrants:
            for x in res["lines"]:
                if a.entrants and x["class"] != "INCEPTION":
                    continue
                if a.audit and x["class"] in ("CONTINUING",):
                    continue
                kids = f" -> {','.join(x['children'])}" if x["children"] else ""
                print(f"  {x['key']:<9} {x['class']:<11} {x['side']:<9} prior {_f(x['prior'], 13)} current {_f(x['current'], 13)}{kids}")
        if a.inner_view:
            iv = inner_join_view(res)
            print(f"inner join, asset side: {iv['keys']} matched keys, movement {_f(iv['movement'])}; the populations moved from {_f(iv['opening'])} to {_f(iv['closing'])}, a change of {_f(iv['closing'] - iv['opening'])}; "
                  f"the inner join explains {_f(iv['movement'])} of it and misses {_f(iv['closing'] - iv['opening'] - iv['movement'])}")
        cnt = {}
        for x in res["lines"]:
            cnt[x["class"]] = cnt.get(x["class"], 0) + 1
        print("classes: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
        rec = reconcile(res, book.tol)
        bad = 0
        for side, r in rec.items():
            print(f"{side:<9} opening {_f(r['opening'])}" + "".join(f" | {k} {_f(v, 12)}" for k, v in r["parts"].items() if v != 0) + f" | closing {_f(r['closing'])} | residual {_f(r['residual'], 8)} {'OK' if r['ok'] else 'FAIL'}")
            bad += 0 if r["ok"] else 1
        un = [x for x in res["lines"] if x["class"] == "UNEXPLAINED"]
        if un:
            print(f"FAIL: {len(un)} prior keys disappeared with no event, maturity or successor: {', '.join(x['key'] for x in un)}")
            return 2
        return 2 if bad else 0
    except (LineageError, cf.TapeError, KeyError, FileNotFoundError) as e:
        print(f"REJECTED: {e}")
        return 2
