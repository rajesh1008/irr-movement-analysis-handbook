#!/usr/bin/env python3
"""Derive the Chapter 5 oracle independently of src/irr_walk/close_calendar.py.

Different route, same rules: business days from proleptic ordinals ((ordinal + 6) % 7 gives Monday = 0), ISO strings
compared as text for the knowledge clock, exact rationals for money, its own CSV reading. Derives previous business
dates, the version known at each committee, both opening views of each committee walk, the late-adjustment map and
the restatement identities.
Usage: python3 tools/derive_ch05_oracle.py [--check]   (--check compares with data/ch05/oracle.json and with the engine)
"""
import csv
import datetime as dt
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D5 = ROOT / "data" / "ch05"


def rows(name):
    with open(D5 / name, newline="") as fh:
        return list(csv.DictReader(fh))


HOL = {r["date"] for r in rows("holidays.csv")}
WEEKEND = set(json.loads((D5 / "calendar_config.json").read_text())["weekend"])
SN = rows("snapshots.csv")


def business(o: int) -> bool:
    return (o + 6) % 7 not in WEEKEND and dt.date.fromordinal(o).isoformat() not in HOL


def prev_bd(iso: str) -> str:
    o = dt.date.fromisoformat(iso).toordinal() - 1
    while not business(o):
        o -= 1
    return dt.date.fromordinal(o).isoformat()


def roll(iso: str) -> str:
    o = dt.date.fromisoformat(iso).toordinal()
    while not business(o):
        o += 1
    return dt.date.fromordinal(o).isoformat()


def known(bd: str, at: str):
    xs = [s for s in SN if s["business_date"] == bd and s["known_at"] <= at]
    fin = [s for s in xs if s["version"] in ("OFFICIAL", "RESTATED")]
    xs = fin or xs
    return sorted(xs, key=lambda s: s["known_at"])[-1] if xs else None


def signed(bd: str):
    return next(s for s in SN if s["business_date"] == bd and s["version"] == "OFFICIAL")


def q(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def walk(close_bd, at):
    ob = prev_bd(close_bd)
    c, so, lo = known(close_bd, at), signed(ob), known(ob, at)
    return {"open_bd": ob, "close": c["snapshot_id"], "signed_open": so["snapshot_id"], "latest_open": lo["snapshot_id"],
            "restatement": q(F(lo["value"]) - F(so["value"])), "movement": q(F(c["value"]) - F(lo["value"])),
            "signed_to_close": q(F(c["value"]) - F(so["value"]))}


def derive():
    o = {"previous_business_date": {d: prev_bd(d) for d in ("2026-12-09", "2026-12-14", "2026-12-29", "2027-01-04")}}
    o["walks"] = {f"{bd}@{at}": walk(bd, at) for bd, at in (
        ("2026-12-11", "2026-12-14T07:00:00"), ("2026-12-14", "2026-12-15T10:00:00"), ("2026-12-14", "2027-01-15T09:00:00"),
        ("2026-12-29", "2026-12-30T10:00:00"), ("2026-12-29", "2026-12-29T19:00:00"), ("2026-12-09", "2026-12-10T12:00:00"))}
    adj = {}
    for a in rows("adjustments.csv"):
        bd = roll(a["effective_date"])
        off = next((s for s in SN if s["business_date"] == bd and s["version"] == "OFFICIAL"), None)
        adj[a["adj_id"]] = {"business_date": bd, "late": bool(off and a["received_at"] > off["known_at"])}
    o["adjustments"] = adj
    ident = {}
    for s in SN:
        if s["version"] == "RESTATED" and s["cause"] == "LATE_ADJUSTMENT":
            old = next(x for x in SN if x["snapshot_id"] == s["supersedes"])
            add = sum((F(a["amount"]) for a in rows("adjustments.csv") if adj[a["adj_id"]]["late"] and adj[a["adj_id"]]["business_date"] == s["business_date"]
                       and old["known_at"] < a["received_at"] <= s["known_at"]), F(0))
            ident[s["snapshot_id"]] = F(old["value"]) + add == F(s["value"])
    o["restatement_identities"] = ident
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import close_calendar as cc
    cal, sn = cc.Calendar.load(D5), cc.load_snapshots(D5 / "snapshots.csv")
    ok = all(cal.previous_business_date(k)[0].isoformat() == v for k, v in o["previous_business_date"].items())
    for key, w in o["walks"].items():
        bd, at = key.split("@")
        e = cc.walk_views(cal, sn, bd, at)
        ok &= e["close"]["snapshot_id"] == w["close"] and e["latest_restated"]["opening"]["snapshot_id"] == w["latest_open"]
        ok &= F(str(e["latest_restated"]["movement"])) == F(w["movement"]) and F(str(e["prior_official"]["restatement_line"])) == F(w["restatement"])
    for m in cc.map_adjustments(cal, sn, cc.load_adjustments(D5 / "adjustments.csv")):
        ok &= m["business_date"].isoformat() == o["adjustments"][m["adj_id"]]["business_date"] and m["late"] == o["adjustments"][m["adj_id"]]["late"]
    return bool(ok)


def main():
    o = derive()
    path = D5 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        ok = stored == json.loads(json.dumps(o)) and engine_agrees(o) and all(o["restatement_identities"].values())
        print("CH05 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; engine agrees; restatement identities hold)" if ok else "FAIL")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=2) + "\n")
    print(json.dumps(o, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
