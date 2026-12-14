#!/usr/bin/env python3
"""Chapter 5 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch05_close_calendar.py {month,friday-monday,holiday-gap,wrong-clock,horizon,
       two-calendars,month-end,naive-calendar,chain,key-answers}
Reads data/ch05. Money in millions of XTS. All calendars are synthetic.
"""
import csv
import datetime as dt
import sys
from decimal import Decimal as D
from pathlib import Path

from irr_walk import close_calendar as cc

ROOT = Path(__file__).resolve().parents[1]
D5 = ROOT / "data" / "ch05"
CAL = cc.Calendar.load(D5)
SN = cc.load_snapshots(D5 / "snapshots.csv")
ADJ = cc.load_adjustments(D5 / "adjustments.csv")
CMT = {c["committee_id"]: c for c in cc.load_committees(D5 / "committees.csv")}


def month():
    d = dt.date(2026, 12, 1)
    while d.month == 12:
        why = CAL.why_not(d)
        snaps = [s["snapshot_id"] + ":" + s["version"][0] for s in SN if s["business_date"] == d]
        print(f"  {d:%a %d}  {'business' if why is None else 'closed: ' + why:<34} {' '.join(snaps)}")
        d += dt.timedelta(days=1)
    print("business days in December 2026:", CAL.business_days_between(dt.date(2026, 11, 30), dt.date(2026, 12, 31)))


def friday_monday():
    w = cc.walk_views(CAL, SN, "2026-12-14", "2026-12-15T10:00:00")
    po, lr = w["prior_official"], w["latest_restated"]
    print(f"opening business date {w['open_bd']} (not {w['close_bd'] - dt.timedelta(days=1)}): Saturday and Sunday are not business dates")
    for m in cc.map_adjustments(CAL, SN, ADJ):
        if m["business_date"] in (w["open_bd"], w["close_bd"]):
            print(f"  {m['adj_id']} dated {m['effective_date']:%a %d %b} belongs to {m['business_date']:%a %d %b}: {m['treatment']}")
    print(f"signed Friday {po['opening']['value']:+} -> restated Friday {lr['opening']['value']:+} (restatement {po['restatement_line']:+}) -> Monday {w['close']['value']:+} (movement {lr['movement']:+})")
    wrong = w["close"]["value"] - po["opening"]["value"]
    print(f"the naive Friday-to-Monday subtraction {wrong:+} puts {po['restatement_line']:+} of Friday's correction into Monday's movement")
    sat = cc.walk_views
    try:
        cc.walk_views(CAL, SN, "2026-12-12", "2026-12-15T10:00:00")
    except cc.CalendarError as e:
        print("a walk into Saturday is refused:", e)


def holiday_gap():
    w = cc.walk_views(CAL, SN, "2026-12-29", "2026-12-30T10:00:00")
    print(f"walk {w['open_bd']} -> {w['close_bd']}: one business step, {w['calendar_days']} calendar days, skipped "
          + ", ".join(f"{d:%a %d} ({x})" for d, x in w["skipped"]))
    for m in cc.map_adjustments(CAL, SN, ADJ):
        if dt.date(2026, 12, 24) <= m["effective_date"] <= dt.date(2026, 12, 29):
            print(f"  {m['adj_id']} effective {m['effective_date']:%a %d} received {m['received_at']:%a %d %H:%M} -> {m['business_date']:%a %d}: {m['treatment']}")
    print(f"opening restated {w['prior_official']['restatement_line']:+}; movement {w['latest_restated']['movement']:+}; signed-to-signed {w['prior_official']['total_change']:+}")
    for at in ("2026-12-29T19:00:00", "2026-12-29T21:00:00"):
        v = cc.walk_views(CAL, SN, "2026-12-29", at)
        print(f"  at {at}: close {v['close']['snapshot_id']} {v['close']['version']} {v['close']['value']:+}; movement {v['latest_restated']['movement']:+}")


def wrong_clock():
    at_cmt = cc.committee_pack(CAL, SN, CMT["CMT-2"])
    later = cc.walk_views(CAL, SN, "2026-12-14", "2027-01-15T09:00:00")
    print(f"as known at CMT-2 (Tue 15 Dec 10:00): Fri {at_cmt['latest_restated']['opening']['value']:+} -> Mon {at_cmt['close']['value']:+} = {at_cmt['latest_restated']['movement']:+}")
    print(f"as known on 15 Jan 2027:            Fri {later['latest_restated']['opening']['value']:+} -> Mon {later['close']['value']:+} = {later['latest_restated']['movement']:+}")
    tue_open = cc.version_as_known(SN, "2026-12-14", "2027-01-15T09:00:00")["value"]
    print(f"Monday itself, business-time history: {cc.official_version(SN, '2026-12-14')['value']:+} (signed Mon 20:40) then {tue_open:+} (restated Tue 11:30)")
    print("observation-time history of 'Friday to Monday': " + "; ".join(
        f"{t[11:16]} {t[:10]} {cc.walk_views(CAL, SN, '2026-12-14', t)['latest_restated']['movement']:+}"
        for t in ("2026-12-14T21:00:00", "2026-12-15T10:00:00", "2026-12-15T12:00:00")))
    print("difference between the two explanations:", f"{later['latest_restated']['movement'] - at_cmt['latest_restated']['movement']:+}",
          "= late adjustment ADJ-1214-01, received 09:45, published 11:30")


