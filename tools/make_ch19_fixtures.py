#!/usr/bin/env python3
"""Write the Chapter 19 fixtures into data/ch19 (synthetic; The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Ten business dates of daily packs (EARN_SENS_12M by segment). A pack version carries the closing level and the movement of
the day; the movement is the closing level minus the closing level of the version it opened from. Anchored packs are rebuilt
from source and ignore their opening; rolled packs add the day's movement to their opening. Two restatements are injected:
RST-001 (a deposit position load missing rows on 2 February, found on 4 February after that day's committee) and RST-002
(a curve vintage typo on 9 February, found before the next opening). Deterministic.
Usage: PYTHONPATH=src python3 tools/make_ch19_fixtures.py
"""
import csv
import json
from fractions import Fraction as F
from pathlib import Path

from irr_walk import counterfactual as cf

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch19"
D.mkdir(exist_ok=True)
SEG = ["BOND-HTM", "DEP-SIGHT", "DEP-TERM", "MTG-FIXED", "SME-LOAN"]
DATES = ["2027-01-28", "2027-01-29", "2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05", "2027-02-08", "2027-02-09", "2027-02-10"]
START = {"BOND-HTM": F("1150000.00"), "DEP-SIGHT": F("14220000.00"), "DEP-TERM": F("8914500.00"), "MTG-FIXED": F("12640000.00"), "SME-LOAN": F("3206300.00")}
MOVE = {  # movement of the day by segment (truth)
    "2027-01-29": ["+1800.00", "-21400.00", "+3100.00", "-9300.00", "+2200.00"],
    "2027-02-01": ["-1200.00", "-17900.00", "-12700.00", "-54100.00", "+900.00"],
    "2027-02-02": ["+600.00", "+30100.00", "+8800.00", "+14200.00", "-3300.00"],
    "2027-02-03": ["+0.00", "-8200.00", "-2400.00", "+7700.00", "+1500.00"],
    "2027-02-04": ["-400.00", "+15600.00", "+6100.00", "-18800.00", "+4100.00"],
    "2027-02-05": ["+900.00", "-4300.00", "-7900.00", "+2900.00", "-1100.00"],
    "2027-02-08": ["+200.00", "+22700.00", "+3500.00", "-6400.00", "+2600.00"],
    "2027-02-09": ["-700.00", "-11800.00", "-5200.00", "+9900.00", "-800.00"],
    "2027-02-10": ["+300.00", "+6400.00", "+1900.00", "-3100.00", "+1700.00"],
}
ERR1 = {"DEP-SIGHT": F("-148300.00"), "DEP-TERM": F("41700.00")}   # RST-001 error at 2 February (v1 minus truth)
ERR2 = {"SME-LOAN": F("12450.00")}                                    # RST-002 error at 9 February
ANCH = {"2027-01-28": "Y", "2027-01-29": "Y", "2027-02-05": "Y"}

truth, lvl = {}, dict(START)
for d in DATES:
    if d in MOVE:
        lvl = {s: lvl[s] + F(m) for s, m in zip(SEG, MOVE[d])}
    truth[d] = dict(lvl)


def mv(d):
    return {s: F(m) for s, m in zip(SEG, MOVE[d])}


