"""Chapter 5: the close calendar (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Two axes for every figure: the business date it describes and the moment it became known. A synthetic business
calendar (weekends plus listed holidays), snapshots in three versions (PRELIM, OFFICIAL, RESTATED with a supersedes
link), late adjustments mapped to business dates by a stated roll rule, and walks between consecutive business dates
in two views: prior-official opening (with an explicit restatement line) and latest-restated opening.

Functions: Calendar (is_business_day, previous/next_business_date, roll, business_days_between), load_snapshots,
version_as_known, official_version, map_adjustments, check_restatements, walk_views, timeline, committee_pack.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from decimal import Decimal as D
from pathlib import Path

ORDER = {"PRELIM": 0, "OFFICIAL": 1, "RESTATED": 2}


class CalendarError(ValueError):
    """The question cannot be answered on the stated calendar and snapshots."""


def _date(s) -> dt.date:
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


def _ts(s) -> dt.datetime:
    return s if isinstance(s, dt.datetime) else dt.datetime.fromisoformat(s)


class Calendar:
    def __init__(self, holidays: dict, weekend=(5, 6), roll_rule="following"):
        self.holidays = {_date(k): v for k, v in holidays.items()}
        self.weekend = tuple(weekend)
        if roll_rule not in ("following", "preceding"):
            raise CalendarError(f"unknown roll rule {roll_rule}")
        self.roll_rule = roll_rule

    @classmethod
    def load(cls, folder) -> "Calendar":
        folder = Path(folder)
        cfg = json.loads((folder / "calendar_config.json").read_text())
        with open(folder / "holidays.csv", newline="") as fh:
            hol = {r["date"]: r["name"] for r in csv.DictReader(fh)}
        return cls(hol, cfg["weekend"], cfg["roll_rule"])

    def why_not(self, d) -> str | None:
        d = _date(d)
        if d.weekday() in self.weekend:
            return d.strftime("%A")
        return self.holidays.get(d)

    def is_business_day(self, d) -> bool:
        return self.why_not(d) is None

    def previous_business_date(self, d) -> tuple[dt.date, list]:
        d, skipped = _date(d) - dt.timedelta(days=1), []
        while not self.is_business_day(d):
            skipped.append((d, self.why_not(d)))
            d -= dt.timedelta(days=1)
        return d, sorted(skipped)

    def next_business_date(self, d) -> tuple[dt.date, list]:
        d, skipped = _date(d) + dt.timedelta(days=1), []
        while not self.is_business_day(d):
            skipped.append((d, self.why_not(d)))
            d += dt.timedelta(days=1)
        return d, skipped

    def roll(self, d) -> dt.date:
        d = _date(d)
        if self.is_business_day(d):
            return d
        return (self.next_business_date(d) if self.roll_rule == "following" else self.previous_business_date(d))[0]

    def business_days_between(self, a, b) -> int:
        """Business days in (a, b]."""
        a, b, n = _date(a), _date(b), 0
        while a < b:
            a += dt.timedelta(days=1)
            n += self.is_business_day(a)
        return n


def load_snapshots(path) -> list[dict]:
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    ids = {r["snapshot_id"] for r in rows}
    for r in rows:
        r["business_date"], r["known_at"], r["value"] = _date(r["business_date"]), _ts(r["known_at"]), D(r["value"])
        if r["version"] not in ORDER:
            raise CalendarError(f"{r['snapshot_id']}: unknown version {r['version']}")
        if r["version"] == "RESTATED" and r["supersedes"] not in ids:
            raise CalendarError(f"{r['snapshot_id']}: restatement must name the snapshot it supersedes")
    by = {r["snapshot_id"]: r for r in rows}
    seen_official = {}
    for r in rows:
        if r["version"] == "OFFICIAL":
            key = (r["entity_id"], r["metric_id"], r["scenario_id"], r["business_date"])
            if key in seen_official:
                raise CalendarError(f"{r['snapshot_id']}: second OFFICIAL snapshot for {r['business_date']} (first {seen_official[key]}); a correction must be a RESTATED snapshot")
            seen_official[key] = r["snapshot_id"]
    for r in rows:
        if r["supersedes"]:
            old = by[r["supersedes"]]
            if old["business_date"] != r["business_date"]:
                raise CalendarError(f"{r['snapshot_id']} supersedes a snapshot for another business date")
            if old["known_at"] >= r["known_at"]:
                raise CalendarError(f"{r['snapshot_id']} is known before the snapshot it supersedes")
    return rows


def load_adjustments(path) -> list[dict]:
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["effective_date"], r["received_at"], r["amount"] = _date(r["effective_date"]), _ts(r["received_at"]), D(r["amount"])
    return rows


def load_committees(path) -> list[dict]:
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["held_at"], r["close_business_date"] = _ts(r["held_at"]), _date(r["close_business_date"])
    return rows


def version_as_known(snaps, bd, at) -> dict | None:
    """The figure a reader could have had for business date bd at moment at: latest non-preliminary, else preliminary."""
    bd, at = _date(bd), _ts(at)
    seen = [s for s in snaps if s["business_date"] == bd and s["known_at"] <= at]
    final = [s for s in seen if s["version"] != "PRELIM"]
    pool = final or seen
    return max(pool, key=lambda s: s["known_at"]) if pool else None


def official_version(snaps, bd) -> dict | None:
    bd = _date(bd)
    xs = [s for s in snaps if s["business_date"] == bd and s["version"] == "OFFICIAL"]
    return xs[0] if xs else None


def map_adjustments(cal, snaps, adjs) -> list[dict]:
    """Assign each adjustment to a business date by the roll rule and decide whether it was in time or late."""
    out = []
    for a in adjs:
        bd = cal.roll(a["effective_date"])
        off = official_version(snaps, bd)
        late = off is not None and a["received_at"] > off["known_at"]
        out.append({**a, "business_date": bd, "rolled": bd != a["effective_date"],
                    "treatment": ("LATE: restate " + bd.isoformat()) if late else ("IN TIME: inside the official close of " + bd.isoformat()),
                    "late": late, "official": off["snapshot_id"] if off else None})
    return out


def check_restatements(cal, snaps, adjs) -> list[tuple]:
    """Every RESTATED snapshot must equal the snapshot it supersedes plus the late adjustments of its business date
    received before the restatement became known. Returns (snapshot, expected, stated, ok)."""
    by = {s["snapshot_id"]: s for s in snaps}
    mapped = map_adjustments(cal, snaps, adjs)
    res = []
    for s in snaps:
        if s["version"] != "RESTATED":
            continue
        old = by[s["supersedes"]]
        if s.get("cause") == "RERUN":
            res.append((s["snapshot_id"], None, s["value"], None))
            continue
        add = sum((m["amount"] for m in mapped if m["late"] and m["business_date"] == s["business_date"]
                   and old["known_at"] < m["received_at"] <= s["known_at"]), D(0))
        res.append((s["snapshot_id"], old["value"] + add, s["value"], old["value"] + add == s["value"]))
    return res


def walk_views(cal, snaps, close_bd, at) -> dict:
    """Walk from the previous business date to close_bd, as known at 'at', in both opening views."""
    close_bd, at = _date(close_bd), _ts(at)
    if not cal.is_business_day(close_bd):
        raise CalendarError(f"{close_bd} is not a business date ({cal.why_not(close_bd)}); no close exists for it")
    open_bd, skipped = cal.previous_business_date(close_bd)
    close = version_as_known(snaps, close_bd, at)
    if close is None:
        raise CalendarError(f"no snapshot for {close_bd} known at {at}")
    off = official_version(snaps, open_bd)
    latest = version_as_known(snaps, open_bd, at)
    if off is None or latest is None:
        raise CalendarError(f"no approved opening for {open_bd} known at {at}")
    if off["known_at"] > at:
        raise CalendarError(f"official opening for {open_bd} not yet known at {at}")
    restatement = latest["value"] - off["value"]
    return {"close_bd": close_bd, "open_bd": open_bd, "skipped": skipped, "calendar_days": (close_bd - open_bd).days,
            "at": at, "close": close, "preliminary_close": close["version"] == "PRELIM",
            "prior_official": {"opening": off, "restatement_line": restatement, "movement": close["value"] - latest["value"],
                               "total_change": close["value"] - off["value"]},
            "latest_restated": {"opening": latest, "movement": close["value"] - latest["value"]}}


def coverage(cal, snaps, start, end) -> list[tuple]:
    """Every business date in [start, end] with the versions held for it; dates without an OFFICIAL snapshot are gaps."""
    d, e, out = _date(start), _date(end), []
    while d <= e:
        if cal.is_business_day(d):
            vs = [s["version"] for s in snaps if s["business_date"] == d]
            out.append((d, vs, "OFFICIAL" in vs))
        d += dt.timedelta(days=1)
    return out


def timeline(snaps, committees=(), start=None, end=None) -> list[str]:
    events = [(s["known_at"], f"{s['snapshot_id']} {s['version']:<8} bd {s['business_date']} {s['value']:+}"
               + (f" supersedes {s['supersedes']}" if s["supersedes"] else "")) for s in snaps]
    events += [(c["held_at"], f"{c['committee_id']} {c['body']}: {c['question']}") for c in committees]
    events.sort(key=lambda e: e[0])
    return [f"{t:%a %d %b %H:%M}  {txt}" for t, txt in events if (start is None or t >= _ts(start)) and (end is None or t <= _ts(end))]


def committee_pack(cal, snaps, cmt) -> dict:
    return walk_views(cal, snaps, cmt["close_business_date"], cmt["held_at"])


def render_walk(w) -> str:
    po, lr = w["prior_official"], w["latest_restated"]
    sk = ", ".join(f"{d:%a %d %b} ({why})" for d, why in w["skipped"]) or "none"
    c = w["close"]
    lines = [f"walk {w['open_bd']:%a %d %b %Y} -> {w['close_bd']:%a %d %b %Y} as known at {w['at']:%a %d %b %Y %H:%M}",
             f"  previous business date of {w['close_bd']} is {w['open_bd']}; skipped: {sk}; calendar days {w['calendar_days']}",
             f"  close   {c['snapshot_id']} {c['version']:<8} {c['value']:+}" + ("  (PRELIMINARY: not for sign-off)" if w["preliminary_close"] else ""),
             f"  view A prior-official opening: {po['opening']['snapshot_id']} {po['opening']['value']:+}",
             f"         restatement of opening   {po['restatement_line']:+}",
             f"         movement                 {po['movement']:+}",
             f"         total since signed pack  {po['total_change']:+}",
             f"  view B latest-restated opening: {lr['opening']['snapshot_id']} {lr['opening']['value']:+}",
             f"         movement                 {lr['movement']:+}",
             f"  naive subtraction (signed opening to close, no restatement line): {po['total_change']:+}"]
    return "\n".join(lines)


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk close-calendar", description="Chapter 5: cutoff calendar")
    ap.add_argument("folder", help="folder with holidays.csv, calendar_config.json, snapshots.csv, adjustments.csv, committees.csv")
    ap.add_argument("--prev", metavar="DATE", help="previous business date and the days skipped")
    ap.add_argument("--asof", metavar="BD@TS", help="the version of business date BD known at time TS")
    ap.add_argument("--walk", metavar="BD@TS", help="walk into business date BD as known at TS, both opening views")
    ap.add_argument("--committee", metavar="ID", help="reconstruct what a committee could have seen")
    ap.add_argument("--adjustments", action="store_true", help="map late adjustments to business dates")
    ap.add_argument("--check", action="store_true", help="check every restatement against the late adjustments")
    ap.add_argument("--coverage", metavar="FROM,TO", help="business dates in a range and the versions held for each")
    ap.add_argument("--timeline", metavar="FROM,TO", nargs="?", const=",", help="knowledge-time timeline between two ISO timestamps")
    a = ap.parse_args(argv)
    f = Path(a.folder)
    try:
        cal = Calendar.load(f)
        snaps = load_snapshots(f / "snapshots.csv")
        adjs = load_adjustments(f / "adjustments.csv")
        cmts = load_committees(f / "committees.csv")
        if a.prev:
            d, sk = cal.previous_business_date(a.prev)
            print(f"previous business date of {_date(a.prev):%a %d %b %Y}: {d:%a %d %b %Y}; skipped " +
                  (", ".join(f"{x:%a %d %b} ({w})" for x, w in sk) or "none"))
            return 0
        if a.asof:
            bd, at = a.asof.split("@")
            v = version_as_known(snaps, bd, at)
            if v is None:
                print(f"NOTHING KNOWN for business date {bd} at {at}")
                return 2
            print(f"business date {bd} as known at {at}: {v['snapshot_id']} {v['version']} {v['value']:+} (known {v['known_at']:%a %d %b %H:%M})")
            return 0
        if a.walk:
            bd, at = a.walk.split("@")
            print(render_walk(walk_views(cal, snaps, bd, at)))
            return 0
        if a.committee:
            c = next((x for x in cmts if x["committee_id"] == a.committee), None)
            if c is None:
                raise CalendarError(f"no committee {a.committee}")
            print(f"{c['committee_id']} {c['body']} at {c['held_at']:%a %d %b %Y %H:%M}: {c['question']}")
            print(render_walk(committee_pack(cal, snaps, c)))
            return 0
        if a.adjustments:
            for m in map_adjustments(cal, snaps, adjs):
                print(f"{m['adj_id']} effective {m['effective_date']:%a %d %b} -> business date {m['business_date']:%a %d %b}"
                      + (" (rolled)" if m["rolled"] else "") + f"; received {m['received_at']:%a %d %b %H:%M}; {m['amount']:+}; {m['treatment']}")
            return 0
        if a.coverage:
            frm, to = a.coverage.split(",")
            gaps = 0
            for day, vs, ok in coverage(cal, snaps, frm, to):
                gaps += not ok
                print(f"{day:%a %d %b}  {'/'.join(vs) if vs else '-':<26} {'ok' if ok else 'GAP: no official snapshot'}")
            print(f"business dates {len(coverage(cal, snaps, frm, to))}; gaps {gaps}")
            return 0 if gaps == 0 else 2
        if a.check:
            ok = True
            for sid, exp, got, good in check_restatements(cal, snaps, adjs):
                if good is None:
                    print(f"{sid}: restated by a rerun, not by adjustments; stated {got:+}; walk it as a model or data change (Chapter 4)")
                    continue
                ok &= good
                print(f"{sid}: superseded value plus late adjustments = {exp:+}; stated {got:+}; {'OK' if good else 'MISMATCH'}")
            print("RESTATEMENT CHECK " + ("PASS" if ok else "FAIL"))
            return 0 if ok else 2
        frm, to = (a.timeline or ",").split(",", 1)
        for line in timeline(snaps, cmts, frm or None, to or None):
            print(line)
        return 0
    except CalendarError as e:
        print(f"REJECTED: {e}")
        return 2