def horizon():
    for a, b in (("2026-12-11", "2026-12-14"), ("2026-12-24", "2026-12-29")):
        a, b = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        ea, eb = a.replace(year=a.year + 1), b.replace(year=b.year + 1)
        print(f"  12-month window {a} .. {ea} -> {b} .. {eb}: {(b - a).days} days leave the front, {(eb - ea).days} days enter the back; "
              f"business steps {CAL.business_days_between(a, b)}")


def two_calendars():
    sub = cc.Calendar(cc_holidays(D5 / "cross_border" / "holidays_sub.csv"))
    d = dt.date(2026, 12, 21)
    print("group CAL-XTS vs subsidiary CAL-XTR, 21 Dec 2026 to 4 Jan 2027")
    while d <= dt.date(2027, 1, 4):
        g, s = CAL.is_business_day(d), sub.is_business_day(d)
        if g or s:
            used = d if s else sub.previous_business_date(d)[0]
            note = "same day" if (g and s) else ("group closed; subsidiary close never enters a group walk directly" if not g else f"subsidiary closed: group uses its {used:%a %d %b} figure (stale)")
            print(f"  {d:%a %d %b}  group {'open ' if g else 'shut '} subsidiary {'open ' if s else 'shut '} {note}")
        d += dt.timedelta(days=1)


def cc_holidays(path):
    with open(path, newline="") as fh:
        return {r["date"]: r["name"] for r in csv.DictReader(fh)}


def month_end():
    for y, m in ((2026, 12), (2027, 1)):
        d = (dt.date(y + (m == 12), m % 12 + 1, 1)) - dt.timedelta(days=1)
        while not CAL.is_business_day(d):
            d -= dt.timedelta(days=1)
        print(f"  last business date of {y}-{m:02d} on CAL-XTS: {d:%a %d %b %Y}")


def naive_calendar():
    """Previous calendar day versus previous business date for every close in the fixture."""
    closes = sorted({s["business_date"] for s in SN})
    for c in closes:
        pc = c - dt.timedelta(days=1)
        pb = CAL.previous_business_date(c)[0]
        has = any(s["business_date"] == pc for s in SN)
        print(f"  close {c:%a %d %b}: previous calendar day {pc:%a %d %b} ({'has a snapshot' if has else 'no snapshot'}), previous business date {pb:%a %d %b}")


def chain():
    """A week of daily walks joined up, drawn contemporaneously and drawn on one later moment of knowledge."""
    closes = ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"]
    print("contemporaneous: each walk drawn at 21:00 on its close date")
    tm = tr = D(0)
    for c in closes:
        w = cc.walk_views(CAL, SN, c, c + "T21:00:00")
        po = w["prior_official"]
        tm += po["movement"]
        tr += po["restatement_line"]
        print(f"  into {c}: signed opening {po['opening']['value']:+} restatement {po['restatement_line']:+} movement {po['movement']:+} close {w['close']['value']:+}")
    first = cc.official_version(SN, "2026-12-08")["value"]
    last = cc.official_version(SN, "2026-12-14")["value"]
    print(f"  sum of movements {tm:+}; sum of restatement lines {tr:+}; together {tm + tr:+}; signed Mon {last:+} - signed Tue {first:+} = {last - first:+}")
    print("restated: every walk drawn as known at 09:00 on 15 Jan 2027")
    tm = D(0)
    for c in closes:
        w = cc.walk_views(CAL, SN, c, "2027-01-15T09:00:00")
        tm += w["latest_restated"]["movement"]
        print(f"  into {c}: opening {w['latest_restated']['opening']['value']:+} movement {w['latest_restated']['movement']:+} close {w['close']['value']:+}")
    latest = cc.version_as_known(SN, "2026-12-14", "2027-01-15T09:00:00")["value"]
    print(f"  sum of movements {tm:+}; latest Mon {latest:+} - Tue {first:+} = {latest - first:+}")


def key_answers():
    for cid in ("CMT-1", "CMT-2", "CMT-3"):
        w = cc.committee_pack(CAL, SN, CMT[cid])
        print(f"{cid}: open {w['open_bd']} signed {w['prior_official']['opening']['value']:+} latest {w['latest_restated']['opening']['value']:+}; "
              f"close {w['close']['snapshot_id']} {w['close']['value']:+}; movement {w['latest_restated']['movement']:+}; restatement {w['prior_official']['restatement_line']:+}")
    print("restatement checks:", [(sid, ok) for sid, _, _, ok in cc.check_restatements(CAL, SN, ADJ)])


PROBES = {"month": month, "friday-monday": friday_monday, "holiday-gap": holiday_gap, "wrong-clock": wrong_clock, "horizon": horizon,
          "two-calendars": two_calendars, "month-end": month_end, "naive-calendar": naive_calendar, "chain": chain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PROBES:
        raise SystemExit(f"usage: {sys.argv[0]} {{{','.join(PROBES)}}}")
    PROBES[sys.argv[1]]()