def build(scn):
    """scn 'prompt': the error of 2 February is found on 3 February after that day's committee; 'late': found on 5 February."""
    versions, vals = [], {}

    def add(pack_date, ver, produced, opens, anchored, supersedes, rid, cause, reason, detected, closing):
        vid = f"F-{pack_date[5:7]}{pack_date[8:]}v{ver}"
        op = vals[opens] if opens else None
        v = {}
        for s_ in SEG:
            c = closing[s_]
            v[s_] = (c, c - op[s_][0] if op else F(0))
        vals[vid] = v
        rows = [[s_, str(v[s_][0]), str(v[s_][1])] for s_ in SEG]
        versions.append({"version_id": vid, "pack_id": f"PACK-{pack_date}", "perimeter": "GROUP", "business_date": pack_date, "version": ver,
                         "produced_at": produced, "available_from": produced, "opens_from": opens or "", "anchored": anchored, "supersedes": supersedes or "",
                         "restatement_id": rid, "cause": cause, "reason": reason, "detected_at": detected,
                         "content_hash": cf.sha(cf.canon_rows(rows))})
        return vid

    def roll(opens_id, d, err=None):
        return {s_: vals[opens_id][s_][0] + mv(d)[s_] + (err or {}).get(s_, F(0)) for s_ in SEG}

    f0128 = add("2027-01-28", 1, "2027-01-28T19:40:00", None, "Y", None, "", "", "", "", truth["2027-01-28"])
    f0129 = add("2027-01-29", 1, "2027-01-29T19:45:00", f0128, "Y", None, "", "", "", "", truth["2027-01-29"])
    f0201 = add("2027-02-01", 1, "2027-02-01T19:50:00", f0129, "N", None, "", "", "", "", roll(f0129, "2027-02-01"))
    f0202 = add("2027-02-02", 1, "2027-02-02T15:30:00", f0201, "N", None, "", "", "", "", roll(f0201, "2027-02-02", ERR1))
    f0203 = add("2027-02-03", 1, "2027-02-03T10:05:00", f0202, "N", None, "", "", "", "", roll(f0202, "2027-02-03"))
    out = {"f0201": f0201, "f0202": f0202, "f0203": f0203}
    if scn == "prompt":
        det = "2027-02-03T17:10:00"
        f0202b = add("2027-02-02", 2, "2027-02-03T18:30:00", f0201, "N", f0202, "RST-001", "ROOT",
                     "deposit position load of 2 February was missing 14 rows; reloaded", det, roll(f0201, "2027-02-02"))
        f0203b = add("2027-02-03", 2, "2027-02-03T18:35:00", f0202b, "N", f0203, "RST-001", "CONSEQUENTIAL",
                     "opening carried the superseded 2 February close", det, roll(f0202b, "2027-02-03"))
        f0204 = add("2027-02-04", 1, "2027-02-04T10:15:00", f0203b, "N", None, "", "", "", "", roll(f0203b, "2027-02-04"))
        f0205 = add("2027-02-05", 1, "2027-02-05T09:30:00", f0204, "Y", None, "", "", "", "", truth["2027-02-05"])
        out.update(f0203b=f0203b, f0204=f0204)
    else:
        f0204 = add("2027-02-04", 1, "2027-02-04T10:15:00", f0203, "N", None, "", "", "", "", roll(f0203, "2027-02-04"))
        f0205 = add("2027-02-05", 1, "2027-02-05T09:30:00", f0204, "Y", None, "", "", "", "", truth["2027-02-05"])
        det = "2027-02-05T17:00:00"
        f0202b = add("2027-02-02", 2, "2027-02-05T18:30:00", f0201, "N", f0202, "RST-001", "ROOT",
                     "deposit position load of 2 February was missing 14 rows; reloaded", det, roll(f0201, "2027-02-02"))
        f0203b = add("2027-02-03", 2, "2027-02-05T18:35:00", f0202b, "N", f0203, "RST-001", "CONSEQUENTIAL",
                     "opening carried the superseded 2 February close", det, roll(f0202b, "2027-02-03"))
        f0204b = add("2027-02-04", 2, "2027-02-05T18:40:00", f0203b, "N", f0204, "RST-001", "CONSEQUENTIAL",
                     "opening carried the superseded 3 February close", det, roll(f0203b, "2027-02-04"))
        f0205b = add("2027-02-05", 2, "2027-02-05T18:45:00", f0204b, "Y", f0205, "RST-001", "CONSEQUENTIAL",
                     "closing rebuilt from source and unchanged; opening re-based to the restated 4 February close", det, truth["2027-02-05"])
        f0205 = f0205b
        out.update(f0203b=f0203b, f0204=f0204, f0204b=f0204b)
    f0208 = add("2027-02-08", 1, "2027-02-08T09:35:00", f0205, "N", None, "", "", "", "", roll(f0205, "2027-02-08"))
    f0209 = add("2027-02-09", 1, "2027-02-09T09:40:00", f0208, "N", None, "", "", "", "", roll(f0208, "2027-02-09", ERR2))
    f0209b = add("2027-02-09", 2, "2027-02-10T08:30:00", f0208, "N", f0209, "RST-002", "ROOT",
                 "curve vintage of 8 February applied to the small-business book; corrected", "2027-02-10T07:50:00", roll(f0208, "2027-02-09"))
    add("2027-02-10", 1, "2027-02-10T09:40:00", f0209b, "N", None, "", "", "", "", roll(f0209b, "2027-02-10"))
    out.update(f0209=f0209)
    versions.sort(key=lambda r: (r["business_date"], r["version"]))
    return versions, vals, out


cols = ["version_id", "pack_id", "perimeter", "business_date", "version", "produced_at", "available_from", "opens_from", "anchored", "supersedes",
        "restatement_id", "cause", "reason", "detected_at", "content_hash"]


