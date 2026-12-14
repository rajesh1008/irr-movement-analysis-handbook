#!/usr/bin/env python3
"""Derive the Chapter 26 oracle independently of src/irr_walk/quiet_day.py.

Reads data/ch26/{policy.json,calendar.json,snapshots.csv,curve_payloads.csv,market_vintages.csv,independent_obs.csv}
directly using stdlib csv/json/hashlib/datetime/Fraction, computes displayed equality, curve hashes,
calendar checks, independent market deltas, and four-stage action paths from first principles, and
cross-checks src/irr_walk/quiet_day.py when invoked with --check.

Usage: python3 tools/derive_ch26_oracle.py [--check]
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch26"
FLAT_DAYS = ("DAY-HOLIDAY", "DAY-GENUINE-FLAT", "DAY-FROZEN-REPLAY")


def _curve_hash(quotes: dict[str, F]) -> str:
    lines = []
    for t in sorted(quotes):
        v = quotes[t]
        rep = str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
        lines.append(f"{t}|{rep}")
    return hashlib.sha256(("\n".join(lines) + "\n").encode("utf-8")).hexdigest()


def _is_bday(d: dt.date, weekend: list[int], holidays: dict[str, str]) -> bool:
    return d.weekday() not in weekend and d.isoformat() not in holidays


def _prev_bday(d: dt.date, weekend: list[int], holidays: dict[str, str]) -> dt.date:
    cur = d - dt.timedelta(days=1)
    while not _is_bday(cur, weekend, holidays):
        cur -= dt.timedelta(days=1)
    return cur


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    cal = json.loads((D / "calendar.json").read_text(encoding="utf-8"))
    flat_tol = F(pol["flat_tolerance_bp"])
    stale_thresh = F(pol["stale_external_move_bp"])

    snaps: dict[str, list[dict]] = {}
    for r in csv.DictReader(open(D / "snapshots.csv", encoding="utf-8")):
        snaps.setdefault(r["day_id"], []).append(r)

    curves: dict[str, dict[str, F]] = {}
    for r in csv.DictReader(open(D / "curve_payloads.csv", encoding="utf-8")):
        curves.setdefault(r["day_id"], {})[r["tenor"]] = F(r["rate_pct"])

    vintages = {r["day_id"]: r for r in csv.DictReader(open(D / "market_vintages.csv", encoding="utf-8"))}
    obs = {r["day_id"]: r for r in csv.DictReader(open(D / "independent_obs.csv", encoding="utf-8"))}

    hashes = {day: _curve_hash(q) for day, q in curves.items()}
    hash_integrity_ok = all(hashes[d] == vintages[d]["payload_hash"] for d in vintages)

    displayed_rows = {}
    for day in FLAT_DAYS:
        rows = sorted(snaps[day], key=lambda x: x["segment"])
        displayed_rows[day] = [
            [r["segment"], str(F(r["opening"])), str(F(r["closing"])), str(F(r["movement"]))]
            for r in rows
        ]
    displayed_identical = len({json.dumps(v) for v in displayed_rows.values()}) == 1
    total_closing = str(sum((F(r["closing"]) for r in snaps["DAY-HOLIDAY"]), F(0)))
    total_movement = str(sum((F(r["movement"]) for r in snaps["DAY-HOLIDAY"]), F(0)))

    per_day = {}
    for day in FLAT_DAYS:
        v = vintages[day]
        o = obs[day]
        bdate = dt.date.fromisoformat(v["business_date"])
        vdate = dt.datetime.fromisoformat(v["vintage_ts"]).date()
        is_bday = _is_bday(bdate, cal["weekend"], cal["holidays"])
        prev_bday = _prev_bday(bdate, cal["weekend"], cal["holidays"])
        prior_hash = vintages[v["prior_day_id"]]["payload_hash"]
        hash_changed = hashes[day] != prior_hash
        cache_hit = v["cache_hit"] == "Y"
        fresh = (vdate == bdate) and hash_changed and not cache_hit
        net_pos = F(v["net_position_change"])
        obs_bp = F(o["obs_move_bp"])

        s1 = "INDETERMINATE"
        s2 = "PROVISIONAL_FLAT_VERIFY_OBS" if (fresh and net_pos == 0) else "HOLD_CHECK_CALENDAR"
        if not is_bday:
            s3 = "NO_ACTION_HOLIDAY" if (vdate == prev_bday and not hash_changed and int(v["trades_booked"]) == 0) else "HOLD_HOLIDAY_ANOMALY"
        elif not fresh:
            s3 = "HOLD_STALE_FEED_VERIFY_MARKET"
        else:
            s3 = "PROVISIONAL_FLAT_VERIFY_OBS"

        if not is_bday:
            s4 = s3
        elif not fresh:
            s4 = "BLOCK_STALE_REPLAY_ESCALATE"
        elif abs(obs_bp) < flat_tol and net_pos == 0:
            s4 = "CONFIRM_GENUINE_FLAT"
        else:
            s4 = "INVESTIGATE_UNEXPLAINED_FLAT"

        stages = [s1, s2, s3, s4]
        earliest = next(i + 1 for i, act in enumerate(stages) if act == s4)
        max_bp = max(abs(curves[day][t] - curves[v["prior_day_id"]][t]) * F(100) for t in curves[day])

        per_day[day] = {
            "business_date": bdate.isoformat(),
            "is_business_day": is_bday,
            "holiday_name": cal["holidays"].get(bdate.isoformat()),
            "previous_business_date": prev_bday.isoformat(),
            "vintage_date": vdate.isoformat(),
            "vintage_matches_date": vdate == bdate,
            "vintage_matches_prior_bday": vdate == prev_bday,
            "payload_hash": hashes[day],
            "prior_hash": prior_hash,
            "hash_changed": hash_changed,
            "cache_hit": cache_hit,
            "trades_booked": int(v["trades_booked"]),
            "net_position_change": str(net_pos),
            "max_curve_move_bp": str(max_bp),
            "obs_move_bp": str(obs_bp),
            "within_flat_tolerance": abs(obs_bp) < flat_tol,
            "exceeds_stale_threshold": abs(obs_bp) >= stale_thresh,
            "stage_actions": {"1": s1, "2": s2, "3": s3, "4": s4},
            "final_action": s4,
            "earliest_final_stage": earliest,
        }

    return {
        "hash_integrity_ok": hash_integrity_ok,
        "displayed_identical": displayed_identical,
        "total_closing": total_closing,
        "total_movement": total_movement,
        "hashes": hashes,
        "days": per_day,
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch26/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import quiet_day as qd

    det = qd.QuietDayDetector(D)
    eng = True

    val_clean = det.validate() == [] and fresh["hash_integrity_ok"]
    eng &= val_clean
    print(f"  validation clean & payload SHA-256 hashes verified: {val_clean}")

    cmp = det.compare_flat_days()
    cmp_ok = (
        cmp["displayed_identical"] == fresh["displayed_identical"]
        and cmp["all_zero_movements"]
        and cmp["distinct_final_actions"] == 3
    )
    eng &= cmp_ok
    print(f"  three flat days display-identical yet yield 3 distinct final actions: {cmp_ok}")

    for day in FLAT_DAYS:
        o = fresh["days"][day]
        rev = det.staged_reveal(day)
        mv = det.market_vintage(day)
        cal = det.calendar_check(day)
        obs = det.independent_observation(day)

        same = True
        same &= {str(s["stage"]): s["action"] for s in rev["stages"]} == o["stage_actions"]
        same &= rev["final_action"] == o["final_action"]
        same &= rev["earliest_final_stage"] == o["earliest_final_stage"]
        same &= mv["computed_hash"] == o["payload_hash"]
        same &= mv["hash_changed"] == o["hash_changed"]
        same &= mv["vintage_matches_date"] == o["vintage_matches_date"]
        same &= str(mv["max_curve_move_bp"]) == o["max_curve_move_bp"]
        same &= cal["is_business_day"] == o["is_business_day"]
        same &= cal["previous_business_date"] == o["previous_business_date"]
        same &= str(obs["obs_move_bp"]) == o["obs_move_bp"]
        same &= obs["within_flat_tolerance"] == o["within_flat_tolerance"]
        same &= obs["exceeds_stale_threshold"] == o["exceeds_stale_threshold"]
        eng &= same
        print(f"  {day:<18} ({o['business_date']}) -> {o['final_action']:<28} earliest=S{o['earliest_final_stage']}: {same}")

    ok = ok and eng
    print(f"CH26 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