def write(name, versions, drop=None):
    with open(D / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in versions:
            r = dict(r)
            if drop and r["version_id"] == drop:
                r["supersedes"] = ""
            w.writerow(r)


def write_values(name, versions, vals):
    with open(D / name, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["version_id", "segment", "closing", "movement"])
        for r in versions:
            for s_ in SEG:
                w.writerow([r["version_id"], s_, str(vals[r["version_id"]][s_][0]), str(vals[r["version_id"]][s_][1])])


def write_decisions(name, rows):
    with open(D / name, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["consumer", "pack_id", "decision_time", "version_used"])
        w.writerows(rows)


vp, valp, op_ = build("prompt")
vl, vall, ol = build("late")
write("packs.csv", vp)
write("packs_missing_edge.csv", vp, drop=op_["f0203b"])
write("packs_late.csv", vl)
write_values("values.csv", vp, valp)
write_values("values_late.csv", vl, vall)
write_decisions("decisions.csv", [["ALCO", "PACK-2027-02-02", "2027-02-02T16:00:00", op_["f0202"]],
                                  ["ALCO", "PACK-2027-02-03", "2027-02-03T15:00:00", op_["f0203"]],
                                  ["SUPERVISORY-RETURN", "PACK-2027-02-02", "2027-02-03T12:00:00", op_["f0202"]],
                                  ["ALCO", "PACK-2027-02-04", "2027-02-04T15:00:00", op_["f0204"]],
                                  ["ALCO", "PACK-2027-02-09", "2027-02-09T16:00:00", op_["f0209"]],
                                  ["SUPERVISORY-RETURN", "PACK-2027-02-09", "2027-02-09T17:30:00", op_["f0209"]]])
write_decisions("decisions_late.csv", [["ALCO", "PACK-2027-02-02", "2027-02-02T16:00:00", ol["f0202"]],
                                       ["ALCO", "PACK-2027-02-03", "2027-02-03T15:00:00", ol["f0203"]],
                                       ["ALCO", "PACK-2027-02-04", "2027-02-04T15:00:00", ol["f0204"]],
                                       ["SUPERVISORY-RETURN", "PACK-2027-02-05", "2027-02-05T12:00:00", [r for r in vl if r["version_id"] == "F-0205v1"][0]["version_id"]],
                                       ["ALCO", "PACK-2027-02-09", "2027-02-09T16:00:00", ol["f0209"]],
                                       ["SUPERVISORY-RETURN", "PACK-2027-02-09", "2027-02-09T17:30:00", ol["f0209"]]])

# a parallel-perimeter pair: same pack id, two heads, no edge, legitimately
first = vp[0]
par = [dict(first, version_id="P-0128G", perimeter="GROUP"), dict(first, version_id="P-0128S", perimeter="ENTITY-SOUTH")]
write("packs_parallel.csv", par)
with open(D / "values_parallel.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["version_id", "segment", "closing", "movement"])
    for vid in ("P-0128G", "P-0128S"):
        for s_ in SEG:
            w.writerow([vid, s_, str(valp[first["version_id"]][s_][0]), str(valp[first["version_id"]][s_][1])])

with open(D / "consumers.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["consumer", "rule", "cutoff", "purpose"])
    w.writerows([["ALCO", "AS_DECIDED", "", "decides on the pack that was in front of it"],
                 ["FINANCE-LEDGER", "LATEST_AT", "2027-02-03T12:00:00", "ledger closed at midday on 3 February; corrections post next period"],
                 ["INTERNAL-AUDIT", "BOTH", "", "needs every version with its dates"],
                 ["MODEL-BACKTEST", "ORIGINAL", "", "compares the forecast with what was known at the time"],
                 ["SUPERVISORY-RETURN", "LATEST", "", "filed on the latest version available when it is read"]])
(D / "policy.json").write_text(json.dumps({
    "notes": "Synthetic restatement fixture for Chapter 19 (Rajesh Ranjan Mahapatra). EARN_SENS_12M levels by segment; not calibrated to any institution.",
    "now": "2027-02-10T12:00:00", "metric": "EARN_SENS_12M",
    "committees": {"ALCO": "15:00 on the business date, 16:00 on 2 February"},
    "rules": ["AS_DECIDED", "LATEST", "LATEST_AT", "ORIGINAL", "BOTH"]}, indent=1, sort_keys=True) + "\n")
print("fixtures written to", D, "versions:", len(vp), len(vl))
